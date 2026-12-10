# -*- coding: utf-8 -*-
"""«Что если?» и предупреждения о дублях/лимитах.

Главная проверка симулятора: его вердикт и сумма совпадают с тем, что человек
получит по реальному заявлению на этом же полисе (единое ядро расчёта).
"""

from decimal import Decimal

from .conftest import create_cart_with_items


def _checkout(client, cart_id: str, offer_id: str, contact: str):
    response = client.post(
        "/api/v1/checkout",
        json={
            "cart_id": cart_id,
            "offer_id": offer_id,
            "insurance_decision": "accepted",
            "customer": {"name": "Тест Тестов", "contact": contact},
        },
        headers={"Idempotency-Key": f"key-{cart_id}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---------- «Что если?» ----------


def test_what_if_payout_uses_full_calculator(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    body = client.post(
        f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "FALL"}
    ).json()

    assert body["verdict"] == "payout"
    assert body["clause_id"] == "COVERAGE-1"
    assert body["citation"] == "П. 2.1"
    # 89 990 ущерба -> лимит 50 000 -> 80% = 40 000 -> франшиза 500 = 39 500
    assert body["amount"] == "39500.00"
    assert body["amount_rub"] == 39500
    steps = {step["step"] for step in body["breakdown"]}
    assert {"wear", "loss_base", "proportional", "franchise", "limit"} <= steps


def test_what_if_exclusion_returns_rule_and_citation(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    body = client.post(
        f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "THEFT_STREET"}
    ).json()

    assert body["verdict"] == "denial"
    assert body["amount"] == "0.00"
    assert body["clause_id"] == "EXCLUSION-7"
    assert body["citation"] == "П. 3.4"
    assert "кража вне места хранения" in body["clause_text"].lower()
    assert body["message"].strip()


def test_what_if_below_franchise_is_explained(client):
    cart_id, _ = create_cart_with_items(client, [("prod-010", 1)])
    body = client.post(
        f"/api/v1/carts/{cart_id}/what-if",
        json={"risk_code": "LIQUID", "damage_amount": 100},
    ).json()

    assert body["verdict"] == "denial"
    assert body["reason_code"] == "below_franchise"
    assert body["clause_id"] == "FRANCHISE-1"
    assert "франшиз" in body["message"].lower()


def test_what_if_accepts_alias_and_rejects_unknown_risk(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])

    alias = client.post(
        f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "Падение"}
    )
    assert alias.status_code == 200
    assert alias.json()["risk_code"] == "FALL"

    unknown = client.post(
        f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "ZOMBIE"}
    )
    assert unknown.status_code == 422
    assert unknown.json()["code"] == "UNKNOWN_RISK_CODE"
    assert "clause_id" not in unknown.json()  # никаких выдуманных пунктов


def test_what_if_event_before_policy_start_is_denied(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    body = client.post(
        f"/api/v1/carts/{cart_id}/what-if",
        json={"risk_code": "FALL", "occurred_at": "2026-01-01T10:00:00+05:00"},
    ).json()

    assert body["verdict"] == "denial"
    assert body["clause_id"] == "EXCLUSION-0"


def test_what_if_empty_cart_and_missing_cart(client):
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    empty = client.post(f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "FALL"})
    assert empty.status_code == 422
    assert empty.json()["code"] == "CART_IS_EMPTY"

    missing = client.post("/api/v1/carts/cart-404/what-if", json={"risk_code": "FALL"})
    assert missing.status_code == 404


def test_what_if_matches_real_claim_after_purchase(client):
    """Симулятор и реальное заявление считают одно и то же одинаково."""
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    predicted = client.post(
        f"/api/v1/carts/{cart_id}/what-if", json={"risk_code": "LIQUID"}
    ).json()
    offer = client.post(f"/api/v1/carts/{cart_id}/insurance-offer", json={}).json()
    order = _checkout(client, cart_id, offer["offer"]["id"], "+79000000000")

    claim = client.post(
        "/api/v1/demo/claim",
        json={
            "order_id": order["order"]["id"],
            "risk_code": "LIQUID",
            "damage_amount": 89990,
        },
    ).json()

    assert claim["verdict"] == predicted["verdict"]
    assert Decimal(claim["amount"]) == Decimal(predicted["amount"])
    assert claim["clause_id"] == predicted["clause_id"]
    assert claim["citation"] == predicted["citation"]
    # расшифровка шагов совпадает по шагам и суммам (формат чисел может отличаться)
    real_steps = [(s["step"], Decimal(s["value"])) for s in claim["claim"]["breakdown"]]
    predicted_steps = [(s["step"], Decimal(s["value"])) for s in predicted["breakdown"]]
    assert real_steps == predicted_steps


# ---------- Предупреждения о дублях и лимитах ----------


def test_offer_warns_about_warranty_and_coverage_limit(client):
    cart_id, _ = create_cart_with_items(client, [("prod-002", 1)])
    warnings = client.post(f"/api/v1/carts/{cart_id}/insurance-offer", json={}).json()[
        "warnings"
    ]
    by_code = {w["code"]: w for w in warnings}

    assert by_code["MANUFACTURER_WARRANTY"]["warranty_months"] == 24
    # 129 990 > 50 000 — предупреждаем, что полная гибель покроется не полностью
    assert by_code["COVERAGE_BELOW_PRICE"]["coverage_amount"] == 50000
    assert "LIMIT-1" in by_code["COVERAGE_BELOW_PRICE"]["message"]


def test_no_policy_warning_without_contact_or_foreign_contact(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    body = client.post(f"/api/v1/carts/{cart_id}/insurance-offer", json={}).json()
    assert all(w["code"] != "ALREADY_INSURED" for w in body["warnings"])

    # чужой полис не должен всплывать у другого покупателя
    cart2, _ = create_cart_with_items(client, [("prod-001", 1)])
    offer = client.post(f"/api/v1/carts/{cart2}/insurance-offer", json={}).json()
    _checkout(client, cart2, offer["offer"]["id"], "+79111111111")

    cart3, _ = create_cart_with_items(client, [("prod-001", 1)])
    other = client.post(
        f"/api/v1/carts/{cart3}/insurance-offer",
        json={"customer_contact": "+79222222222"},
    ).json()
    assert all(w["code"] != "ALREADY_INSURED" for w in other["warnings"])


def test_offer_warns_when_same_customer_already_insured(client):
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    offer = client.post(f"/api/v1/carts/{cart_id}/insurance-offer", json={}).json()
    order = _checkout(client, cart_id, offer["offer"]["id"], "+79000000001")

    cart2, _ = create_cart_with_items(client, [("prod-001", 1)])
    body = client.post(
        f"/api/v1/carts/{cart2}/insurance-offer",
        json={"customer_contact": "+79000000001"},
    ).json()
    dupe = [w for w in body["warnings"] if w["code"] == "ALREADY_INSURED"]
    assert len(dupe) == 1
    assert dupe[0]["product_ids"] == ["prod-001"]
    assert dupe[0]["policy_id"] == order["policy"]["id"]
    assert dupe[0]["valid_until"]
