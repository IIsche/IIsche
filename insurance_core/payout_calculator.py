# -*- coding: utf-8 -*-
"""Калькулятор страховой выплаты — чистая арифметика, без LLM/БД/сети.

Спецификация: docs/payout_calculator_spec.md.
Порядок шагов (часть контракта):
  валидация -> срок действия -> покрытие -> износ -> признанный убыток ->
  пропорциональный коэффициент -> франшиза -> лимит -> вердикт.

Деньги: Decimal, round2 = ROUND_HALF_UP до 0.01 на каждом шаге (§ 5).
Совместимость: канонические risk_code — латиница из docs/data-model.md,
кириллические коды — алиасы; результат содержит clause_id/citation
утверждённой CoverageRule.
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping, Optional

from . import config
from .models import EventClaim, EventRule, PayoutResult, PolicySnapshot, Step
from .risk_codes import canonical_risk_code

ZERO = Decimal("0.00")
ONE = Decimal("1")


def round2(value: Decimal) -> Decimal:
    """Квантование до копеек, ROUND_HALF_UP (Спецификация § 5)."""
    return value.quantize(config.MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def amount_to_rub(value: Decimal) -> int:
    """Граница с хранилищем: целые рубли (data-model.md), ROUND_HALF_UP.

    Внутри калькулятора суммы остаются Decimal, чтобы не терять копейки
    в расчёте; округление до int выполняется только при сохранении/выводе.
    """
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def full_months(purchase: date, event: date) -> int:
    """Полные месяцы между датами (Спецификация § 4.1), без внешних библиотек."""
    months = (event.year - purchase.year) * 12 + (event.month - purchase.month)
    if event.day < purchase.day:
        months -= 1
    return max(0, months)


def _money(value: Decimal) -> str:
    return str(round2(value))


def _rule_for(
    event: EventClaim, rules: Mapping[str, EventRule]
) -> tuple[str, Optional[EventRule]]:
    code = canonical_risk_code(event.event_code)
    return code, rules.get(code)


def _validate(
    policy: PolicySnapshot, event: EventClaim, rules: Mapping[str, EventRule]
) -> Optional[str]:
    """ШАГ 0. Коды ошибок — Спецификация § 7. Ошибка != отказ."""
    _code, rule = _rule_for(event, rules)
    if rule is None:
        return "unknown_event_code"
    if policy.item_price <= 0 or policy.sum_insured <= 0 or event.damage_amount < 0:
        return "negative_amount"
    if (
        policy.coverage_start is not None
        and policy.coverage_end is not None
        and policy.coverage_end < policy.coverage_start
    ):
        return "bad_coverage_period"
    fr = policy.franchise
    if (
        fr.value < 0
        or fr.type not in ("fixed", "percent")
        or (fr.type == "percent" and fr.value > 1)
    ):
        return "bad_franchise"
    wear = policy.wear
    if not (0 <= wear.rate_per_month <= 1) or not (0 < wear.min_residual <= 1):
        return "bad_wear"
    if (
        not (0 <= rule.payout_ratio <= 1)
        or rule.max_amount < 0
        or not rule.clause_text.strip()
        or not rule.clause_id.strip()
        or not rule.citation.strip()
    ):
        return "bad_rule"
    if (
        policy.terms_version
        and rule.terms_version
        and policy.terms_version != rule.terms_version
    ):
        return "terms_version_mismatch"
    return None


def _outside_coverage_period(policy: PolicySnapshot, event: EventClaim) -> bool:
    """EXCLUSION-0 (data-model.md): событие вне срока страхования.

    Если coverage_start не задан, для обратной совместимости началом
    считается purchase_date.
    """
    start = policy.coverage_start or policy.purchase_date
    if event.event_date < start:
        return True
    return policy.coverage_end is not None and event.event_date > policy.coverage_end


def _franchise_clause(policy: PolicySnapshot) -> tuple[str, str, str, str]:
    fr = policy.franchise
    if fr.type == "percent":
        rendered = f"{_money(fr.value * 100)}% от признанного убытка"
    else:
        rendered = f"{_money(fr.value)} ₽"
    return (
        config.FRANCHISE_CLAUSE_CODE,
        config.FRANCHISE_CLAUSE_ID,
        f"П. {config.FRANCHISE_CLAUSE_CODE}",
        config.FRANCHISE_CLAUSE_TEMPLATE.format(value=rendered),
    )


def calculate_payout(
    policy: PolicySnapshot, event: EventClaim, rules: Mapping[str, EventRule]
) -> PayoutResult:
    """Чистая функция расчёта выплаты (Спецификация § 4)."""
    error = _validate(policy, event, rules)
    if error is not None:
        return PayoutResult(error=error, amount=ZERO)

    code, rule = _rule_for(event, rules)
    assert rule is not None  # гарантировано валидацией

    # ШАГ 1a. Срок действия полиса (EXCLUSION-0).
    if _outside_coverage_period(policy, event):
        return PayoutResult(
            verdict="denial",
            amount=ZERO,
            reason_code="not_covered",
            clause_code="",
            clause_id=config.COVERAGE_PERIOD_CLAUSE_ID,
            citation=config.COVERAGE_PERIOD_CITATION,
            clause_text=config.COVERAGE_PERIOD_CLAUSE_TEXT,
            terms_version=rule.terms_version,
            breakdown=[
                Step(
                    step="coverage",
                    formula="событие вне срока действия полиса",
                    value=ZERO,
                )
            ],
        )

    # ШАГ 1b. Покрытие риска.
    if not rule.covered:
        return PayoutResult(
            verdict="denial",
            amount=ZERO,
            reason_code="not_covered",
            clause_code=rule.clause_code,
            clause_id=rule.clause_id,
            citation=rule.citation,
            clause_text=rule.clause_text,
            terms_version=rule.terms_version,
            breakdown=[
                Step(
                    step="coverage",
                    formula=f"{code}: не покрывается",
                    value=ZERO,
                )
            ],
        )

    # ШАГ 2. Износ (амортизация стоимости устройства).
    months = full_months(policy.purchase_date, event.event_date)
    residual = max(policy.wear.min_residual, ONE - policy.wear.rate_per_month * months)
    actual_value = round2(policy.item_price * residual)

    # ШАГ 3. Признанный убыток.
    loss_base = min(event.damage_amount, actual_value, policy.sum_insured)

    # ШАГ 4. Пропорциональная выплата (коэффициент события из базы правил).
    proportional = round2(loss_base * rule.payout_ratio)

    # ШАГ 5. Франшиза (безусловная).
    if policy.franchise.type == "percent":
        franchise_amount = round2(loss_base * policy.franchise.value)
    else:
        franchise_amount = policy.franchise.value
    after_franchise = max(ZERO, proportional - franchise_amount)

    # ШАГ 6. Лимит.
    amount = min(after_franchise, rule.max_amount)

    breakdown = [
        Step(
            step="wear",
            formula=(
                f"max({_money(policy.wear.min_residual)}, "
                f"1 - {policy.wear.rate_per_month}*{months}) = "
                f"{residual}; {_money(policy.item_price)} * {residual}"
            ),
            value=actual_value,
        ),
        Step(
            step="loss_base",
            formula=(
                f"min({_money(event.damage_amount)}, {_money(actual_value)}, "
                f"{_money(policy.sum_insured)})"
            ),
            value=loss_base,
        ),
        Step(
            step="proportional",
            formula=f"{_money(loss_base)} * {rule.payout_ratio}",
            value=proportional,
        ),
        Step(
            step="franchise",
            formula=f"{_money(proportional)} - {_money(franchise_amount)}",
            value=after_franchise,
        ),
        Step(
            step="limit",
            formula=f"min({_money(after_franchise)}, {_money(rule.max_amount)})",
            value=amount,
        ),
    ]

    # ШАГ 7. Вердикт.
    if event.damage_amount == 0:
        return PayoutResult(
            verdict="denial",
            amount=ZERO,
            reason_code="zero_loss",
            clause_code=config.ZERO_LOSS_CLAUSE_CODE,
            clause_id=config.ZERO_LOSS_CLAUSE_ID,
            citation=f"П. {config.ZERO_LOSS_CLAUSE_CODE}",
            clause_text=config.ZERO_LOSS_CLAUSE_TEXT,
            terms_version=rule.terms_version,
            breakdown=breakdown,
        )
    if amount == 0:
        clause_code, clause_id, citation, clause_text = _franchise_clause(policy)
        return PayoutResult(
            verdict="denial",
            amount=ZERO,
            reason_code="below_franchise",
            clause_code=clause_code,
            clause_id=clause_id,
            citation=citation,
            clause_text=clause_text,
            terms_version=rule.terms_version,
            breakdown=breakdown,
        )
    return PayoutResult(
        verdict="payout",
        amount=amount,
        reason_code=None,
        clause_code=rule.clause_code,
        clause_id=rule.clause_id,
        citation=rule.citation,
        clause_text=rule.clause_text,
        terms_version=rule.terms_version,
        breakdown=breakdown,
    )
