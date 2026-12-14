"""Узел Claim Coaching: извлечение risk_code из свободного текста + расчёт.

LLM только классифицирует описание случая (``ClaimExtraction``); сумму и
вердикт считает детерминированное ядро ``insurance_core.calculate_payout``.
Если LLM недоступна — keyword-фолбэк по ключевым словам описания.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.agent import llm
from backend.agent.schemas import ClaimExtraction
from backend.agent.state import AgentState
from insurance_core.coverage_rules import CoverageRule as ClaimsCoverageRule
from insurance_core.coverage_rules import event_rules_from_coverage_rules
from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import amount_to_rub, calculate_payout, round2
from insurance_core.risk_codes import RISK_CODES, canonical_risk_code

logger = logging.getLogger(__name__)

_RISK_NAMES = {
    "FALL": "Падение устройства",
    "LIQUID": "Попадание жидкости",
    "MECHANICAL": "Механическое повреждение",
    "THEFT_HOME": "Кража из дома",
    "FIRE": "Пожар",
    "POWER_SURGE": "Скачок напряжения",
    "THEFT_STREET": "Кража на улице",
    "LOSS": "Утеря",
    "WEAR": "Износ",
    "SOFTWARE": "Программный сбой",
    "NEGLIGENCE": "Небрежность",
    "INTENT": "Умысел",
}

_EXTRACT_PROMPT = (
    "Ты — помощник по страховым случаям. Определи risk_code из справочника "
    f"{list(RISK_CODES)}. Если описание неоднозначно (напр. «украли» — дом или "
    "улица?), верни ambiguous=true, candidate_risk_codes=[...] и "
    "clarifying_question. Верни JSON с полями risk_code, ambiguous, "
    "clarifying_question, candidate_risk_codes, confidence."
)

_KEYWORD_MAP = [
    (("уронил", "упал", "разбил смартфон", "разбил телефон"), "FALL"),
    (("залил", "жидкост", "вода", "кофе"), "LIQUID"),
    (("разбил экран", "треснул", "трещина"), "MECHANICAL"),
]


def _empty_assist(message: str, **kw: Any) -> dict:
    """Контрактный «пустой» ответ: случай не определён, ждём уточнения."""
    return {
        "risk_code": kw.get("risk_code"),
        "risk_name": kw.get("risk_name"),
        "verdict": None,
        "amount_rub": None,
        "clause_id": None,
        "citation": None,
        "clause_text": None,
        "message": message,
        "breakdown": [],
        "clarifying_question": kw.get("clarifying_question"),
        "candidate_risk_codes": kw.get("candidate_risk_codes", []),
    }


def _keyword_fallback(desc: str) -> ClaimExtraction:
    """Эвристика без LLM: ключевые слова описания -> риск или уточнение."""
    low = (desc or "").lower()
    if "украл" in low or "украли" in low:
        return ClaimExtraction(
            ambiguous=True,
            candidate_risk_codes=["THEFT_HOME", "THEFT_STREET"],
            clarifying_question="Кража произошла дома/в офисе или на улице?",
        )
    for words, code in _KEYWORD_MAP:
        if any(word in low for word in words):
            return ClaimExtraction(risk_code=code, confidence=0.7)
    return ClaimExtraction(
        clarifying_question="Не удалось определить случай. Уточните описание.",
    )


def _extract_risk(req: Any) -> ClaimExtraction:
    """Определяет risk_code без hint: LLM -> keyword-фолбэк."""
    model = llm.get_chat_model()
    if model is not None:
        try:
            messages = [
                SystemMessage(content=_EXTRACT_PROMPT),
                HumanMessage(content=req.user_description),
            ]
            ext = llm.call_structured(model, ClaimExtraction, messages)
        except Exception as exc:  # noqa: BLE001 — LLM не должна ломать узел
            logger.warning("claim_assist: LLM extraction failed: %s", exc)
            ext = None
        if ext is not None:
            return ext
    return _keyword_fallback(req.user_description)


def _snapshot_and_rules(req: Any) -> tuple[PolicySnapshot, dict[str, Any]]:
    """Собирает снимок полиса и event_rules из контекста запроса."""
    pc = req.policy_context
    snapshot = PolicySnapshot(
        policy_id=pc.policy_id,
        item_price=Decimal(pc.item_price),
        sum_insured=Decimal(pc.sum_insured),
        purchase_date=date.fromisoformat(pc.purchase_date),
        coverage_start=date.fromisoformat(pc.coverage_start),
        coverage_end=date.fromisoformat(pc.coverage_end),
        terms_version=pc.terms_version,
        franchise=FranchiseSpec(**pc.franchise),
        wear=WearSpec(**pc.wear),
    )
    claims_rules = [
        ClaimsCoverageRule(
            clause_id=rule.clause_id,
            clause_text=rule.text,
            rule_type=rule.type,
            risk_code=rule.risk_code,
            payout_percent=rule.payout_percent,
            max_payout=rule.max_payout,
            citation="",
            terms_version=pc.terms_version,
        )
        for rule in req.coverage_rules
    ]
    return snapshot, event_rules_from_coverage_rules(claims_rules)


def claim_assist(state: AgentState) -> dict:
    """Определяет случай и считает выплату через calculate_payout."""
    try:
        req = state["validated"]

        if req.risk_code_hint:
            code = canonical_risk_code(req.risk_code_hint)
            if code not in RISK_CODES:
                return {
                    "response": {
                        "request_id": req.request_id,
                        "assist": _empty_assist(
                            f"Неизвестный risk_code: {req.risk_code_hint}"
                        ),
                    }
                }
        else:
            ext = _extract_risk(req)
            if ext.ambiguous:
                question = ext.clarifying_question or "Уточните, что произошло"
                return {
                    "response": {
                        "request_id": req.request_id,
                        "assist": _empty_assist(
                            question,
                            clarifying_question=question,
                            candidate_risk_codes=ext.candidate_risk_codes,
                        ),
                    }
                }
            if ext.risk_code is None:
                question = ext.clarifying_question or "Не удалось определить случай"
                return {
                    "response": {
                        "request_id": req.request_id,
                        "assist": _empty_assist(
                            question, clarifying_question=question
                        ),
                    }
                }
            code = canonical_risk_code(ext.risk_code)
            if code not in RISK_CODES:
                return {
                    "response": {
                        "request_id": req.request_id,
                        "assist": _empty_assist(
                            f"Неизвестный risk_code: {ext.risk_code}"
                        ),
                    }
                }

        snapshot, event_rules = _snapshot_and_rules(req)
        damage = (
            Decimal(req.damage_amount)
            if req.damage_amount
            else Decimal(req.policy_context.item_price)
        )
        event_date = (
            date.fromisoformat(req.occurred_at[:10])
            if req.occurred_at
            else date.today()
        )
        event = EventClaim(
            event_code=code, event_date=event_date, damage_amount=damage
        )
        result = calculate_payout(snapshot, event, event_rules)
        amount = amount_to_rub(result.amount)
        verdict_ru = "покрыт" if result.verdict == "payout" else "не покрыт"
        assist = {
            "risk_code": code,
            "risk_name": _RISK_NAMES.get(code, code),
            "verdict": result.verdict,
            "amount_rub": amount,
            "clause_id": result.clause_id,
            "citation": result.citation,
            "clause_text": result.clause_text,
            "message": (
                f"Случай «{_RISK_NAMES.get(code, code)}»: {verdict_ru}. "
                f"Ожидаемая выплата: {amount} ₽."
            ),
            "breakdown": [
                {
                    "step": step.step,
                    "formula": step.formula,
                    "value": str(round2(step.value)),
                }
                for step in result.breakdown
            ],
            "clarifying_question": None,
            "candidate_risk_codes": [],
        }
        return {"response": {"request_id": req.request_id, "assist": assist}}
    except Exception as exc:  # «герметичность» узла
        logger.exception("claim_assist failed")
        return {
            "response": {
                "request_id": state.get("request_id"),
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": f"claim_assist: {type(exc).__name__}: {exc}",
                },
            }
        }


__all__ = ["claim_assist"]
