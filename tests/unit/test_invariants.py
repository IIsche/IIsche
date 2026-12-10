# -*- coding: utf-8 -*-
"""Слой 3: инварианты Спецификации § 10 + seeded-sweep (harness § 6)."""

import copy
import random
from datetime import date

from insurance_core.payout_calculator import calculate_payout, round2
from tests.factories import D, make_event, make_policy

CODES = [
    "FALL",
    "LIQUID",
    "MECHANICAL",
    "THEFT_HOME",
    "FIRE",
    "POWER_SURGE",
    "THEFT_STREET",
    "LOSS",
    "WEAR",
    "SOFTWARE",
    "NEGLIGENCE",
    "INTENT",
]
COVERED_CLAUSES = {"2.1", "2.2", "2.3", "2.4", "2.5", "2.6"}


def add_months(d: date, m: int) -> date:
    total = d.month - 1 + m
    return date(d.year + total // 12, total % 12 + 1, d.day)


def check_invariants(res, policy, event, rule):
    assert res.error is None
    # 1. границы суммы; 2. два знака
    assert res.amount >= 0
    assert res.amount == round2(res.amount)
    if res.verdict == "denial":
        assert res.amount == 0
        # 5. любой отказ — с цитатой и clause_id (ТЗ 7.3, B1-19)
        assert res.clause_text.strip()
        assert res.clause_id.strip()
    if res.verdict == "payout":
        # 6. выплата > 0 и цитата покрывающего пункта
        assert res.amount > 0
        assert res.clause_code in COVERED_CLAUSES
        assert res.clause_id.startswith("COVERAGE-")
        actual = next(s.value for s in res.breakdown if s.step == "wear")
        assert res.amount <= min(
            rule.max_amount, policy.sum_insured, event.damage_amount, actual
        )
    # 8. аудируемость breakdown
    assert res.breakdown[-1].value == res.amount


def test_seeded_sweep(rules):
    rng = random.Random(42)
    for _ in range(1000):
        price = D(rng.randint(300, 200000))
        si = price if rng.random() < 0.7 else D(rng.randint(300, 200000))
        months = rng.randint(0, 120)
        purchase = date(2020, 1, 15)
        event_date = add_months(purchase, months)
        damage = D(rng.randint(0, int(price * 3 // 2)))
        code = rng.choice(CODES)
        if rng.random() < 0.5:
            franchise = {
                "type": "fixed",
                "value": str(D(rng.randint(0, 2000))),
            }
        else:
            franchise = {
                "type": "percent",
                "value": str(D(rng.randint(0, 30)) / 100),
            }
        wear = {
            "rate_per_month": str(D(rng.randint(0, 50)) / 1000),
            "min_residual": str(D(rng.randint(10, 50)) / 100),
        }
        policy = make_policy(
            item_price=price,
            sum_insured=si,
            purchase_date=purchase,
            franchise=franchise,
            wear=wear,
        )
        event = make_event(code, event_date=event_date, damage_amount=damage)
        res = calculate_payout(policy, event, rules)
        check_invariants(res, policy, event, rules[code])


def test_monotonicity(rules):
    base_policy = make_policy()
    base_event = make_event("FALL")
    base = calculate_payout(base_policy, base_event, rules).amount

    # рост ущерба не уменьшает выплату
    for add in (1000, 5000, 40000):
        ev = make_event("FALL", damage_amount=D(20000 + add))
        assert calculate_payout(base_policy, ev, rules).amount >= base

    # рост франшизы не увеличивает выплату
    for fr in (600, 1000, 20000):
        pol = make_policy(franchise={"type": "fixed", "value": str(D(fr))})
        assert calculate_payout(pol, base_event, rules).amount <= base

    # рост ставки износа не увеличивает выплату
    for rate in ("0.02", "0.03", "0.1"):
        pol = make_policy(wear={"rate_per_month": rate, "min_residual": "0.20"})
        assert calculate_payout(pol, base_event, rules).amount <= base

    # более поздняя дата события (больше месяцев) не увеличивает выплату
    for later in (date(2026, 8, 20), date(2027, 1, 20), date(2030, 1, 20)):
        ev = make_event("FALL", event_date=later)
        assert calculate_payout(base_policy, ev, rules).amount <= base


def test_purity(rules):
    policy = make_policy()
    event = make_event("FALL")
    policy_copy, event_copy, rules_copy = (
        copy.deepcopy(policy),
        copy.deepcopy(event),
        copy.deepcopy(rules),
    )

    res1 = calculate_payout(policy, event, rules)
    # входы не мутируются
    assert policy == policy_copy
    assert event == event_copy
    assert rules == rules_copy
    # детерминизм: повторный вызов идентичен
    res2 = calculate_payout(policy, event, rules)
    assert res1 == res2
