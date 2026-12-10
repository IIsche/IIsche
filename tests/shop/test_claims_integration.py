# -*- coding: utf-8 -*-
"""Интеграция магазина и claims: purchase → policy → claim → verdict."""

from datetime import datetime, timedelta

from insurance_core.policy_registry import PolicyRegistry, RegistryError

from .conftest import create_cart_with_items


def purchase_with_policy(client, *, key="integration-key", name="Иван Петров"):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    response = client.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 201, response.text
    offer = response.json()["offer"]
    body = {
        "cart_id": cart_id,
        "offer_id": offer["id"],
        "insurance_decision": "accepted",
        "customer": {"name": name, "contact": "ivan@example.com"},
    }
    response = client.post(
        "/api/v1/checkout", json=body, headers={"Idempotency-Key": key}
    )
    return response, body


def claim_payload(policy, risk_code="FALL"):
    occurred_at = (
        datetime.fromisoformat(policy["starts_at"]) + timedelta(days=1)
    ).isoformat()
    return {
        "policy_id": policy["id"],
        "risk_code": risk_code,
        "occurred_at": occurred_at,
        "damage_amount": "10000.00",
        "description": "Интеграционный тест",
    }


def test_purchase_policy_claim_verdict_full_cycle(client):
    checkout, _ = purchase_with_policy(client, key="full-cycle")
    assert checkout.status_code == 201, checkout.text
    purchased = checkout.json()
    order_id = purchased["order"]["id"]
    policy = purchased["policy"]
    assert policy["status"] == "issued"

    # Claims-реестр содержит тот же policy_id, order_id и снимок условий.
    registered = client.app.state.registry.get_policy(policy["id"])
    assert registered is not None
    assert registered.order_id == order_id
    assert registered.insured_item_price == 89990
    assert registered.terms_count == 14

    conditions = client.get(f"/api/v1/policies/{policy['id']}/conditions")
    assert conditions.status_code == 200, conditions.text
    assert conditions.json()["terms_version"] == policy["terms_version"]
    assert len(conditions.json()["terms"]) == 14

    response = client.post("/api/v1/claims", json=claim_payload(policy))
    assert response.status_code == 201, response.text
    claim = response.json()
    assert claim["policy_id"] == policy["id"]
    assert claim["verdict"] == "payout"
    # 80% от 10 000 минус действующая фиксированная франшиза 500 ₽.
    assert claim["amount_rub"] == 7500
    assert claim["clause_id"] == "COVERAGE-1"
    assert claim["citation"] == "П. 2.1"
    assert claim["breakdown"]

    stored = client.get(f"/api/v1/claims/{claim['id']}")
    assert stored.status_code == 200
    assert stored.json()["id"] == claim["id"]

    listed = client.get(f"/api/v1/policies/{policy['id']}/claims")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == claim["id"]

    # Старый контракт магазина не подменён PolicyOut из standalone claims.
    shop_policy = client.get(f"/api/v1/policies/{policy['id']}")
    assert shop_policy.status_code == 200
    assert shop_policy.json()["policy"]["id"] == policy["id"]
    assert set(shop_policy.json()) == {"policy"}


def test_demo_claim_supports_payout_and_denial(client):
    checkout, _ = purchase_with_policy(client, key="demo-cycle")
    order_id = checkout.json()["order"]["id"]
    policy_id = checkout.json()["policy"]["id"]

    payout = client.post(
        "/api/v1/demo/claim",
        json={
            "order_id": order_id,
            "risk_code": "FALL",
            "damage_amount": "10000",
        },
    )
    assert payout.status_code == 201, payout.text
    assert payout.json()["order_id"] == order_id
    assert payout.json()["policy_id"] == policy_id
    assert payout.json()["verdict"] == "payout"
    assert payout.json()["claim"]["id"] == payout.json()["claim_id"]

    denial = client.post(
        "/api/v1/demo/claim",
        json={
            "order_id": order_id,
            "risk_code": "THEFT_STREET",
            "damage_amount": "10000",
            "description": "Кража на улице",
        },
    )
    assert denial.status_code == 201, denial.text
    assert denial.json()["verdict"] == "denial"
    assert denial.json()["amount_rub"] == 0
    assert denial.json()["clause_id"] == "EXCLUSION-7"
    assert denial.json()["citation"] == "П. 3.4"

    listed = client.get(f"/api/v1/policies/{policy_id}/claims")
    assert listed.json()["total"] == 2


