# -*- coding: utf-8 -*-
"""Реестр полисов: создание, хранение снимка условий, чтение, заявления."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from insurance_core.models import EventClaim
from insurance_core.payout_calculator import calculate_payout
from insurance_core.policy_registry import (
    PolicyCreate,
    PolicyRegistry,
    RegistryError,
)
from tests.claims_data import policy_payload

OCCURRED = datetime.fromisoformat("2026-06-01T12:00:00+05:00")


@pytest.fixture
def registry(tmp_path):
    return PolicyRegistry(tmp_path / "claims.sqlite3")


def test_create_policy_stores_snapshot(registry):
    policy = registry.create_policy(PolicyCreate(**policy_payload()))

    assert policy.id == "policy-001"
    assert policy.status == "issued"
    assert policy.coverage_amount == 10000
    assert policy.terms_count == 5
    assert policy.issued_at is not None

    stored = registry.get_policy("policy-001")
    assert stored is not None
    assert stored.terms_version == "1.0.0"
    assert stored.insured_item_price == 10000
    assert stored.purchased_at == date(2026, 1, 1)
    assert stored.starts_at.date() == date(2026, 1, 1)

    conditions = registry.get_conditions("policy-001")
    assert conditions is not None
    assert conditions.terms_version == "1.0.0"
    assert len(conditions.terms) == 5
    assert {t.clause_id for t in conditions.terms} == {
        "COVERAGE-1",
        "COVERAGE-2",
        "EXCLUSION-7",
        "LIMIT-1",
        "EXCLUSION-0",
    }
    assert {t.clause_id for t in conditions.terms if t.payout_percent} == {
        "COVERAGE-1",
        "COVERAGE-2",
    }


def test_terms_snapshot_is_immutable_after_creation(registry):
    payload = policy_payload()
    registry.create_policy(PolicyCreate(**payload))
    # Меняем исходный payload после сохранения — снимок не должен измениться.
    payload["terms"][0]["payout_percent"] = 1
    conditions = registry.get_conditions("policy-001")
    fall = next(t for t in conditions.terms if t.clause_id == "COVERAGE-1")
    assert fall.payout_percent == 80


def test_duplicate_policy_rejected(registry):
    registry.create_policy(PolicyCreate(**policy_payload()))
    with pytest.raises(RegistryError) as exc:
        registry.create_policy(PolicyCreate(**policy_payload()))
    assert exc.value.code == "POLICY_ALREADY_EXISTS"


def test_unknown_policy_returns_none(registry):
    assert registry.get_policy("missing") is None
    assert registry.get_conditions("missing") is None
    assert registry.get_event_rules("missing") is None
    assert registry.get_policy_snapshot("missing") is None


def test_terms_version_mismatch_rejected(registry):
    payload = policy_payload()
    payload["terms"][0]["terms_version"] = "0.9.0"
    with pytest.raises(RegistryError) as exc:
        registry.create_policy(PolicyCreate(**payload))
    assert exc.value.code == "INVALID_TERMS"


def test_unknown_risk_code_rejected(registry):
    payload = policy_payload()
    payload["terms"][0]["risk_code"] = "ALIEN"
    with pytest.raises(RegistryError) as exc:
        registry.create_policy(PolicyCreate(**payload))
    assert exc.value.code == "INVALID_TERMS"


def test_policy_without_risk_rules_rejected(registry):
    payload = policy_payload()
    payload["terms"] = [
        t
        for t in payload["terms"]
        if t["rule_type"] in ("limit", "exclusion") and not t.get("risk_code")
    ]
    with pytest.raises(RegistryError) as exc:
        registry.create_policy(PolicyCreate(**payload))
    assert exc.value.code == "INVALID_TERMS"


def test_snapshot_and_event_rules_feed_calculator(registry):
    registry.create_policy(PolicyCreate(**policy_payload()))
    snapshot = registry.get_policy_snapshot("policy-001")
    rules = registry.get_event_rules("policy-001")
    assert snapshot is not None and rules is not None
    assert set(rules) == {"FALL", "LIQUID", "THEFT_STREET"}

    event = EventClaim(
        event_code="FALL",
        event_date=date(2026, 6, 1),
        damage_amount=Decimal("10000.00"),
    )
    result = calculate_payout(snapshot, event, rules)
    assert result.verdict == "payout"
    assert result.amount == Decimal("8000.00")
    assert result.clause_id == "COVERAGE-1"
    assert result.terms_version == "1.0.0"


def test_save_and_read_claim(registry):
    registry.create_policy(PolicyCreate(**policy_payload()))
    snapshot = registry.get_policy_snapshot("policy-001")
    rules = registry.get_event_rules("policy-001")
    event = EventClaim(
        event_code="FALL",
        event_date=OCCURRED.date(),
        damage_amount=Decimal("10000.00"),
    )
    result = calculate_payout(snapshot, event, rules)

    claim = registry.save_claim(
        "policy-001",
        event,
        result,
        occurred_at=OCCURRED,
        description="Разбит экран",
    )
    assert claim.amount == Decimal("8000.00")
    assert claim.amount_rub == 8000
    assert claim.clause_id == "COVERAGE-1"
    assert claim.verdict == "payout"
    assert claim.breakdown

    stored = registry.get_claim(claim.id)
    assert stored == claim
    assert [c.id for c in registry.list_claims("policy-001")] == [claim.id]


def test_save_uncalculated_claim_rejected(registry):
    registry.create_policy(PolicyCreate(**policy_payload()))
    snapshot = registry.get_policy_snapshot("policy-001")
    rules = registry.get_event_rules("policy-001")
    event = EventClaim(
        event_code="ALIEN",
        event_date=date(2026, 6, 1),
        damage_amount=Decimal("1.00"),
    )
    result = calculate_payout(snapshot, event, rules)
    assert result.error == "unknown_event_code"
    with pytest.raises(RegistryError) as exc:
        registry.save_claim("policy-001", event, result, occurred_at=OCCURRED)
    assert exc.value.code == "INVALID_CLAIM"
