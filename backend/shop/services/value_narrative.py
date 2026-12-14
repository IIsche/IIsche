"""Сервис Value Narrative: ценность страховки в рублях и жизненных сценариях.

Деньги считает детерминированное ядро (ADR-3): ``build_value_facts`` прогоняет
каждое правило покрытия через ``insurance_core.calculate_payout``. Агент пишет
только текст (LLM не считает суммы).
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from insurance_core.coverage_rules import (
    CoverageRule as ClaimsCoverageRule,
)
from insurance_core.coverage_rules import event_rules_from_coverage_rules
from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import amount_to_rub, calculate_payout

from ..agent_client import AgentClient, AgentError, AgentUnavailable
from ..config import Settings
from ..errors import agent_unavailable, cart_is_empty, validation_error
from ..models import CoverageRule, InsuranceProduct, Order, OrderItem
from ..seed import RISK_CATALOG, SCENARIO_TITLES
from . import catalog
from . import orders as orders_service
from .cart import get_cart, get_cart_items, items_total, load_products_map
from .insurance import calc_premium


def _claims_rule(rule: CoverageRule) -> ClaimsCoverageRule:
    """Проекция правила магазина в модель расчёта (insurance_core)."""
    return ClaimsCoverageRule(
        clause_id=rule.clause_id,
        clause_text=rule.clause_text,
        rule_type=rule.rule_type,
        risk_code=rule.risk_code,
        payout_percent=rule.payout_percent,
        max_payout=rule.max_payout,
        citation=rule.citation,
        terms_version=rule.terms_version,
    )


def build_value_facts(
    session: Session,
    items: list,
    insurance: InsuranceProduct,
    rules: list[CoverageRule],
) -> dict:
    """Готовит value_facts для агента. Суммы считает calculate_payout."""
    insured_item = items[0]
    today = date.today()
    coverage_end = today + timedelta(days=insurance.coverage_period_days)
    event_rules = event_rules_from_coverage_rules(
        [_claims_rule(rule) for rule in rules]
    )
    snapshot = PolicySnapshot(
        policy_id="vn",
        item_price=Decimal(insured_item.unit_price),
        sum_insured=Decimal(insurance.coverage_amount),
        purchase_date=today,
        coverage_start=today,
        coverage_end=coverage_end,
        terms_version=insurance.terms_version,
        franchise=FranchiseSpec(type="fixed", value=Decimal("500.00")),
        wear=WearSpec(
            rate_per_month=Decimal("0.015"),
            min_residual=Decimal("0.20"),
        ),
    )

    scenarios: list[dict] = []
    for rule in rules:
        if rule.rule_type != "coverage" or not rule.risk_code:
            continue
        event = EventClaim(
            event_code=rule.risk_code,
            event_date=today,
            damage_amount=Decimal(insured_item.unit_price),
        )
        result = calculate_payout(snapshot, event, event_rules)
        scenarios.append(
            {
                "risk_code": rule.risk_code,
                "risk_name": RISK_CATALOG.get(rule.risk_code, rule.risk_code),
                "scenario_title": SCENARIO_TITLES.get(
                    rule.risk_code, rule.clause_text[:40]
                ),
                "payout_percent": rule.payout_percent,
                "max_payout_rub": amount_to_rub(result.amount),
                "citation": rule.citation,
                "clause_id": rule.clause_id,
            }
        )

    exclusions = [
        {
            "risk_code": rule.risk_code,
            "text": rule.clause_text,
            "citation": rule.citation,
            "clause_id": rule.clause_id,
        }
        for rule in rules
        if rule.rule_type == "exclusion"
    ]
    premium_rub = calc_premium(items_total(items), insurance.premium_percent)
    return {
        "scenarios": scenarios,
        "exclusions": exclusions,
        "premium_rub": premium_rub,
        "coverage_amount_rub": insurance.coverage_amount,
        "coverage_period_days": insurance.coverage_period_days,
    }


def _coverage_rule_payload(rule: CoverageRule) -> dict:
    """Правило покрытия для агента (как в build_coverage_explanation)."""
    text = (
        f"{rule.citation}: {rule.clause_text}" if rule.citation else rule.clause_text
    )
    data: dict = {
        "clause_id": rule.clause_id,
        "type": rule.rule_type,
        "text": text,
    }
    if rule.risk_code:
        data["risk_code"] = rule.risk_code
    if rule.payout_percent is not None:
        data["payout_percent"] = rule.payout_percent
    if rule.max_payout is not None:
        data["max_payout"] = rule.max_payout
    return data


def value_narrative(
    session: Session, settings: Settings, agent: AgentClient, cart_id: str
) -> dict:
    """POST /api/v1/carts/{cart_id}/value-narrative."""
    get_cart(session, cart_id)  # 404 CART_NOT_FOUND
    items = get_cart_items(session, cart_id)
    if not items:
        raise cart_is_empty()
    insurance = catalog.get_insurance_product(session)
    rules = catalog.get_coverage_rules(session, insurance.terms_version)
    products = load_products_map(session, items)
    product = products[items[0].product_id]

    try:
        facts = build_value_facts(session, items, insurance, rules)
    except ValueError as exc:  # дубль risk_code / битые правила в БД
        raise validation_error(
            "Не удалось рассчитать ценность покрытия",
            {"detail": str(exc)},
        ) from exc

    payload = {
        "request_id": f"req-vn-{uuid.uuid4().hex[:12]}",
        "product": {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "price": product.price,
            "risk_factors": [r["code"] for r in (product.risk_factors or [])],
            "warranty_months": product.warranty_months,
        },
        "insurance_product": {
            "id": insurance.id,
            "name": insurance.name,
            "terms_version": insurance.terms_version,
        },
        "coverage_rules": [_coverage_rule_payload(rule) for rule in rules],
        "value_facts": facts,
    }
    try:
        narrative = agent.value_narrative(payload)
    except AgentUnavailable as exc:
        raise agent_unavailable({"agent_error": str(exc)})
    except AgentError as exc:
        raise agent_unavailable({"agent_error": exc.code, "message": exc.message})
    return {"narrative": narrative, "value_facts": facts}


def policy_receipt(
    session: Session, settings: Settings, agent: AgentClient, policy_id: str
) -> dict:
    """GET /api/v1/policies/{policy_id}/receipt — квитанция ценности полиса.

    Деньги считает ``build_value_facts`` (тот же код, что и Value Narrative).
    При недоступности агента возвращаем локальный шаблон (source=fallback).
    """
    policy = orders_service.get_policy(session, policy_id)
    if policy.status != "issued":
        raise validation_error("Receipt доступен только для выпущенных полисов")

    order = session.get(Order, policy.order_id)
    items = list(
        session.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
    )
    if not items:
        raise validation_error("В заказе нет позиций")

    insurance = catalog.get_insurance_product(session)
    rules = catalog.get_coverage_rules(session, policy.terms_version)
    products = load_products_map(session, items)
    product = products[items[0].product_id]

    try:
        facts = build_value_facts(session, items, insurance, rules)
    except ValueError as exc:  # битые правила / дубль risk_code в БД
        raise validation_error(
            "Не удалось рассчитать ценность покрытия", {"detail": str(exc)}
        ) from exc

    payload = {
        "request_id": f"req-pr-{uuid.uuid4().hex[:12]}",
        "policy": {
            "policy_id": policy.id,
            "policy_number": policy.policy_number,
            "status": policy.status,
            "premium_rub": policy.premium,
            "coverage_amount_rub": policy.coverage_amount,
            "starts_at": policy.starts_at,
            "ends_at": policy.ends_at,
            "terms_version": policy.terms_version,
        },
        "product": {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "price": product.price,
            "risk_factors": [r["code"] for r in (product.risk_factors or [])],
            "warranty_months": product.warranty_months,
        },
        "coverage_rules": [_coverage_rule_payload(rule) for rule in rules],
        "value_facts": facts,
    }

    def local_fallback() -> dict:
        scenarios = facts["scenarios"]
        covered_now = [
            {
                "text": (
                    f"Если {s['scenario_title'].lower()} — до {s['max_payout_rub']} ₽."
                ),
                "clause_id": s["clause_id"],
            }
            for s in scenarios
        ]
        return {
            "headline": (
                f"Полис {policy.policy_number or policy.id} активен до "
                f"{policy.ends_at[:10]}"
            ),
            "thanks_line": f"Вы защитили {product.name}.",
            "covered_now": covered_now,
            "how_to_claim": [
                "Опишите ситуацию в разделе «Подать заявление» — мы поможем.",
                "Приложите описание и дату. Решение приходит за пару минут.",
            ],
            "important_deadline": f"Полис действует до {policy.ends_at[:10]}",
            "clause_ids": [s["clause_id"] for s in scenarios],
        }

    try:
        receipt = agent.policy_receipt(payload)
    except (AgentUnavailable, AgentError):
        return {"receipt": local_fallback(), "source": "fallback", "fallback": True}
    return {"receipt": receipt, "source": "agent", "fallback": False}


__all__ = ["build_value_facts", "policy_receipt", "value_narrative"]
