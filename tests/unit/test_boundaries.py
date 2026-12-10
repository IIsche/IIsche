# -*- coding: utf-8 -*-
"""Слой 2: матрица границ механизмов (harness § 5)."""

from datetime import date

import pytest

from insurance_core.payout_calculator import calculate_payout
from tests.factories import D, assert_result, make_event, make_policy

JAN = date(2026, 1, 1)
EVENT = date(2026, 1, 10)  # months = 0


def _policy(**kw):
    base = dict(item_price="10000.00", sum_insured="10000.00", purchase_date=JAN)
    base.update(kw)
    return make_policy(**base)


def _steps(res):
    return {s.step: s.value for s in res.breakdown}


BOUNDARIES = [
    # франшиза == proportional -> отказ below_franchise
    (
        "franchise_eq_proportional",
        _policy(),
        make_event("Пожар", event_date=EVENT, damage_amount="500.00"),
        ("denial", "0.00", "below_franchise", "4.1"),
        {},
    ),
    # франшиза на 0.01 меньше proportional -> выплата 0.01
    (
        "franchise_one_kopeck_below",
        _policy(),
        make_event("Пожар", event_date=EVENT, damage_amount="500.01"),
        ("payout", "0.01", None, "2.5"),
        {},
    ),
    # percent-франшиза: 33.33 * 10% = 3.333 -> 3.33 (округление шага)
    (
        "percent_franchise_rounding",
        _policy(franchise={"type": "percent", "value": "0.10"}),
        make_event("Пожар", event_date=EVENT, damage_amount="33.33"),
        ("payout", "30.00", None, "2.5"),
        {"franchise": "30.00"},
    ),
    # граница месяцев: 31.01 -> 28.02 = 0 полных месяцев
    (
        "months_floor_zero",
        _policy(purchase_date=date(2026, 1, 31)),
        make_event("Падение", event_date=date(2026, 2, 28), damage_amount="10000.00"),
        ("payout", "7500.00", None, "2.1"),
        {"wear": "10000.00"},
    ),
    # граница месяцев: 15.01 -> 14.07 = 5 (не 6)
    (
        "months_floor_five",
        _policy(purchase_date=date(2026, 1, 15)),
        make_event("Падение", event_date=date(2026, 7, 14), damage_amount="10000.00"),
        ("payout", "6900.00", None, "2.1"),
        {"wear": "9250.00"},
    ),
    # rate = 0: износа нет даже через 60 месяцев
    (
        "wear_rate_zero",
        _policy(
            wear={"rate_per_month": "0", "min_residual": "0.20"},
            purchase_date=date(2021, 1, 1),
        ),
        make_event("Пожар", event_date=date(2026, 1, 1), damage_amount="10000.00"),
        ("payout", "9500.00", None, "2.5"),
        {"wear": "10000.00"},
    ),
    # min_residual = 1: стоимость не снижается
    (
        "wear_residual_one",
        _policy(
            wear={"rate_per_month": "0.015", "min_residual": "1"},
            purchase_date=date(2021, 1, 1),
        ),
        make_event("Пожар", event_date=date(2026, 1, 1), damage_amount="10000.00"),
        ("payout", "9500.00", None, "2.5"),
        {"wear": "10000.00"},
    ),
    # rate = 1: сразу пол остаточной стоимости
    (
        "wear_rate_one_floor",
        _policy(wear={"rate_per_month": "1", "min_residual": "0.20"}),
        make_event("Пожар", event_date=date(2026, 2, 1), damage_amount="10000.00"),
        ("payout", "1500.00", None, "2.5"),
        {"wear": "2000.00"},
    ),
    # комбинация: износ (пол) + percent-франшиза
    (
        "wear_floor_plus_percent",
        make_policy(
            item_price="50000.00",
            sum_insured="50000.00",
            purchase_date=date(2021, 1, 1),
            franchise={"type": "percent", "value": "0.10"},
        ),
        make_event("Пожар", event_date=date(2026, 1, 1), damage_amount="50000.00"),
        ("payout", "9000.00", None, "2.5"),
        {"wear": "10000.00", "franchise": "9000.00"},
    ),
    # ROUND_HALF_UP: 3.57 * 0.75 = 2.6775 -> 2.68
    (
        "half_up_extra",
        _policy(franchise={"type": "fixed", "value": "0.00"}),
        make_event("Скачок", event_date=EVENT, damage_amount="3.57"),
        ("payout", "2.68", None, "2.6"),
        {"proportional": "2.68"},
    ),
    # ROUND_HALF_UP на точной половине с чётной предыдущей цифрой:
    # 10.06 * 0.75 = 7.545 -> 7.55 (HALF_EVEN дал бы 7.54)
    (
        "half_up_tie_even",
        _policy(franchise={"type": "fixed", "value": "0.00"}),
        make_event("Скачок", event_date=EVENT, damage_amount="10.06"),
        ("payout", "7.55", None, "2.6"),
        {"proportional": "7.55"},
    ),
    # лимит события связывает, итог ровно на лимите
    (
        "limit_binds_round",
        _policy(item_price="60000.00", sum_insured="60000.00"),
        make_event("Скачок", event_date=EVENT, damage_amount="60000.00"),
        ("payout", "40000.00", None, "2.6"),
        {"limit": "40000.00"},
    ),
]


@pytest.mark.parametrize(
    "name,policy,event,expected,steps",
    BOUNDARIES,
    ids=[b[0] for b in BOUNDARIES],
)
def test_boundaries(name, policy, event, expected, steps, rules):
    res = calculate_payout(policy, event, rules)
    assert_result(res, *expected)
    got = _steps(res)
    for step_name, value in steps.items():
        assert got[step_name] == D(value), (
            f"{name}/{step_name}: {got[step_name]} != {value}"
        )
