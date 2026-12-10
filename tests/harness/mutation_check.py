# -*- coding: utf-8 -*-
"""Sanity-проверка harness (дизайн harness § 10).

Независимая параметрическая реализация формул Спецификации с «ручками» мутаций.
1) Вариант по умолчанию (spec) обязан совпасть со всеми ожиданиями GOLDEN и
   BOUNDARIES — sanity независимого оракула.
2) Каждый мутант обязан быть пойман хотя бы одним кейсом (иначе кейс слабый).

Запуск: python tests/harness/mutation_check.py
"""

import sys
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from insurance_core.risk_codes import canonical_risk_code  # noqa: E402
from insurance_core.rules import load_rules  # noqa: E402
from tests.factories import D, make_event, make_policy  # noqa: E402
from tests.golden_data import GOLDEN  # noqa: E402
from tests.unit.test_boundaries import BOUNDARIES  # noqa: E402

ZERO = D("0.00")


def variant(
    policy,
    event,
    rule,
    *,
    order="spec",
    rounding=ROUND_HALF_UP,
    wear_mode="cap",
    months_mode="full",
    franchise_clause=True,
):
    """Независимый расчёт с ручками мутаций (только для проверки harness)."""

    def r2(x):
        return x.quantize(D("0.01"), rounding=rounding)

    if not rule.covered:
        return {
            "verdict": "denial",
            "amount": ZERO,
            "reason": "not_covered",
            "clause": rule.clause_code,
            "clause_ok": True,
            "steps": {"coverage": ZERO},
        }

    if months_mode == "full":
        p, e = policy.purchase_date, event.event_date
        months = (e.year - p.year) * 12 + (e.month - p.month)
        if e.day < p.day:
            months -= 1
        months = max(0, months)
    else:  # мутант: дни/30 без floor по календарным месяцам
        months = (event.event_date - policy.purchase_date).days // 30

    residual = max(policy.wear.min_residual, D(1) - policy.wear.rate_per_month * months)
    actual = r2(policy.item_price * residual)
    if wear_mode == "cap":
        loss = min(event.damage_amount, actual, policy.sum_insured)
    else:  # мутант: износ умножает ущерб
        loss = min(r2(event.damage_amount * residual), policy.sum_insured)
    prop = r2(loss * rule.payout_ratio)
    fr = (
        policy.franchise.value
        if policy.franchise.type == "fixed"
        else r2(loss * policy.franchise.value)
    )

    if order == "spec":
        after = max(ZERO, prop - fr)
        amount = min(after, rule.max_amount)
    elif order == "franchise_first":  # мутант: франшиза до коэффициента
        after = max(ZERO, loss - fr)
        amount = min(r2(after * rule.payout_ratio), rule.max_amount)
    else:  # мутант: лимит до франшизы
        after = max(ZERO, prop - fr)
        amount = max(ZERO, min(prop, rule.max_amount) - fr)

    if event.damage_amount == 0:
        verdict, reason, clause, clause_ok = "denial", "zero_loss", "4.2", True
    elif amount == 0:
        verdict, reason, clause = "denial", "below_franchise", "4.1"
        clause_ok = franchise_clause
    else:
        verdict, reason, clause, clause_ok = (
            "payout",
            None,
            rule.clause_code,
            True,
        )

    return {
        "verdict": verdict,
        "amount": amount,
        "reason": reason,
        "clause": clause,
        "clause_ok": clause_ok,
        "steps": {
            "wear": actual,
            "loss_base": loss,
            "proportional": prop,
            "franchise": after,
            "limit": amount,
        },
    }


def mismatches(got, verdict, amount, reason, clause, steps=None):
    bad = []
    if got["verdict"] != verdict:
        bad.append("verdict")
    if got["amount"] != D(amount):
        bad.append("amount")
    if got["reason"] != reason:
        bad.append("reason")
    if got["clause"] != clause:
        bad.append("clause")
    if not got["clause_ok"]:
        bad.append("clause_text")
    if steps:
        for name, value in steps.items():
            if got["steps"].get(name) != D(value):
                bad.append(f"step:{name}")
    return bad


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    rules = load_rules()

    cases = []
    for g in GOLDEN:
        cases.append(
            (
                g["id"],
                make_policy(**g["policy"]),
                make_event(**g["event"]),
                g["verdict"],
                g["amount"],
                g["reason"],
                g["clause"],
                g["steps"],
            )
        )
    for name, policy, event, expected, _steps in BOUNDARIES:
        cases.append((name, policy, event, *expected, None))

    # 1) sanity: spec-вариант совпадает со всеми ожиданиями
    for cid, policy, event, verdict, amount, reason, clause, steps in cases:
        got = variant(policy, event, rules[canonical_risk_code(event.event_code)])
        bad = mismatches(got, verdict, amount, reason, clause, steps)
        if bad:
            print(f"ORACLE MISMATCH {cid}: {bad}")
            return 1
    print(f"oracle sanity: {len(cases)} cases match spec expectations")

    # 2) каждый мутант должен быть пойман
    mutants = [
        ("franchise_before_proportional", {"order": "franchise_first"}),
        ("limit_before_franchise", {"order": "limit_first"}),
        ("half_even_rounding", {"rounding": ROUND_HALF_EVEN}),
        ("wear_multiplies_damage", {"wear_mode": "multiply"}),
        ("franchise_denial_no_clause", {"franchise_clause": False}),
        ("months_days30", {"months_mode": "days30"}),
    ]
    all_detected = True
    for name, knobs in mutants:
        caught_by = []
        for (
            cid,
            policy,
            event,
            verdict,
            amount,
            reason,
            clause,
            steps,
        ) in cases:
            got = variant(
                policy,
                event,
                rules[canonical_risk_code(event.event_code)],
                **knobs,
            )
            if mismatches(got, verdict, amount, reason, clause, steps):
                caught_by.append(cid)
        detected = bool(caught_by)
        all_detected &= detected
        print(
            f"mutant {name}: {'DETECTED' if detected else 'NOT DETECTED'} "
            f"by {len(caught_by)} cases ({', '.join(caught_by[:4])})"
        )
    return 0 if all_detected else 1


if __name__ == "__main__":
    sys.exit(main())
