# -*- coding: utf-8 -*-
"""Слой 1: golden-тесты G1–G12 + все 12 кодов событий (harness § 4)."""

from datetime import date

import pytest

from insurance_core.payout_calculator import calculate_payout
from tests.factories import D, assert_result, make_event, make_policy
from tests.golden_data import GOLDEN

CLAUSE_ID_BY_NUMBER = {
    "2.1": "COVERAGE-1",
    "2.2": "COVERAGE-2",
    "2.3": "COVERAGE-3",
    "2.4": "COVERAGE-4",
    "2.5": "COVERAGE-5",
    "2.6": "COVERAGE-6",
    "3.4": "EXCLUSION-7",
    "3.5": "EXCLUSION-8",
    "3.6": "EXCLUSION-9",
    "3.7": "EXCLUSION-10",
    "3.8": "EXCLUSION-11",
    "3.9": "EXCLUSION-12",
    "4.1": "FRANCHISE-1",
    "4.2": "ZERO-LOSS-1",
}


@pytest.mark.parametrize("case", GOLDEN, ids=[c["id"] for c in GOLDEN])
def test_golden(case, rules):
    policy = make_policy(**case["policy"])
    event = make_event(**case["event"])
    res = calculate_payout(policy, event, rules)

    assert_result(res, case["verdict"], case["amount"], case["reason"], case["clause"])
    assert res.clause_id == CLAUSE_ID_BY_NUMBER[case["clause"]]
    assert res.citation.startswith("П.")

    steps = {s.step: s.value for s in res.breakdown}
    assert set(steps) == set(case["steps"]), (
        "breakdown must contain exactly the expected steps"
    )
    for name, value in case["steps"].items():
        assert steps[name] == D(value), f"step {name}: {steps[name]} != {value}"
    # Инвариант 8: последний шаг расшифровки равен итогу.
    assert res.breakdown[-1].value == res.amount


# Один полис-фикстура, months=0, damage=10000: все 12 утверждённых risk_code.
ALL_CODES_EXPECT = {
    "FALL": ("payout", "7500.00", None, "2.1", "COVERAGE-1"),
    "LIQUID": ("payout", "6500.00", None, "2.2", "COVERAGE-2"),
    "MECHANICAL": ("payout", "5500.00", None, "2.3", "COVERAGE-3"),
    "THEFT_HOME": ("payout", "9500.00", None, "2.4", "COVERAGE-4"),
    "FIRE": ("payout", "9500.00", None, "2.5", "COVERAGE-5"),
    "POWER_SURGE": ("payout", "7000.00", None, "2.6", "COVERAGE-6"),
    "THEFT_STREET": ("denial", "0.00", "not_covered", "3.4", "EXCLUSION-7"),
    "LOSS": ("denial", "0.00", "not_covered", "3.5", "EXCLUSION-8"),
    "WEAR": ("denial", "0.00", "not_covered", "3.6", "EXCLUSION-9"),
    "SOFTWARE": ("denial", "0.00", "not_covered", "3.7", "EXCLUSION-10"),
    "NEGLIGENCE": ("denial", "0.00", "not_covered", "3.8", "EXCLUSION-11"),
    "INTENT": ("denial", "0.00", "not_covered", "3.9", "EXCLUSION-12"),
}


@pytest.mark.parametrize("code", list(ALL_CODES_EXPECT))
def test_all_event_codes(code, rules):
    policy = make_policy(purchase_date=date(2026, 1, 1))
    event = make_event(code, event_date=date(2026, 1, 10), damage_amount=D("10000.00"))
    res = calculate_payout(policy, event, rules)
    verdict, amount, reason, clause, clause_id = ALL_CODES_EXPECT[code]
    assert_result(res, verdict, amount, reason, clause)
    assert res.clause_id == clause_id
