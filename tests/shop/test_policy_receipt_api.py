"""API-тесты Policy Receipt магазина: agent, 404, 422, fallback, OrderItem."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.shop.agent_client import AgentClient
from backend.shop.main import create_app

from .conftest import create_cart_with_items, make_settings


def _purchase(client: TestClient, key: str = "receipt-key") -> tuple[str, str]:
    """Оформляет заказ с полисом (агент-заглушка выпускает issued-полис)."""
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    offer = client.post(f"/api/v1/carts/{cart_id}/insurance-offer").json()["offer"]
    body = {
        "cart_id": cart_id,
        "offer_id": offer["id"],
        "insurance_decision": "accepted",
        "customer": {"name": "Иван Петров", "contact": "ivan@example.com"},
    }
    response = client.post(
        "/api/v1/checkout", json=body, headers={"Idempotency-Key": key}
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["order"]["id"], data["policy"]["id"]


def test_receipt_issued_policy(monkeypatch, tmp_path):
    canned = {
        "headline": "Полис активен",
        "thanks_line": "Спасибо за покупку",
        "covered_now": [{"text": "Падение", "clause_id": "COVERAGE-1"}],
        "how_to_claim": ["Опишите случай"],
        "important_deadline": "Полис действует до 2027-01-01",
        "clause_ids": ["COVERAGE-1"],
    }
    monkeypatch.setattr(AgentClient, "policy_receipt", lambda self, payload: canned)
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        _, policy_id = _purchase(client)
        response = client.get(f"/api/v1/policies/{policy_id}/receipt")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "agent"
    assert body["fallback"] is False
    assert body["receipt"]["headline"] == "Полис активен"


def test_receipt_policy_not_found(client):
    response = client.get("/api/v1/policies/policy-missing/receipt")
    assert response.status_code == 404
    assert response.json()["code"] == "POLICY_NOT_FOUND"


def test_receipt_issuing_policy(monkeypatch, client):
    import backend.shop.services.orders as orders_module

    monkeypatch.setattr(
        orders_module,
        "get_policy",
        lambda session, policy_id: SimpleNamespace(status="issuing"),
    )
    response = client.get("/api/v1/policies/any/receipt")
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_receipt_agent_unavailable_fallback(client):
    _, policy_id = _purchase(client, key="fallback-key")
    response = client.get(f"/api/v1/policies/{policy_id}/receipt")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "fallback"
    assert body["fallback"] is True
    assert body["receipt"]["how_to_claim"]


def test_receipt_order_items_adapter(client):
    # Реальные OrderItem (не cart_item) должны корректно пройти build_value_facts.
    _, policy_id = _purchase(client, key="items-key")
    response = client.get(f"/api/v1/policies/{policy_id}/receipt")
    assert response.status_code == 200, response.text
    receipt = response.json()["receipt"]
    assert receipt["covered_now"]
    assert all(point["clause_id"] for point in receipt["covered_now"])
