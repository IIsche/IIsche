# -*- coding: utf-8 -*-
"""Четверг (B1-13, B1-14): интеграция с ИИ-агентом.

- объяснение покрытия в карточке товара (explain-coverage + валидация clause_ids);
- оффер в корзине через recommend-policy с проверкой выбора backend;
- выпуск полиса (issue-policy): issued / failed / недоступность агента;
- идемпотентность: повторный checkout не вызывает агент второй раз.
"""

from datetime import datetime

from backend.shop.agent_client import AgentClient

from .conftest import create_cart_with_items


def make_offer(client, product="prod-001", quantity=1):
    cart_id, _ = create_cart_with_items(client, [(product, quantity)])
    response = client.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 201, response.text
    return cart_id, response.json()["offer"]


def accept_checkout(client, cart_id, offer_id, key, name="Иван Петров"):
    return client.post(
        "/api/v1/checkout",
        json={
            "cart_id": cart_id,
            "offer_id": offer_id,
            "insurance_decision": "accepted",
            "customer": {"name": name, "contact": "ivan@example.com"},
        },
        headers={"Idempotency-Key": key},
    )


# ---------- explain-coverage: объяснение в карточке ----------


def test_coverage_explanation_uses_only_known_clauses(client):
    data = client.get("/api/v1/products/prod-002/coverage").json()
    known = {c["clause_id"] for c in data["clauses"]}
    assert data["agent_summary"], "агент должен вернуть непустое объяснение"
    assert set(data["agent_clause_ids"]).issubset(known)
    # Отказные пункты 3.4–3.9 всегда присутствуют в условиях (требование контракта)
    for cid in ("EXCLUSION-7", "EXCLUSION-8", "EXCLUSION-12"):
        assert cid in known


def test_coverage_rejects_unknown_clause_ids(client, monkeypatch):
    def bad_explain(self, payload):
        return {
            "summary": ["Выдуманное покрытие утери."],
            "clause_ids": ["EXCLUSION-999"],
        }

    monkeypatch.setattr(AgentClient, "explain_coverage", bad_explain)
    response = client.get("/api/v1/products/prod-001/coverage")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["agent_error"] == "INVALID_RESPONSE_SCHEMA"


def test_coverage_rejects_empty_explanation(client, monkeypatch):
    monkeypatch.setattr(
        AgentClient,
        "explain_coverage",
        lambda self, payload: {"summary": ["  "], "clause_ids": []},
    )
    response = client.get("/api/v1/products/prod-001/coverage")
    assert response.status_code == 422
    assert response.json()["details"]["agent_error"] == "INVALID_RESPONSE_SCHEMA"


# ---------- recommend-policy: оффер в корзине ----------


def test_offer_uses_agent_recommendation(client):
    cart_id, offer = make_offer(client, product="prod-002")
    assert offer["insurance_product_id"] == "device-protection"
    assert offer["status"] == "offered"


def test_offer_agent_unavailable(client_no_agent):
    cart_id, _ = create_cart_with_items(client_no_agent, [("prod-001", 1)])
    response = client_no_agent.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 502
    assert response.json()["code"] == "AGENT_UNAVAILABLE"


# ---------- issue-policy: выпуск полиса ----------


def test_checkout_with_policy_issued(client):
    cart_id, offer = make_offer(client, product="prod-001")  # 89 990 ₽ -> премия 2 700
    response = accept_checkout(client, cart_id, offer["id"], "key-issued")
    assert response.status_code == 201
    data = response.json()
    assert data["order"]["policy_total"] == 2700
    assert data["order"]["grand_total"] == 89990 + 2700

    policy = data["policy"]
    assert policy["status"] == "issued"
    assert policy["policy_number"].startswith("POL-2026-")
    assert policy["terms_version"] == "1.0.0"

    starts = datetime.fromisoformat(policy["starts_at"])
    ends = datetime.fromisoformat(policy["ends_at"])
    assert (ends - starts).days == 365

    stored = client.get(f"/api/v1/policies/{policy['id']}").json()["policy"]
    assert stored["policy_number"] == policy["policy_number"]
    assert stored["status"] == "issued"


def test_checkout_declined_insurance_creates_no_policy(client):
    cart_id, offer = make_offer(client, product="prod-004")
    response = client.post(
        "/api/v1/checkout",
        json={
            "cart_id": cart_id,
            "offer_id": offer["id"],
            "insurance_decision": "declined",
            "customer": {"name": "Мария Сидорова", "contact": "m@example.com"},
        },
        headers={"Idempotency-Key": "key-declined"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["order"]["policy_total"] == 0
    assert data["order"]["grand_total"] == data["order"]["items_total"]
    assert data["order"]["policy"] is None


def test_agent_explicit_failure_keeps_order(client):
    cart_id, offer = make_offer(client, product="prod-005")
    response = accept_checkout(
        client, cart_id, offer["id"], "key-fail", name="FAIL Проверка"
    )
    assert response.status_code == 502
    body = response.json()
    assert body["code"] == "POLICY_ISSUANCE_FAILED"

    # Заказ не потерян; полис зафиксирован как failed с кодом ошибки агента
    order = client.get(f"/api/v1/orders/{body['details']['order_id']}").json()["order"]
    assert order["status"] == "completed"
    assert order["policy"]["status"] == "failed"
    assert order["policy"]["error_code"] == "POLICY_TERMS_UNAVAILABLE"


def test_agent_unavailable_blocks_offer_creation(client_no_agent):
    # Агент недоступен ещё на этапе recommend-policy: оффер не создаётся, 502
    cart_id, _ = create_cart_with_items(client_no_agent, [("prod-001", 1)])
    response = client_no_agent.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 502
    assert response.json()["code"] == "AGENT_UNAVAILABLE"


def test_policy_not_found(client):
    response = client.get("/api/v1/policies/policy-missing")
    assert response.status_code == 404
    assert response.json()["code"] == "POLICY_NOT_FOUND"


def test_checkout_replay_does_not_call_agent_twice(client, monkeypatch):
    calls = {"count": 0}
    original = AgentClient.issue_policy

    def counting_issue(self, payload):
        calls["count"] += 1
        return original(self, payload)

    monkeypatch.setattr(AgentClient, "issue_policy", counting_issue)

    cart_id, offer = make_offer(client, product="prod-003")
    body = {
        "cart_id": cart_id,
        "offer_id": offer["id"],
        "insurance_decision": "accepted",
        "customer": {"name": "Иван Петров", "contact": "ivan@example.com"},
    }
    first = client.post(
        "/api/v1/checkout", json=body, headers={"Idempotency-Key": "key-idem"}
    )
    assert first.status_code == 201
    replay = client.post(
        "/api/v1/checkout", json=body, headers={"Idempotency-Key": "key-idem"}
    )
    assert replay.status_code == 200
    assert calls["count"] == 1, "повторный checkout не должен вызывать агента повторно"


def test_offer_already_processed_conflict(client):
    cart_id, offer = make_offer(client, product="prod-006")
    assert (
        accept_checkout(client, cart_id, offer["id"], "key-proc-1").status_code == 201
    )
    # Тот же оффер со вторым ключом -> OFFER_ALREADY_PROCESSED (а не конфликт корзины)
    response = accept_checkout(client, cart_id, offer["id"], "key-proc-2")
    assert response.status_code == 409
    assert response.json()["code"] == "OFFER_ALREADY_PROCESSED"
