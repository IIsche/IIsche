"""Узел Policy Receipt: подтверждение ценности полиса после покупки.

Деньги берутся из ``value_facts`` (детерминированный расчёт магазина, ADR-3),
LLM пишет только текст. Как в ``value_narrative`` — до ``MAX_LLM_ATTEMPTS``
попыток с самопроверкой цитат и чисел, фолбэк только после 2 провалов.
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
from backend.agent.schemas import PolicyReceiptDraft
from backend.agent.state import AgentState
from backend.agent.validators import validate_numbers

logger = logging.getLogger(__name__)

_HOW_TO_CLAIM = [
    "Опишите ситуацию в разделе «Подать заявление» — мы поможем выбрать случай.",
    "Приложите описание и дату. Решение приходит за пару минут.",
]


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
    """Детерминированный шаблон: корректный по построению (числа без LLM)."""
    p = req.policy
    scenarios = req.value_facts.scenarios
    deadline = f"Полис действует до {p.ends_at[:10]}"
    covered_now = [
        {
            "text": f"Если {s.scenario_title.lower()} — до {s.max_payout_rub} ₽.",
            "clause_id": s.clause_id,
        }
        for s in scenarios
    ]
    return {
        "headline": f"Полис {p.policy_number or p.policy_id} активен до {p.ends_at[:10]}",
        "thanks_line": f"Вы защитили {req.product.name} от {len(scenarios)} рисков.",
        "covered_now": covered_now,
        "how_to_claim": list(_HOW_TO_CLAIM),
        "important_deadline": deadline,
        "clause_ids": [s.clause_id for s in scenarios],
    }


def _allowed(req: Any) -> tuple[set[int], set[int]]:
    """Допустимые суммы и проценты для валидатора чисел."""
    rubs = {s.max_payout_rub for s in req.value_facts.scenarios}
    rubs |= {req.value_facts.premium_rub, req.value_facts.coverage_amount_rub}
    if req.product.price is not None:
        rubs.add(int(req.product.price))
    pcts = {
        s.payout_percent
        for s in req.value_facts.scenarios
        if s.payout_percent is not None
    }
    return rubs, pcts


def _validate(draft: PolicyReceiptDraft, req: Any, allowed_ids: set[str]) -> list[str]:
    """Проверки черновика: цитаты + отсутствие выдуманных чисел."""
    problems: list[str] = []
    cids = [point.clause_id for point in draft.covered_now]
    problems += _validate_citations(
        cids, [{"clause_id": clause_id} for clause_id in allowed_ids]
    )
    rubs, pcts = _allowed(req)
    texts = [draft.headline, draft.thanks_line, *[p.text for p in draft.covered_now]]
    problems += validate_numbers(texts, rubs, pcts)
    return problems


def _draft_with_llm(model: Any, req: Any, problem_hint: str | None) -> Any | None:
    """Запрашивает у LLM черновик; problem_hint добавляется при повторе."""
    scenarios_txt = "\n".join(
        f"- {s.scenario_title}: до {s.max_payout_rub} ₽ ({s.clause_id})"
        for s in req.value_facts.scenarios
    )
    user_prompt = (
        f"Полис {req.policy.policy_number or req.policy.policy_id}, "
        f"действует до {req.policy.ends_at[:10]}.\n"
        f"Товар: {req.product.name}.\n"
        f"Сценарии:\n{scenarios_txt}\n\n"
        "Сформулируй headline (1 предложение), thanks_line (1 предложение), "
        "covered_now (2–4 пункта, каждый с clause_id). Используй только "
        "числа из сценариев выше."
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
    return llm.call_structured(model, PolicyReceiptDraft, messages)


def policy_receipt(state: AgentState) -> dict:
    """LLM + fallback. Деньги — из value_facts, не из LLM."""
    try:
        req = state["validated"]
        allowed_ids = {rule.clause_id for rule in req.coverage_rules}

        model = llm.get_chat_model()
        draft: PolicyReceiptDraft | None = None
        last_err = ""
        if model is not None:
            for attempt in range(1, MAX_LLM_ATTEMPTS + 1):
                cand = _draft_with_llm(model, req, last_err or None)
                if cand is None:
                    last_err = "LLM не дала ответ"
                    continue
                problems = _validate(cand, req, allowed_ids)
                if not problems:
                    draft = cand
                    break
                last_err = "; ".join(problems)
                logger.warning(
                    "policy_receipt: попытка %d/%d отклонена: %s",
                    attempt,
                    MAX_LLM_ATTEMPTS,
                    last_err,
                )

        if draft is not None:
            receipt = {
                "headline": draft.headline,
                "thanks_line": draft.thanks_line,
                "covered_now": [point.model_dump() for point in draft.covered_now],
                "how_to_claim": list(_HOW_TO_CLAIM),
                "important_deadline": f"Полис действует до {req.policy.ends_at[:10]}",
                "clause_ids": [point.clause_id for point in draft.covered_now],
            }
            return {
                "response": {"request_id": req.request_id, "receipt": receipt},
                "llm_used": True,
                "llm_failed": False,
            }

        if model is not None:
            logger.warning(
                "policy_receipt: LLM failed after %d attempts, deterministic fallback",
                MAX_LLM_ATTEMPTS,
            )
        return {
            "response": {"request_id": req.request_id, "receipt": _fallback(req)},
            "llm_used": False,
            "llm_failed": model is not None,
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "policy_receipt")


__all__ = ["policy_receipt"]
