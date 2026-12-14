"""Узел Explain Denial: понятное объяснение отказа с цитатой пункта правил.

LLM объясняет отказ простым языком, но обязана сослаться на пункт правил
(``clause_id``). Цитаты проверяются ``_validate_citations``, обязательный
пункт отказа должен присутствовать в summary. Фолбэк — шаблон с этим пунктом.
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
from backend.agent.schemas import DenialExplanationDraft
from backend.agent.state import AgentState

logger = logging.getLogger(__name__)

_SYSTEM = SYSTEM_PROMPT + (
    "\n\nТы объясняешь отказ в выплате простым языком. Обязательно сошлись на "
    "пункт правил (clause_id). Не обещай выплату, если её нет."
)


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


def _fallback(req: Any) -> dict:
    """Детерминированное объяснение: ссылка на пункт отказа обязательна."""
    clause_ids = [req.clause_id]
    summary = [
        {
            "text": f"Ваш случай — {req.claim.risk_code}.",
            "clause_id": req.clause_id,
        },
        {
            "text": (
                f"По правилам ({req.citation or req.clause_id}) "
                f"{req.clause_text.lower()}."
            ),
            "clause_id": req.clause_id,
        },
    ]
    coverage = [rule for rule in req.coverage_rules if rule.type == "coverage"][:3]
    if coverage:
        names = "; ".join(rule.text.split(": ", 1)[-1] for rule in coverage)
        summary.append(
            {"text": f"Вот что покрывается: {names}.", "clause_id": coverage[0].clause_id}
        )
        clause_ids += [rule.clause_id for rule in coverage]

    what_could_change: list[str] = []
    if req.clause_id == "EXCLUSION-7" and any(
        rule.clause_id == "COVERAGE-4" for rule in req.coverage_rules
    ):
        what_could_change.append(
            "Если кража произошла дома или в офисе — это уже другой случай "
            "(THEFT_HOME), он покрывается."
        )
    return {
        "summary": summary,
        "clause_ids": list(dict.fromkeys(clause_ids)),
        "what_could_change": what_could_change,
        "possible_appeal": bool(what_could_change),
    }


def _draft_with_llm(model: Any, req: Any, problem_hint: str | None) -> Any | None:
    """Запрашивает у LLM объяснение; problem_hint добавляется при повторе."""
    rules_txt = "\n".join(
        f"- {rule.clause_id} ({rule.type}): {rule.text}"
        for rule in req.coverage_rules
    )
    user_prompt = (
        f"Случай: {req.claim.risk_code}, ущерб {req.claim.damage_amount} ₽.\n"
        f"Вердикт: {req.verdict}, сумма выплаты: {req.amount_rub} ₽.\n"
        f"Пункт: {req.clause_id} ({req.citation or req.clause_id}).\n"
        f"Текст: {req.clause_text}.\n\n"
        f"Правила:\n{rules_txt}\n\n"
        "Сформулируй summary (2–4 пункта, каждый с clause_id, обязательно "
        f"включи {req.clause_id}) и what_could_change (только из правил)."
    )
    if problem_hint:
        user_prompt += (
            f"\n\nПредыдущая попытка отклонена самопроверкой: {problem_hint}. "
            "Исправь ответ."
        )
    messages = [
        SystemMessage(content=_SYSTEM),
        HumanMessage(content=user_prompt),
    ]
    return llm.call_structured(model, DenialExplanationDraft, messages)


def explain_denial(state: AgentState) -> dict:
    """LLM + fallback. Обязательный пункт отказа всегда в clause_ids."""
    try:
        req = state["validated"]
        allowed = {rule.clause_id for rule in req.coverage_rules}

        model = llm.get_chat_model()
        draft: DenialExplanationDraft | None = None
        last_err = ""
        if model is not None:
            for attempt in range(1, MAX_LLM_ATTEMPTS + 1):
                cand = _draft_with_llm(model, req, last_err or None)
                if cand is None:
                    last_err = "LLM не дала ответ"
                    continue
                cids = [point.clause_id for point in cand.summary]
                problems = _validate_citations(
                    cids, [{"clause_id": clause_id} for clause_id in allowed]
                )
                if req.clause_id not in cids:
                    problems.append(f"missing_required:{req.clause_id}")
                if not problems:
                    draft = cand
                    break
                last_err = "; ".join(problems)
                logger.warning(
                    "explain_denial: попытка %d/%d отклонена: %s",
                    attempt,
                    MAX_LLM_ATTEMPTS,
                    last_err,
                )

        if draft is not None:
            explanation = {
                "summary": [point.model_dump() for point in draft.summary],
                "clause_ids": [point.clause_id for point in draft.summary],
                "what_could_change": draft.what_could_change,
                "possible_appeal": bool(draft.what_could_change),
            }
            return {
                "response": {
                    "request_id": req.request_id,
                    "explanation": explanation,
                }
            }

        if model is not None:
            logger.warning(
                "explain_denial: LLM failed after %d attempts, deterministic fallback",
                MAX_LLM_ATTEMPTS,
            )
        return {
            "response": {
                "request_id": req.request_id,
                "explanation": _fallback(req),
            }
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "explain_denial")


__all__ = ["explain_denial"]