def test_checkout_replay_does_not_duplicate_claims_policy(client):
    first, body = purchase_with_policy(client, key="replay-sync")
    assert first.status_code == 201, first.text
    policy_id = first.json()["policy"]["id"]
    order_id = first.json()["order"]["id"]

    replay = client.post(
        "/api/v1/checkout",
        json=body,
        headers={"Idempotency-Key": "replay-sync"},
    )
    assert replay.status_code == 200, replay.text
    registered = client.app.state.registry.get_policy(policy_id)
    assert registered.order_id == order_id
    assert registered.terms_count == 14


def test_checkout_replay_recovers_claims_sync(client, monkeypatch):
    def fail_create(self, payload):
        raise RegistryError("INVALID_TERMS", "Временный сбой теста")

    monkeypatch.setattr(PolicyRegistry, "create_policy", fail_create)
    checkout, body = purchase_with_policy(client, key="recover-sync")
    assert checkout.status_code == 500, checkout.text
    error = checkout.json()
    assert error["code"] == "CLAIMS_SYNC_FAILED"
    assert set(error) == {"code", "message", "details"}
    policy_id = error["details"]["policy_id"]
    order_id = error["details"]["order_id"]
    assert client.app.state.registry.get_policy(policy_id) is None

    # Заказ и выпущенный полис сохранены; повтор с тем же ключом чинит связь.
    monkeypatch.undo()
    replay = client.post(
        "/api/v1/checkout",
        json=body,
        headers={"Idempotency-Key": "recover-sync"},
    )
    assert replay.status_code == 200, replay.text
    assert client.app.state.registry.get_policy(policy_id).order_id == order_id


def test_demo_claim_rejects_failed_policy(client):
    checkout, _ = purchase_with_policy(
        client, key="failed-policy", name="FAIL Проверка"
    )
    assert checkout.status_code == 502
    order_id = checkout.json()["details"]["order_id"]
    policy_id = checkout.json()["details"]["policy_id"]

    demo = client.post(
        "/api/v1/demo/claim",
        json={
            "order_id": order_id,
            "risk_code": "FALL",
            "damage_amount": "1000",
        },
    )
    assert demo.status_code == 409
    assert demo.json()["code"] == "POLICY_NOT_ACTIVE"
    assert demo.json()["details"]["policy_id"] == policy_id

    direct = client.post(
        "/api/v1/claims",
        json=claim_payload({"id": policy_id, "starts_at": "2026-01-01T00:00:00+05:00"}),
    )
    assert direct.status_code == 404
    assert direct.json()["code"] == "POLICY_NOT_FOUND"


def test_shop_and_claims_errors_have_same_shape(client):
    claims_validation = client.post(
        "/api/v1/claims", json={"risk_code": "FALL", "damage_amount": "1000"}
    )
    assert claims_validation.status_code == 422
    claims_error = claims_validation.json()
    assert set(claims_error) == {"code", "message", "details"}
    assert claims_error["code"] == "VALIDATION_ERROR"
    assert "policy_id" in claims_error["details"]

    shop_validation = client.post(
        "/api/v1/carts/cart-1/items",
        json={"product_id": "prod-001", "quantity": 0},
    )
    assert shop_validation.status_code == 422
    shop_error = shop_validation.json()
    assert set(shop_error) == {"code", "message", "details"}
    assert shop_error["code"] == "VALIDATION_ERROR"
    assert "quantity" in shop_error["details"]

    missing_claim = client.get("/api/v1/claims/missing")
    assert missing_claim.status_code == 404
    assert set(missing_claim.json()) == {"code", "message", "details"}
    assert missing_claim.json()["code"] == "CLAIM_NOT_FOUND"

    missing_order = client.post(
        "/api/v1/demo/claim",
        json={
            "order_id": "missing",
            "risk_code": "FALL",
            "damage_amount": "1000",
        },
    )
    assert missing_order.status_code == 404
    assert missing_order.json()["code"] == "ORDER_NOT_FOUND"


def test_openapi_contains_integrated_endpoints(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "post" in paths["/api/v1/claims"]
    assert "post" in paths["/api/v1/demo/claim"]
    assert "get" in paths["/api/v1/policies/{policy_id}"]
    assert "get" in paths["/api/v1/policies/{policy_id}/conditions"]
