# -*- coding: utf-8 -*-
"""Слой 5: аудит цитат — 0 отказов без цитаты (ТЗ 7.3, harness § 2/§ 5)."""

from datetime import date

import pytest

from insurance_core.payout_calculator import calculate_payout
from tests.factories import D, make_event, make_policy

# Утверждённые risk_code (docs/data-model.md).
NOT_COVERED = [
    "THEFT_STREET",
    "LOSS",
    "WEAR",
    "SOFTWARE",
    "NEGLIGENCE",
    "INTENT",
]


@pytest.mark.parametrize("code", NOT_COVERED)
def test_denial_not_covered_has_clause(code, rules):
    res = calculate_payout(make_policy(), make_event(code), rules)
    assert res.verdict == "denial"
    assert res.reason_code == "not_covered"
    assert res.clause_code == rules[code].clause_code
    assert res.clause_id == rules[code].clause_id
    assert res.citation == rules[code].citation
    assert res.clause_text.strip()


def test_denial_below_franchise_fixed_has_clause(rules):
    policy = make_policy(
        item_price="3000.00",
        sum_insured="3000.00",
        purchase_date=date(2026, 6, 1),
    )
    event = make_event(
        "MECHANICAL", event_date=date(2026, 6, 1), damage_amount=D("600.00")
    )
    res = calculate_payout(policy, event, rules)
    assert res.reason_code == "below_franchise"
    assert res.clause_code == "4.1"
    assert res.clause_id == "FRANCHISE-1"
    assert res.citation == "П. 4.1"
    assert "500.00 ₽" in res.clause_text


def test_denial_below_franchise_percent_has_clause(rules):
    policy = make_policy(
        item_price="3000.00",
        sum_insured="3000.00",
        purchase_date=date(2026, 6, 1),
        franchise={"type": "percent", "value": "1.0"},
    )
    event = make_event(
        "MECHANICAL", event_date=date(2026, 6, 1), damage_amount=D("600.00")
    )
    res = calculate_payout(policy, event, rules)
    assert res.reason_code == "below_franchise"
    assert res.clause_code == "4.1"
    assert res.clause_id == "FRANCHISE-1"
    assert "100.00%" in res.clause_text


def test_denial_zero_loss_has_clause(rules):
    res = calculate_payout(
        make_policy(), make_event("FALL", damage_amount=D("0")), rules
    )
    assert res.reason_code == "zero_loss"
    assert res.clause_code == "4.2"
    assert res.clause_id == "ZERO-LOSS-1"
    assert res.citation == "П. 4.2"
    assert res.clause_text.strip()


def test_payout_has_covering_clause(rules):
    res = calculate_payout(make_policy(), make_event("FALL"), rules)
    assert res.verdict == "payout"
    assert res.clause_code == "2.1"
    assert res.clause_id == "COVERAGE-1"
    assert res.citation == "П. 2.1"
    assert res.terms_version == "1.0.0"
    assert res.clause_text.strip()


def test_legacy_cyrillic_code_is_alias(rules):
    """Старые кириллические коды продолжают работать (обратная совместимость)."""
    res = calculate_payout(make_policy(), make_event("Падение"), rules)
    assert res.verdict == "payout"
    assert res.clause_id == "COVERAGE-1"
