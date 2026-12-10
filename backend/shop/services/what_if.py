# -*- coding: utf-8 -*-
"""«Что если?» — предпокупочный симулятор страхового случая.

Ключевое требование: вердикт симулятора обязан совпадать с тем, что человек
получит при реальном заявлении. Поэтому симулятор не считает проценты сам,
а собирает тот же `PolicySnapshot`, что и выпущенный полис, и вызывает
`insurance_core.payout_calculator.calculate_payout` — единственный источник
истины по деньгам (ADR-3: суммы не считает LLM).

Снимок воспроизводит полис, который будет выпущен при checkout этой корзины:
страховая сумма — `InsuranceProduct.coverage_amount`, дата покупки — сегодня,
период — `coverage_period_days`, франшиза и износ — утверждённые значения
по умолчанию (docs/payout_calculator_spec.md § 8).

Ноль писал в агента: агент объясняет условия словами, но не считает выплату.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from insurance_core import config as claims_config
from insurance_core.coverage_rules import (
    CoverageRule as ClaimsCoverageRule,
    event_rules_from_coverage_rules,
)
from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import (
    amount_to_rub,
    calculate_payout,
    round2,
)
from insurance_core.risk_codes import RISK_CODES, canonical_risk_code

from ..config import now_tz
from ..errors import cart_is_empty, unknown_risk_code, validation_error
from ..models import Cart, CoverageRule
from ..seed import RISK_CATALOG
from . import catalog
from .cart import get_cart, get_cart_items, load_products_map
from .insurance import calc_premium, items_total


def _claims_rules(rules: list[CoverageRule]) -> list[ClaimsCoverageRule]:
    """CoverageRule магазина -> утверждённая модель claims-контура."""
    return [
        ClaimsCoverageRule(
            clause_id=rule.clause_id,
            clause_text=rule.clause_text,
            rule_type=rule.rule_type,
            risk_code=rule.risk_code,
            payout_percent=rule.payout_percent,
            max_payout=rule.max_payout,
            citation=rule.citation,
            terms_version=rule.terms_version,
        )
        for rule in rules
    ]


def build_snapshot(
    item_price: int,
    coverage_amount: int,
    coverage_period_days: int,
    terms_version: str,
    started_at: datetime,
) -> PolicySnapshot:
    """Снимок условий для симуляции: ровно те параметры, что получит полис."""
    return PolicySnapshot(
        policy_id="simulation",
        item_price=Decimal(item_price),
        sum_insured=Decimal(coverage_amount),
        purchase_date=started_at.date(),
        coverage_start=started_at.date(),
        coverage_end=(started_at + timedelta(days=coverage_period_days)).date(),
        terms_version=terms_version,
        franchise=FranchiseSpec(**claims_config.DEFAULT_FRANCHISE),
        wear=WearSpec(**claims_config.DEFAULT_WEAR),
    )


def _message(result, risk_name: str) -> str:
    """Человеческая формулировка вердикта; отказ всегда с пунктом правил."""
    citation = result.citation or result.clause_id
    if result.verdict == "payout":
        return (
            f"«{risk_name}»: покрыто. Выплата {round2(result.amount)} ₽ ({citation})."
        )
    if result.reason_code == "below_franchise":
        return (
            f"«{risk_name}»: ущерб признан, но не превышает франшизу — "
            f"выплаты не будет ({citation})."
        )
    if result.reason_code == "zero_loss":
        return f"«{risk_name}»: ущерб не подтверждён — выплаты не будет ({citation})."
    text = result.clause_text.strip()
    suffix = "" if not citation or citation in text else f" ({citation})"
    return f"«{risk_name}»: не покрыто. {text}{suffix}"


def simulate_claim(
    session: Session,
    cart_id: str,
    risk_code: str,
    damage_amount: Decimal | None = None,
    occurred_at: datetime | None = None,
) -> dict:
    """Рассчитать гипотетическое событие по корзине без создания заявления."""
    cart: Cart = get_cart(session, cart_id)  # 404 CART_NOT_FOUND
    items = get_cart_items(session, cart_id)
    if not items:
        raise cart_is_empty()

    code = canonical_risk_code(risk_code)
    if code not in RISK_CODES:
        raise unknown_risk_code(risk_code, RISK_CODES)
    if damage_amount is not None and damage_amount < 0:
        raise validation_error("Сумма ущерба не может быть отрицательной")

    products = load_products_map(session, items)
    # checkout страхует первую позицию корзины (orders.checkout -> items[0]);
    # симулятор обязан мерить тот же предмет, иначе вердикты разойдутся.
    insured = items[0]
    insurance = catalog.get_insurance_product(session)
    rules = _claims_rules(catalog.get_coverage_rules(session, insurance.terms_version))
    event_rules = event_rules_from_coverage_rules(rules)

    moment = occurred_at or now_tz()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=now_tz().tzinfo)
    # Полис начнёт действовать в момент оформления, поэтому событие в прошлом
    # честно упирается в EXCLUSION-0 (docs/data-model.md), как и в реальном claims.
    started_at = now_tz()
    snapshot = build_snapshot(
        item_price=insured.unit_price,
        coverage_amount=insurance.coverage_amount,
        coverage_period_days=insurance.coverage_period_days,
        terms_version=insurance.terms_version,
        started_at=started_at,
    )
    # При краже и полной гибели сервис подставляет цену товара (models.EventClaim).
    damage = damage_amount if damage_amount is not None else Decimal(insured.unit_price)
    event = EventClaim(event_code=code, event_date=moment.date(), damage_amount=damage)

    result = calculate_payout(snapshot, event, event_rules)
    if result.error is not None:
        raise validation_error(
            "Симуляция невозможна: некорректные условия полиса",
            {"calculation_error": result.error},
        )

    risk_name = RISK_CATALOG.get(code, code)
    premium = calc_premium(items_total(items), insurance.premium_percent)
    return {
        "cart_id": cart.id,
        "risk_code": code,
        "risk_name": risk_name,
        "occurred_at": moment.isoformat(),
        "damage_amount": str(round2(damage)),
        "insured_item": {
            "product_id": insured.product_id,
            "name": products[insured.product_id].name,
            "price": insured.unit_price,
        },
        "premium": premium,
        "coverage_amount": insurance.coverage_amount,
        "coverage_period_days": insurance.coverage_period_days,
        "terms_version": insurance.terms_version,
        "verdict": result.verdict,
        "amount": str(round2(result.amount)),
        "amount_rub": amount_to_rub(result.amount),
        "reason_code": result.reason_code,
        "clause_id": result.clause_id,
        "clause_code": result.clause_code,
        "citation": result.citation,
        "clause_text": result.clause_text,
        "message": _message(result, risk_name),
        "breakdown": [
            {
                "step": step.step,
                "formula": step.formula,
                "value": str(round2(step.value)),
            }
            for step in result.breakdown
        ],
    }
