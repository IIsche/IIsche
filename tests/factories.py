# -*- coding: utf-8 -*-
"""Фабрики и хелперы тестов (дизайн harness § 8).

Фабрики содержат только данные, без формул расчёта. Параметры франшизы/износа
пинятся явно константами, чтобы ожидания не зависели от конфига реализации.
"""

from datetime import date
from decimal import Decimal

from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import round2

# Запиненные дефолты Спецификации § 8 (дублируются намеренно).
PINNED_FRANCHISE = {"type": "fixed", "value": Decimal("500.00")}
PINNED_WEAR = {
    "rate_per_month": Decimal("0.015"),
    "min_residual": Decimal("0.20"),
}


def D(value) -> Decimal:
    """Единственный способ создавать деньги в тестах."""
    return Decimal(str(value))


def make_policy(**overrides) -> PolicySnapshot:
    base = dict(
        policy_id="P-TEST",
        item_price=D("60000.00"),
        sum_insured=D("60000.00"),
        purchase_date=date(2026, 1, 15),
        terms_version="1.0.0",
        franchise=FranchiseSpec(**PINNED_FRANCHISE),
        wear=WearSpec(**PINNED_WEAR),
    )
    base.update(overrides)
    return PolicySnapshot(**base)


def make_event(code: str, **overrides) -> EventClaim:
    base = dict(
        event_code=code,
        event_date=date(2026, 7, 20),
        damage_amount=D("20000.00"),
    )
    base.update(overrides)
    return EventClaim(**base)


def assert_result(res, verdict, amount, reason, clause) -> None:
    """Общий ассерт: вердикт, сумма, причина, цитата, 2 знака (harness § 8)."""
    assert res.error is None, f"unexpected validation error: {res.error}"
    assert res.verdict == verdict
    assert res.amount == D(amount), f"amount {res.amount} != {amount}"
    assert res.reason_code == reason
    assert res.clause_code == clause
    assert res.clause_text.strip(), "clause_text must be non-empty (ТЗ 7.3)"
    assert res.amount == round2(res.amount), "amount must have 2 decimal places"
