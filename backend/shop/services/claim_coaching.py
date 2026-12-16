"""Сервис Claim Coaching: помощь описать случай, объяснить отказ, оспорить.

Суммы считает детерминированное ядро (ADR-3): ``appeal`` заново прогоняет
``insurance_core.calculate_payout`` по новому risk_code и сохраняет результат
в реестре. Агент пишет только текст/классифицирует случай.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from insurance_core.coverage_rules import CoverageRule as ClaimsCoverageRule
from insurance_core.coverage_rules import event_rules_from_coverage_rules
from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import amount_to_rub, calculate_payout
from insurance_core.policy_registry import PolicyRegistry
from insurance_core.risk_codes import RISK_CODES, canonical_risk_code

from ..agent_client import AgentClient, AgentError, AgentUnavailable
from ..config import Settings
from ..errors import agent_unavailable, claim_not_found, validation_error
from ..models import Order, OrderItem, Policy
from . import catalog
from . import orders as orders_service
from .value_narrative import _coverage_rule_payload

#: франшиза/износ по умолчанию — те же, что в build_value_facts (магазин).
_FRANCHISE = {"type": "fixed", "value": "500.00"}
_WEAR = {"rate_per_month": "0.015", "min_residual": "0.20"}


def _claims_store(settings: Settings) -> PolicyRegistry:
    """Реестр claims (тот же SQLite-файл, что и app.state.registry)."""
    return PolicyRegistry(settings.claims_db_path)


def _order_items(session: Session, order_id: str) -> list[OrderItem]:
    return list(
        session.scalars(select(OrderItem).where(OrderItem.order_id == order_id))
    )


def _policy_context(policy: Policy, order: Order, insured_item: OrderItem) -> dict:
    """Снимок полиса для расчёта в детерминированном ядре."""
    return {
        "policy_id": policy.id,
        "item_price": insured_item.unit_price,
        "sum_insured": policy.coverage_amount,
        "purchase_date": order.created_at[:10],
        "coverage_start": policy.starts_at[:10],
        "coverage_end": policy.ends_at[:10],
        "terms_version": policy.terms_version,
        "franchise": dict(_FRANCHISE),
        "wear": dict(_WEAR),
    }


def claim_assist(
    session: Session, settings: Settings, agent: AgentClient, body: Any
) -> dict:
    """POST /api/v1/claim-assist — описать случай и узнать ожидаемую выплату."""
    policy = orders_service.get_policy(session, body.policy_id)
    if policy.status != "issued":
        raise validation_error("Claim-assist доступен только для выпущенных полисов")
    order = session.get(Order, policy.order_id)
    items = _order_items(session, order.id)
    if not items:
        raise validation_error("В заказе нет позиций")
    rules = catalog.get_coverage_rules(session, policy.terms_version)
    payload = {
        "request_id": f"req-ca-{uuid.uuid4().hex[:12]}",
        "policy_context": _policy_context(policy, order, items[0]),
        "coverage_rules": [_coverage_rule_payload(rule) for rule in rules],
        "user_description": body.user_description,
        "occurred_at": body.occurred_at,
        "damage_amount": body.damage_amount,
        "risk_code_hint": body.risk_code_hint,
    }
    try:
        assist = agent.claim_assist(payload)
    except AgentUnavailable as exc:
        raise agent_unavailable({"agent_error": str(exc)}) from exc
    except AgentError as exc:
        raise agent_unavailable(
            {"agent_error": exc.code, "message": exc.message}
        ) from exc
    return {"assist": assist}


def explain_denial(
    session: Session, settings: Settings, agent: AgentClient, claim_id: str
) -> dict:
    """POST /api/v1/claims/{claim_id}/explain — понятное объяснение отказа."""
    registry = _claims_store(settings)
    claim = registry.get_claim(claim_id)
    if claim is None:
        raise claim_not_found()
    if claim.verdict != "denial":
        raise validation_error("Объяснение отказа доступно только для denial")

    policy = orders_service.get_policy(session, claim.policy_id)
    rules = catalog.get_coverage_rules(session, policy.terms_version)
    payload = {
        "request_id": f"req-ed-{uuid.uuid4().hex[:12]}",
        "claim": {
            "claim_id": claim.id,
            "policy_id": claim.policy_id,
            "risk_code": claim.risk_code,
            "damage_amount": str(claim.damage_amount),
            "occurred_at": claim.occurred_at.isoformat(),
        },
        "verdict": claim.verdict,
        "amount_rub": int(claim.amount_rub or 0),
        "clause_id": claim.clause_id,
        "citation": claim.citation,
        "clause_text": claim.clause_text,
        "coverage_rules": [_coverage_rule_payload(rule) for rule in rules],
    }
    try:
        explanation = agent.explain_denial(payload)
    except (AgentUnavailable, AgentError):
        # Локальный шаблон: объяснение всё равно со ссылкой на пункт отказа.
        explanation = {
            "summary": [
                {
                    "text": f"Ваш случай — {claim.risk_code}.",
                    "clause_id": claim.clause_id,
                },
                {
                    "text": (
                        f"По правилам ({claim.citation or claim.clause_id}) "
                        f"{claim.clause_text.lower()}."
                    ),
                    "clause_id": claim.clause_id,
                },
            ],
            "clause_ids": [claim.clause_id],
            "what_could_change": [],
            "possible_appeal": False,
        }
    return {"explanation": explanation}


def appeal(
    session: Session, settings: Settings, agent: AgentClient, claim_id: str, body: Any
) -> dict:
    """POST /api/v1/claims/{claim_id}/appeal — пересчёт по новому risk_code."""
    registry = _claims_store(settings)
    claim = registry.get_claim(claim_id)
    if claim is None:
        raise claim_not_found()
    policy = orders_service.get_policy(session, claim.policy_id)
    if policy.status != "issued":
        raise validation_error("Оспаривание доступно только для выпущенных полисов")
    order = session.get(Order, policy.order_id)
    items = _order_items(session, order.id)
    if not items:
        raise validation_error("В заказе нет позиций")
    rules = catalog.get_coverage_rules(session, policy.terms_version)

    code = canonical_risk_code(body.risk_code)
    if code not in RISK_CODES:
        raise validation_error(f"Неизвестный risk_code: {body.risk_code}")
    try:
        damage = Decimal(body.damage_amount)
    except (InvalidOperation, ValueError) as exc:
        raise validation_error("damage_amount должен быть числом") from exc

    policy_context = _policy_context(policy, order, items[0])
    snapshot = PolicySnapshot(
        policy_id=policy.id,
        item_price=Decimal(policy_context["item_price"]),
        sum_insured=Decimal(policy_context["sum_insured"]),
        purchase_date=date.fromisoformat(policy_context["purchase_date"]),
        coverage_start=date.fromisoformat(policy_context["coverage_start"]),
        coverage_end=date.fromisoformat(policy_context["coverage_end"]),
        terms_version=policy_context["terms_version"],
        franchise=FranchiseSpec(**policy_context["franchise"]),
        wear=WearSpec(**policy_context["wear"]),
    )
    claims_rules = [
        ClaimsCoverageRule(
            clause_id=rule.clause_id,
            clause_text=rule.clause_text,
            rule_type=rule.rule_type,
            risk_code=rule.risk_code,
            payout_percent=rule.payout_percent,
            max_payout=rule.max_payout,
            citation=rule.citation,
            terms_version=policy.terms_version,
        )
        for rule in rules
    ]
    event_rules = event_rules_from_coverage_rules(claims_rules)

    occurred = body.occurred_at or claim.occurred_at
    event_date = (
        date.fromisoformat(occurred[:10])
        if isinstance(occurred, str)
        else occurred.date()
    )
    event = EventClaim(event_code=code, event_date=event_date, damage_amount=damage)
    result = calculate_payout(snapshot, event, event_rules)
    if result.error is not None:
        raise validation_error(f"Не удалось рассчитать оспаривание: {result.error}")

    old_verdict = claim.verdict
    old_amount_rub = claim.amount_rub
    registry.update_claim(
        claim_id,
        verdict=result.verdict,
        amount=result.amount,
        reason_code=result.reason_code,
        clause_code=result.clause_code,
        clause_id=result.clause_id,
        citation=result.citation,
        clause_text=result.clause_text,
        breakdown=result.breakdown,
    )
    return {
        "claim_id": claim_id,
        "old_verdict": old_verdict,
        "new_verdict": result.verdict,
        "old_amount_rub": old_amount_rub,
        "new_amount_rub": amount_to_rub(result.amount),
        "clause_id": result.clause_id,
        "citation": result.citation,
    }


__all__ = ["appeal", "claim_assist", "explain_denial"]
