# -*- coding: utf-8 -*-
"""Совместимость с утверждёнными контрактами Backend-1.

docs/data-model.md: risk_code, clause_id, citation, payout_percent (int),
max_payout (int), rule_type, terms_version, EXCLUSION-0.
docs/api-contract.md: состав CoverageRule для product coverage.
"""

from datetime import date

import pytest

from insurance_core.coverage_rules import (
    CoverageRule,
    event_rules_from_coverage_rules,
)
from insurance_core.payout_calculator import amount_to_rub, calculate_payout
from insurance_core.risk_codes import clause_for
from tests.factories import D, make_event, make_policy

FIXED_0 = {"type": "fixed", "value": "0"}
NO_WEAR = {"rate_per_month": "0", "min_residual": "1"}


def make_coverage_rules() -> list[CoverageRule]:
    """Точный состав из docs/api-contract.md § 4 (6 coverage + limit + exclusions)."""
    rows = [
        ("COVERAGE-1", "FALL", 80, 50000, "П. 2.1", "Падение"),
        ("COVERAGE-2", "LIQUID", 70, 50000, "П. 2.2", "Жидкость"),
        ("COVERAGE-3", "MECHANICAL", 60, 30000, "П. 2.3", "Механика"),
        ("COVERAGE-4", "THEFT_HOME", 100, 50000, "П. 2.4", "Кража из дома"),
        ("COVERAGE-5", "FIRE", 100, 50000, "П. 2.5", "Пожар"),
        ("COVERAGE-6", "POWER_SURGE", 75, 40000, "П. 2.6", "Скачок"),
    ]
    items = [
        CoverageRule(
            clause_id=cid,
            clause_text=text,
            rule_type="coverage",
            risk_code=code,
            payout_percent=pct,
            max_payout=cap,
            citation=citation,
            terms_version="1.0.0",
        )
        for cid, code, pct, cap, citation, text in rows
    ]
    items.append(
        CoverageRule(
            clause_id="LIMIT-1",
            rule_type="limit",
            clause_text="Сумма выплаты не превышает страховую сумму",
            terms_version="1.0.0",
        )
    )
    items.append(
        CoverageRule(
            clause_id="EXCLUSION-0",
            rule_type="exclusion",
            clause_text="События до начала срока страхования не покрываются",
            citation="EXCLUSION-0",
            terms_version="1.0.0",
        )
    )
    exclusions = [
        ("EXCLUSION-7", "THEFT_STREET", "П. 3.4"),
        ("EXCLUSION-8", "LOSS", "П. 3.5"),
        ("EXCLUSION-9", "WEAR", "П. 3.6"),
        ("EXCLUSION-10", "SOFTWARE", "П. 3.7"),
        ("EXCLUSION-11", "NEGLIGENCE", "П. 3.8"),
        ("EXCLUSION-12", "INTENT", "П. 3.9"),
    ]
    items += [
        CoverageRule(
            clause_id=cid,
            clause_text=f"Исключение {citation}",
            rule_type="exclusion",
            risk_code=code,
            citation=citation,
            terms_version="1.0.0",
        )
        for cid, code, citation in exclusions
    ]
    return items


def test_adapter_builds_all_12_risk_rules():
    rules = event_rules_from_coverage_rules(make_coverage_rules())
    assert len(rules) == 12
    assert rules["FALL"].payout_ratio == D("0.8")
    assert rules["FALL"].max_amount == D("50000")
    assert rules["FALL"].clause_id == "COVERAGE-1"
    assert rules["FALL"].citation == "П. 2.1"
    assert rules["THEFT_STREET"].covered is False
    assert rules["THEFT_STREET"].clause_id == "EXCLUSION-7"
    assert "LIMIT-1" not in {r.clause_id for r in rules.values()}


def test_adapter_calculates_80_percent():
    rules = event_rules_from_coverage_rules(make_coverage_rules())
    policy = make_policy(
        item_price="10000.00",
        sum_insured="10000.00",
        purchase_date=date(2026, 1, 1),
        franchise=FIXED_0,
        wear=NO_WEAR,
        terms_version="1.0.0",
    )
    event = make_event(
        "FALL", event_date=date(2026, 1, 10), damage_amount=D("10000.00")
    )
    res = calculate_payout(policy, event, rules)
    assert res.verdict == "payout"
    assert res.amount == D("8000.00")
    assert res.clause_id == "COVERAGE-1"
    assert res.citation == "П. 2.1"


def test_adapter_exclusion_uses_approved_clause_id():
    rules = event_rules_from_coverage_rules(make_coverage_rules())
    res = calculate_payout(make_policy(), make_event("THEFT_STREET"), rules)
    assert res.verdict == "denial"
    assert res.reason_code == "not_covered"
    assert res.clause_id == "EXCLUSION-7"
    assert res.citation == "П. 3.4"


@pytest.mark.parametrize(
    "event_date,verdict,clause_id",
    [
        (date(2025, 12, 31), "denial", "EXCLUSION-0"),
        (date(2026, 1, 1), "payout", "COVERAGE-1"),
        (date(2026, 12, 31), "payout", "COVERAGE-1"),
        (date(2027, 1, 1), "denial", "EXCLUSION-0"),
    ],
)
def test_coverage_period_exclusion_0(event_date, verdict, clause_id, rules):
    policy = make_policy(
        purchase_date=date(2025, 12, 1),
        coverage_start=date(2026, 1, 1),
        coverage_end=date(2026, 12, 31),
        terms_version="1.0.0",
    )
    event = make_event("FALL", event_date=event_date, damage_amount=D("10000.00"))
    res = calculate_payout(policy, event, rules)
    assert res.verdict == verdict
    assert res.clause_id == clause_id
    assert res.clause_text.strip()
    if verdict == "denial":
        assert res.reason_code == "not_covered"
        assert res.amount == D("0.00")


def test_terms_version_accepted_when_matching(rules):
    policy = make_policy(terms_version="1.0.0")
    res = calculate_payout(policy, make_event("FALL"), rules)
    assert res.error is None
    assert res.terms_version == "1.0.0"


def test_cyrillic_and_latin_codes_are_equivalent(rules):
    policy = make_policy()
    latin = calculate_payout(policy, make_event("FALL"), rules)
    cyrillic = calculate_payout(policy, make_event("Падение"), rules)
    assert latin.amount == cyrillic.amount
    assert latin.clause_id == cyrillic.clause_id


@pytest.mark.parametrize(
    "amount,expected",
    [("28187.50", 28188), ("7.58", 8), ("0.49", 0), ("0.50", 1), ("0.00", 0)],
)
def test_amount_to_rub_boundary(amount, expected):
    """data-model.md: деньги в хранилище — целые рубли."""
    assert amount_to_rub(D(amount)) == expected


def test_clause_for_unknown_returns_empty():
    assert clause_for("UNKNOWN") == ("", "")
