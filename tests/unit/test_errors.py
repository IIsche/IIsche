# -*- coding: utf-8 -*-
"""Слой 4: валидация входов (Спецификация § 7). Ошибка != отказ."""

from datetime import date

import pytest

from insurance_core.payout_calculator import calculate_payout
from tests.factories import D, make_event, make_policy


def _bad_rule(rules, **update):
    out = dict(rules)
    out["FALL"] = rules["FALL"].model_copy(update=update)
    return out


# (id, ожидаемый код ошибки, policy, event, обновление правила)
ERROR_CASES = [
    (
        "unknown_event_code",
        "unknown_event_code",
        make_policy(),
        make_event("Взлом"),
        {},
    ),
    (
        "price_zero",
        "negative_amount",
        make_policy(item_price="0"),
        make_event("FALL"),
        {},
    ),
    (
        "price_neg",
        "negative_amount",
        make_policy(item_price="-1"),
        make_event("FALL"),
        {},
    ),
    (
        "si_zero",
        "negative_amount",
        make_policy(sum_insured="0"),
        make_event("FALL"),
        {},
    ),
    (
        "damage_neg",
        "negative_amount",
        make_policy(),
        make_event("FALL", damage_amount="-1"),
        {},
    ),
    (
        "bad_coverage_period",
        "bad_coverage_period",
        make_policy(coverage_start=date(2026, 2, 1), coverage_end=date(2026, 1, 1)),
        make_event("FALL"),
        {},
    ),
    (
        "franchise_neg",
        "bad_franchise",
        make_policy(franchise={"type": "fixed", "value": "-1"}),
        make_event("FALL"),
        {},
    ),
    (
        "franchise_percent_gt1",
        "bad_franchise",
        make_policy(franchise={"type": "percent", "value": "1.5"}),
        make_event("FALL"),
        {},
    ),
    (
        "franchise_type",
        "bad_franchise",
        make_policy(franchise={"type": "conditional", "value": "100"}),
        make_event("FALL"),
        {},
    ),
    (
        "wear_rate_neg",
        "bad_wear",
        make_policy(wear={"rate_per_month": "-0.1", "min_residual": "0.2"}),
        make_event("FALL"),
        {},
    ),
    (
        "wear_rate_gt1",
        "bad_wear",
        make_policy(wear={"rate_per_month": "1.5", "min_residual": "0.2"}),
        make_event("FALL"),
        {},
    ),
    (
        "wear_residual_zero",
        "bad_wear",
        make_policy(wear={"rate_per_month": "0.015", "min_residual": "0"}),
        make_event("FALL"),
        {},
    ),
    (
        "wear_residual_gt1",
        "bad_wear",
        make_policy(wear={"rate_per_month": "0.015", "min_residual": "1.5"}),
        make_event("FALL"),
        {},
    ),
    (
        "rule_ratio",
        "bad_rule",
        make_policy(),
        make_event("FALL"),
        {"payout_ratio": D("1.5")},
    ),
    (
        "rule_cap_neg",
        "bad_rule",
        make_policy(),
        make_event("FALL"),
        {"max_amount": D("-1")},
    ),
    (
        "rule_clause_empty",
        "bad_rule",
        make_policy(),
        make_event("FALL"),
        {"clause_text": "  "},
    ),
    (
        "rule_clause_id_empty",
        "bad_rule",
        make_policy(),
        make_event("FALL"),
        {"clause_id": ""},
    ),
    (
        "rule_citation_empty",
        "bad_rule",
        make_policy(),
        make_event("FALL"),
        {"citation": ""},
    ),
    (
        "terms_version_mismatch",
        "terms_version_mismatch",
        make_policy(terms_version="0.9.0"),
        make_event("FALL"),
        {},
    ),
]


@pytest.mark.parametrize(
    "name,expected_code,policy,event,rule_update",
    ERROR_CASES,
    ids=[c[0] for c in ERROR_CASES],
)
def test_validation_errors(name, expected_code, policy, event, rule_update, rules):
    use_rules = _bad_rule(rules, **rule_update) if rule_update else rules
    res = calculate_payout(policy, event, use_rules)
    assert res.error == expected_code
    # ошибка контракта: вердикт не формируется (инвариант 7)
    assert res.verdict is None
    assert res.reason_code is None
