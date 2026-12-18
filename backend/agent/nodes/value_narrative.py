"""Узел Value Narrative: объяснение ценности страховки до покупки.

Деньги берутся из ``value_facts`` (детерминированный расчёт магазина, ADR-3);
LLM пишет только текст. Черновик проходит три проверки: все ``clause_id``
существуют, ``honest_exclusions`` совпадают со множеством исключений фактов, а
числа в тексте присутствуют среди допустимых. Как в ``explain_coverage`` — до
``MAX_LLM_ATTEMPTS`` попыток, фолбэк только после 2 провалов.

``why_it_matters`` ограничен ``MAX_WHY_ITEMS`` (3) пунктами: приоритет отдаётся
сценариям, чей ``risk_code`` пересекается с ``product.risk_factors``; остальные
добираются в порядке ``value_facts.scenarios``. Hard-cap применяется и к
LLM-черновику, и к детерминированному фолбэку.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.agent import llm
from backend.agent.nodes.handlers import (
    MAX_LLM_ATTEMPTS,
    SYSTEM_PROMPT,
    _validate_citations,
)
from backend.agent.schemas import (
    NarrativeExclusion,
    NarrativePoint,
    NarrativeScenario,
    ValueNarrative,
    ValueNarrativeDraft,
)
from backend.agent.state import AgentState
from backend.agent.validators import validate_numbers

logger = logging.getLogger(__name__)

#: максимум пунктов why_it_matters — 2–3 самых релевантных (hotfix).
MAX_WHY_ITEMS = 3


def _internal_error(state: AgentState, exc: Exception, where: str) -> dict:
    """Контрактный ответ-ошибка для try/except в узле («герметичность»)."""
    return {
        "response": {
            "request_id": state.get("request_id"),
            "error": {
                "code": "INTERNAL_ERROR",
                "message": f"{where}: {type(exc).__name__}: {exc}",
            },
        }
    }


def _result(req: Any, narrative: ValueNarrative, *, llm_used: bool) -> dict:
    """Обновление состояния: контрактный ответ + флаг использования LLM."""
    return {
        "response": {
            "request_id": req.request_id,
            "narrative": narrative.model_dump(),
        },
        "llm_used": llm_used,
    }


def _top_scenarios(req: Any, limit: int = MAX_WHY_ITEMS) -> list[Any]:
    """Сценарии, релевантные рискам товара, первыми; остальные — следом.

    Релевантность = пересечение ``risk_code`` сценария с
    ``product.risk_factors``. Возвращает не более ``limit`` сценариев.
    Если у товара нет ``risk_factors`` (или список пуст) — порядок как в
    ``value_facts.scenarios``.
    """
    facts = req.value_facts
    risks = set(getattr(req.product, "risk_factors", None) or [])
    if risks:
        relevant = [s for s in facts.scenarios if s.risk_code in risks]
        other = [s for s in facts.scenarios if s.risk_code not in risks]
        ordered = relevant + other
    else:
        ordered = list(facts.scenarios)
    return ordered[:limit]


def _scenario_prompt(req: Any) -> str:
    facts = req.value_facts
    lines = "\n".join(
        f"- {s.scenario_title} (риск {s.risk_code}): до {s.max_payout_rub} ₽"
        f" ({s.payout_percent}%), clause_id={s.clause_id}"
        for s in facts.scenarios
    )
    return lines or "- (нет сценариев)"


def _exclusion_prompt(req: Any) -> str:
    facts = req.value_facts
    lines = "\n".join(
        f"- {e.text} (clause_id={e.clause_id})" for e in facts.exclusions
    )
    return lines or "- (нет исключений)"


def _risk_hint(req: Any) -> str:
    """Строка «Риски товара: ...» для промпта — помогает LLM выбрать
    релевантные пункты для why_it_matters."""
    risks = list(getattr(req.product, "risk_factors", None) or [])
    if not risks:
        return ""
    return f"Риски товара (по убыванию важности): {', '.join(risks)}.\n"


def _draft_with_llm(model: Any, req: Any, problem_hint: str | None) -> Any | None:
    """Запрашивает у LLM черновик; problem_hint добавляется при повторе."""
    facts = req.value_facts
    user_prompt = (
        f"Товар: {req.product.name} ({req.product.category or 'без категории'}), "
        f"цена {req.product.price} ₽.\n"
        f"{_risk_hint(req)}"
        f"Страховой продукт: {req.insurance_product.name}, "
        f"версия условий {req.insurance_product.terms_version or '-'}.\n"
        f"Премия: {facts.premium_rub} ₽, страховая сумма: "
        f"{facts.coverage_amount_rub} ₽, срок: {facts.coverage_period_days} дней.\n"
        f"Сценарии (используй эти числа, не выдумывай новые):\n"
        f"{_scenario_prompt(req)}\n"
        f"Исключения (включи ВСЕ в honest_exclusions):\n"
        f"{_exclusion_prompt(req)}\n\n"
        f"Сформулируй headline (одно предложение), why_it_matters (2–{MAX_WHY_ITEMS} "
        "пункта, каждый с clause_id; выбирай самые значимые для товара риски), "
        "scenarios (title + text, каждое с clause_id) и "
        "honest_exclusions (ВСЕ исключения выше, с clause_id). "
        "Используй ТОЛЬКО числа из сценариев. Не выдумывай условий."
    )
    if problem_hint:
        user_prompt += (
            f"\n\nПредыдущая попытка отклонена самопроверкой: {problem_hint}. "
            "Исправь ответ."
        )
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    return llm.call_structured(model, ValueNarrativeDraft, messages)


def _validate_draft(
    draft: ValueNarrativeDraft,
    allowed_rules: list[dict[str, Any]],
    allowed_rub: set[int],
    allowed_pct: set[int],
    scenario_by_clause: dict[str, Any],
    expected_exclusions: set[str],
) -> list[str]:
    """Проверки черновика: цитаты, полнота exclusions, ссылки сценариев, числа."""
    all_ids = [
        point.clause_id for point in draft.why_it_matters
    ] + [
        scenario.clause_id for scenario in draft.scenarios
    ] + [
        exclusion.clause_id for exclusion in draft.honest_exclusions
    ]
    problems = _validate_citations(sorted(set(all_ids)), allowed_rules)

    for scenario in draft.scenarios:
        if scenario.clause_id not in scenario_by_clause:
            problems.append(f"unknown_scenario:{scenario.clause_id}")

    missing = expected_exclusions - {
        exclusion.clause_id for exclusion in draft.honest_exclusions
    }
    if missing:
        problems.append("missing_exclusions:" + ",".join(sorted(missing)))

    texts = [
        draft.headline,
        *[point.text for point in draft.why_it_matters],
        *[scenario.text for scenario in draft.scenarios],
    ]
    problems += validate_numbers(texts, allowed_rub, allowed_pct)
    return problems


def _assemble(
    req: Any, draft: ValueNarrativeDraft, scenario_by_clause: dict[str, Any]
) -> ValueNarrative:
    """Собирает контрактный ValueNarrative: суммы берутся из value_facts.

    ``why_it_matters`` жёстко ограничивается ``MAX_WHY_ITEMS`` пунктами — даже
    если LLM проигнорировала промпт. Остальные поля (``scenarios``,
    ``honest_exclusions``) не обрезаются.
    """
    facts = req.value_facts
    scenarios: list[NarrativeScenario] = []
    for scenario in draft.scenarios:
        fact = scenario_by_clause[scenario.clause_id]
        scenarios.append(
            NarrativeScenario(
                risk_code=fact.risk_code,
                title=scenario.title or fact.scenario_title,
                max_payout_rub=fact.max_payout_rub,
                text=scenario.text,
                clause_id=scenario.clause_id,
            )
        )
    exclusions = [
        NarrativeExclusion(text=item.text, clause_id=item.clause_id)
        for item in draft.honest_exclusions
    ]
    # Hard-cap: не больше MAX_WHY_ITEMS пунктов (LLM могла вернуть больше).
    capped_why = draft.why_it_matters[:MAX_WHY_ITEMS]
    clause_ids = list(
        dict.fromkeys(
            [point.clause_id for point in capped_why]
            + [scenario.clause_id for scenario in draft.scenarios]
            + [item.clause_id for item in draft.honest_exclusions]
        )
    )
    return ValueNarrative(
        headline=draft.headline,
        why_it_matters=[
            NarrativePoint(text=point.text, clause_id=point.clause_id)
            for point in capped_why
        ],
        scenarios=scenarios,
        honest_exclusions=exclusions,
        premium_rub=facts.premium_rub,
        coverage_amount_rub=facts.coverage_amount_rub,
        clause_ids=clause_ids,
    )


def _llm_narrative(
    model: Any,
    req: Any,
    allowed_rules: list[dict[str, Any]],
    allowed_rub: set[int],
    allowed_pct: set[int],
    scenario_by_clause: dict[str, Any],
    expected_exclusions: set[str],
) -> ValueNarrative | None:
    """LLM-путь: до MAX_LLM_ATTEMPTS попыток, иначе None (уходим в фолбэк)."""
    problem_hint: str | None = None
    for attempt in range(1, MAX_LLM_ATTEMPTS + 1):
        draft = _draft_with_llm(model, req, problem_hint)
        if draft is None:
            return None
        problems = _validate_draft(
            draft,
            allowed_rules,
            allowed_rub,
            allowed_pct,
            scenario_by_clause,
            expected_exclusions,
        )
        if not problems:
            return _assemble(req, draft, scenario_by_clause)
        problem_hint = "; ".join(problems)
        logger.warning(
            "value_narrative: попытка %d/%d отклонена: %s",
            attempt,
            MAX_LLM_ATTEMPTS,
            problem_hint,
        )
    logger.warning(
        "value_narrative: LLM failed after %d attempts, deterministic fallback",
        MAX_LLM_ATTEMPTS,
    )
    return None


def _fallback_narrative(req: Any) -> ValueNarrative:
    """Детерминированный шаблон: корректный по построению (числа без LLM).

    ``why_it_matters`` — не больше ``MAX_WHY_ITEMS`` пунктов: берутся сценарии,
    релевантные рискам товара, остальные добираются в порядке фактов.
    """
    facts = req.value_facts
    why = [
        NarrativePoint(
            text=(
                f"Если {scenario.scenario_title.lower()} — полис вернёт до "
                f"{scenario.max_payout_rub} ₽."
            ),
            clause_id=scenario.clause_id,
        )
        for scenario in _top_scenarios(req, limit=MAX_WHY_ITEMS)
    ]
    scenarios = [
        NarrativeScenario(
            risk_code=scenario.risk_code,
            title=scenario.scenario_title,
            max_payout_rub=scenario.max_payout_rub,
            text=f"До {scenario.max_payout_rub} ₽ ({scenario.payout_percent}%).",
            clause_id=scenario.clause_id,
        )
        for scenario in facts.scenarios
    ]
    exclusions = [
        NarrativeExclusion(
            text=(
                f"{item.text} ({item.citation})."
                if item.citation
                else f"{item.text}."
            ),
            clause_id=item.clause_id,
        )
        for item in facts.exclusions
    ]
    clause_ids = list(
        dict.fromkeys(
            [scenario.clause_id for scenario in facts.scenarios]
            + [item.clause_id for item in facts.exclusions]
        )
    )
    price = req.product.price
    if price is not None:
        headline = (
            f"{req.product.name} за {price} ₽ под защитой — "
            f"{facts.premium_rub} ₽ в год"
        )
    else:
        headline = f"{req.product.name} под защитой — {facts.premium_rub} ₽ в год"
    return ValueNarrative(
        headline=headline,
        why_it_matters=why,
        scenarios=scenarios,
        honest_exclusions=exclusions,
        premium_rub=facts.premium_rub,
        coverage_amount_rub=facts.coverage_amount_rub,
        clause_ids=clause_ids,
    )


def value_narrative(state: AgentState) -> dict:
    """LLM + fallback. Деньги — из value_facts, не из LLM."""
    try:
        req = state["validated"]
        facts = req.value_facts
        scenario_by_clause = {s.clause_id: s for s in facts.scenarios}
        expected_exclusions = {e.clause_id for e in facts.exclusions}
        allowed_rules = [{"clause_id": r.clause_id} for r in req.coverage_rules]
        allowed_rub = {s.max_payout_rub for s in facts.scenarios} | {
            facts.premium_rub,
            facts.coverage_amount_rub,
        }
        if req.product.price is not None:
            allowed_rub.add(int(req.product.price))
        allowed_pct = {
            s.payout_percent
            for s in facts.scenarios
            if s.payout_percent is not None
        }

        model = llm.get_chat_model()
        if model is not None:
            narrative = _llm_narrative(
                model,
                req,
                allowed_rules,
                allowed_rub,
                allowed_pct,
                scenario_by_clause,
                expected_exclusions,
            )
            if narrative is not None:
                return _result(req, narrative, llm_used=True)
            logger.warning(
                "value_narrative: no valid LLM draft, deterministic fallback"
            )

        return _result(req, _fallback_narrative(req), llm_used=False)
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "value_narrative")


__all__ = ["value_narrative"]
