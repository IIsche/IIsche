"""API-тесты Claim Coaching: assist, explain-denial, appeal."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.shop.agent_client import AgentClient
from backend.shop.main import create_app

from .conftest import create_cart_with_items, make_settings


def _purchase(client: TestClient, key: str = "cc-key") -> tuple[str, str]:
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


def _claim(client: TestClient, order_id: str, risk_code: str) -> dict:
    response = client.post(
        "/api/v1/demo/claim",
        json={"order_id": order_id, "risk_code": risk_code, "damage_amount": "10000"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_claim_assist_proxied(monkeypatch, tmp_path):
    canned = {
        "risk_code": "FALL",
        "risk_name": "Падение устройства",
        "verdict": "payout",
        "amount_rub": 7500,
        "message": "Случай покрыт",
    }
    monkeypatch.setattr(AgentClient, "claim_assist", lambda self, payload: canned)
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        _, policy_id = _purchase(client)
        response = client.post(
            "/api/v1/claim-assist",
            json={"policy_id": policy_id, "user_description": "уронил телефон"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["assist"]["verdict"] == "payout"


def test_claim_assist_policy_not_found(client):
    response = client.post(
        "/api/v1/claim-assist",
        json={"policy_id": "policy-missing", "user_description": "уронил"},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "POLICY_NOT_FOUND"


def test_claim_assist_policy_not_active(monkeypatch, client):
    import backend.shop.services.orders as orders_module

    monkeypatch.setattr(
        orders_module,
        "get_policy",
        lambda session, policy_id: SimpleNamespace(status="issuing"),
    )
    response = client.post(
        "/api/v1/claim-assist",
        json={"policy_id": "any", "user_description": "уронил"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_claim_assist_agent_unavailable(client):
    _, policy_id = _purchase(client, key="cc-unavail")
    response = client.post(
        "/api/v1/claim-assist",
        json={"policy_id": policy_id, "user_description": "уронил телефон"},
    )
    assert response.status_code == 502
    assert response.json()["code"] == "AGENT_UNAVAILABLE"


def test_explain_denial_for_denial_claim(client):
    order_id, _ = _purchase(client, key="cc-denial")
    claim = _claim(client, order_id, "THEFT_STREET")
    assert claim["verdict"] == "denial"
    response = client.post(f"/api/v1/claims/{claim['claim_id']}/explain")
    assert response.status_code == 200, response.text
    explanation = response.json()["explanation"]
    assert "EXCLUSION-7" in explanation["clause_ids"]


def test_explain_denial_for_payout_claim(client):
    order_id, _ = _purchase(client, key="cc-payout")
    claim = _claim(client, order_id, "FALL")
    assert claim["verdict"] == "payout"
    response = client.post(f"/api/v1/claims/{claim['claim_id']}/explain")
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_explain_denial_claim_not_found(client):
    response = client.post("/api/v1/claims/claim-missing/explain")
    assert response.status_code == 404
    assert response.json()["code"] == "CLAIM_NOT_FOUND"


def test_appeal_theft_street_to_home(client):
    order_id, _ = _purchase(client, key="cc-appeal")
    claim = _claim(client, order_id, "THEFT_STREET")
    assert claim["verdict"] == "denial"
    assert claim["amount_rub"] == 0

    response = client.post(
        f"/api/v1/claims/{claim['claim_id']}/appeal",
        json={
            "risk_code": "THEFT_HOME",
            "damage_amount": "10000",
            "description": "На самом деле украли дома",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["claim_id"] == claim["claim_id"]
    assert body["old_verdict"] == "denial"
    assert body["new_verdict"] == "payout"
    assert body["new_amount_rub"] > 0

    # Пересчёт сохранён в реестре.
    stored = client.get(f"/api/v1/claims/{claim['claim_id']}")
    assert stored.status_code == 200
    assert stored.json()["verdict"] == "payout"
    assert stored.json()["amount_rub"] == body["new_amount_rub"]
