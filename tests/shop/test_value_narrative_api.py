"""API-тесты Value Narrative магазина: happy path, 404, 422, 502."""
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from backend.shop.main import create_app
from insurance_core.coverage_rules import (
    CoverageRule as ClaimsCoverageRule,
)
from insurance_core.coverage_rules import event_rules_from_coverage_rules
from insurance_core.models import (
    EventClaim,
    FranchiseSpec,
    PolicySnapshot,
    WearSpec,
)
from insurance_core.payout_calculator import amount_to_rub, calculate_payout

from .conftest import create_cart_with_items, make_settings


class _FakeAgent:
    """Заглушка AgentClient: возвращает готовое narrative, без сети."""

    def __init__(self, narrative: dict):
        self._narrative = narrative
        self.closed = False

    def value_narrative(self, payload: dict) -> dict:
        self._captured = payload
        return self._narrative

    def close(self) -> None:
        self.closed = True


def _expected_fall_payout(item_price: int, coverage_amount: int) -> int:
    """Эталон выплаты по FALL — тот же калькулятор, что и в сервисе."""
    rule = ClaimsCoverageRule(
        clause_id="COVERAGE-1",
        clause_text="Падение",
        rule_type="coverage",
        risk_code="FALL",
        payout_percent=80,
        max_payout=50000,
        citation="П. 2.1",
        terms_version="1.0.0",
    )
    event_rules = event_rules_from_coverage_rules([rule])
    today = date.today()
    snapshot = PolicySnapshot(
        policy_id="vn",
        item_price=Decimal(item_price),
        sum_insured=Decimal(coverage_amount),
        purchase_date=today,
        coverage_start=today,
        coverage_end=today + timedelta(days=365),
        terms_version="1.0.0",
        franchise=FranchiseSpec(type="fixed", value=Decimal("500.00")),
        wear=WearSpec(rate_per_month=Decimal("0.015"), min_residual=Decimal("0.20")),
    )
    event = EventClaim(
        event_code="FALL", event_date=today, damage_amount=Decimal(item_price)
    )
    return amount_to_rub(calculate_payout(snapshot, event, event_rules).amount)


def test_value_narrative_happy_path(tmp_path):
    narrative = {
        "headline": "Смартфон Aurora X5 под защитой",
        "why_it_matters": [],
        "scenarios": [],
        "honest_exclusions": [],
        "premium_rub": 2700,
        "coverage_amount_rub": 50000,
        "clause_ids": [],
    }
    agent = _FakeAgent(narrative)
    app = create_app(make_settings(tmp_path), agent_client=agent)
    with TestClient(app) as client:
        cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
        response = client.post(f"/api/v1/carts/{cart_id}/value-narrative")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["narrative"]["headline"] == "Смартфон Aurora X5 под защитой"
    scenarios = body["value_facts"]["scenarios"]
    assert scenarios
    fall = next(s for s in scenarios if s["risk_code"] == "FALL")
    assert fall["max_payout_rub"] == _expected_fall_payout(89990, 50000)
    assert body["value_facts"]["premium_rub"] == 2700


def test_value_narrative_cart_not_found(client):
    response = client.post("/api/v1/carts/cart-missing/value-narrative")
    assert response.status_code == 404
    assert response.json()["code"] == "CART_NOT_FOUND"


def test_value_narrative_empty_cart(client):
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    response = client.post(f"/api/v1/carts/{cart_id}/value-narrative")
    assert response.status_code == 422
    assert response.json()["code"] == "CART_IS_EMPTY"


def test_value_narrative_agent_unavailable(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    response = client.post(f"/api/v1/carts/{cart_id}/value-narrative")
    assert response.status_code == 502
    assert response.json()["code"] == "AGENT_UNAVAILABLE"
