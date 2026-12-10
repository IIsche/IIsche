# -*- coding: utf-8 -*-
"""Среда (B1-08 … B1-12): каталог, корзина, оффер, checkout.

Критерии приёмки из docs/backlog.md; агент — встроенная заглушка (asgi://stub).
"""

from decimal import ROUND_HALF_UP, Decimal

from .conftest import create_cart_with_items


# ---------- B1-08/B1-09: каталог ----------


def test_health(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_catalog_has_10_products_with_realistic_data(client):
    items = client.get("/api/v1/products").json()["items"]
    assert len(items) == 10
    allowed_categories = {
        "smartphones",
        "laptops",
        "tablets",
        "audio",
        "accessories",
    }
    allowed_risks = {
        "FALL",
        "LIQUID",
        "MECHANICAL",
        "THEFT_HOME",
        "FIRE",
        "POWER_SURGE",
        "THEFT_STREET",
        "LOSS",
        "WEAR",
        "SOFTWARE",
        "NEGLIGENCE",
        "INTENT",
    }
    seen_risks = set()
    for product in items:
        assert product["price"] > 0
        assert product["currency"] == "RUB"
        assert product["category"] in allowed_categories
        assert product["description"] and product["attributes"]
        for risk in product["risk_factors"]:
            assert risk["code"] in allowed_risks
            assert risk["description"]
            seen_risks.add(risk["code"])
    # B1-08: risk_factors каталога в сумме покрывают справочник из 12 событий
    assert seen_risks == allowed_risks


def test_product_card(client):
    product = client.get("/api/v1/products/prod-001").json()
    assert product["name"] == "Смартфон Aurora X5"
    assert product["price"] == 89990


def test_product_not_found(client):
    response = client.get("/api/v1/products/prod-999")
    assert response.status_code == 404
    assert response.json()["code"] == "PRODUCT_NOT_FOUND"


def test_coverage_endpoint_shape(client):
    data = client.get("/api/v1/products/prod-001/coverage").json()
    assert data["insurance_product_id"] == "device-protection"
    assert data["premium_rule"] == "PERCENT_OF_PRODUCT_PRICE"
    assert data["premium_percent"] == 3
    assert data["terms_version"] == "1.0.0"
    assert (
        len(data["clauses"]) == 14
    )  # 6 покрытий + 6 исключений + LIMIT-1 + EXCLUSION-0
    clause_ids = {c["clause_id"] for c in data["clauses"]}
    assert "COVERAGE-1" in clause_ids and "EXCLUSION-12" in clause_ids
    assert any(
        c["type"] == "limit" and c["clause_id"] == "LIMIT-1" for c in data["clauses"]
    )


# ---------- B1-10: корзина ----------


def test_cart_lifecycle(client):
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    assert cart_id.startswith("cart-")

    response = client.post(
        f"/api/v1/carts/{cart_id}/items",
        json={"product_id": "prod-010", "quantity": 1},
    )
    assert response.status_code == 201
    cart = response.json()["cart"]
    assert cart["items"][0]["unit_price"] == 8990
    assert cart["items_total"] == 8990

    # Повторное добавление того же товара увеличивает quantity (без дублей)
    response = client.post(
        f"/api/v1/carts/{cart_id}/items",
        json={"product_id": "prod-010", "quantity": 2},
    )
    cart = response.json()["cart"]
    assert len(cart["items"]) == 1
    assert cart["items"][0]["quantity"] == 3
    assert cart["items_total"] == 8990 * 3

    item_id = cart["items"][0]["id"]
    response = client.patch(
        f"/api/v1/carts/{cart_id}/items/{item_id}", json={"quantity": 1}
    )
    assert response.json()["cart"]["items_total"] == 8990

    response = client.delete(f"/api/v1/carts/{cart_id}/items/{item_id}")
    assert response.json()["cart"]["items"] == []
    assert response.json()["cart"]["items_total"] == 0


def test_cart_item_price_is_snapshot(client):
    # ADR-5: цена фиксируется при добавлении
    cart_id, _ = create_cart_with_items(client, [("prod-001", 1)])
    cart = client.get(f"/api/v1/carts/{cart_id}").json()["cart"]
    assert cart["items"][0]["unit_price"] == 89990


def test_cart_errors(client):
    response = client.post(
        "/api/v1/carts/cart-missing/items",
        json={"product_id": "prod-001", "quantity": 1},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "CART_NOT_FOUND"

    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    response = client.post(
        f"/api/v1/carts/{cart_id}/items",
        json={"product_id": "prod-999", "quantity": 1},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "PRODUCT_NOT_FOUND"

    response = client.post(
        f"/api/v1/carts/{cart_id}/items",
        json={"product_id": "prod-001", "quantity": 0},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


# ---------- B1-11: оффер ----------


def test_offer_deterministic_premium(client):
    cart_id, _ = create_cart_with_items(client, [("prod-010", 1)])  # 8 990 ₽
    response = client.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 201
    data = response.json()

    expected = int(
        (Decimal(8990) * Decimal(3) / Decimal(100)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    assert data["offer"]["premium"] == expected == 270
    assert data["offer"]["status"] == "offered"
    assert data["offer"]["coverage_amount"] == 50000
    assert data["cart_total_with_insurance"] == 8990 + 270


def test_offer_empty_cart(client):
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    response = client.post(f"/api/v1/carts/{cart_id}/insurance-offer")
    assert response.status_code == 422
    assert response.json()["code"] == "CART_IS_EMPTY"


def test_offer_cart_not_found(client):
    response = client.post("/api/v1/carts/cart-missing/insurance-offer")
    assert response.status_code == 404
    assert response.json()["code"] == "CART_NOT_FOUND"


# ---------- B1-12: checkout ----------


def checkout_payload(cart_id, offer_id=None, decision="accepted", name="Иван Петров"):
    body = {
        "cart_id": cart_id,
        "insurance_decision": decision,
        "customer": {"name": name, "contact": "ivan@example.com"},
    }
    if offer_id:
        body["offer_id"] = offer_id
    return body


def test_checkout_without_insurance(client):
    cart_id, _ = create_cart_with_items(client, [("prod-003", 2)])  # 54 990 × 2
    response = client.post(
        "/api/v1/checkout",
        json=checkout_payload(cart_id),
        headers={"Idempotency-Key": "key-001"},
    )
    assert response.status_code == 201
    order = response.json()["order"]
    assert order["status"] == "completed"
    assert order["items_total"] == 54990 * 2
    assert order["policy_total"] == 0
    assert order["grand_total"] == 54990 * 2
    assert order["items"][0]["name"] == "Планшет Orbit Tab S"
    assert order["policy"] is None

    # Позиция заказа — снимок (свои поля, не ссылка на каталог)
    snapshot = client.get(f"/api/v1/orders/{order['id']}").json()["order"]
    assert snapshot["items"][0]["unit_price"] == 54990


def test_checkout_replay_same_idempotency_key(client):
    cart_id, _ = create_cart_with_items(client, [("prod-008", 1)])
    body = checkout_payload(cart_id)
    first = client.post(
        "/api/v1/checkout",
        json=body,
        headers={"Idempotency-Key": "key-replay"},
    )
    assert first.status_code == 201
    replay = client.post(
        "/api/v1/checkout",
        json=body,
        headers={"Idempotency-Key": "key-replay"},
    )
    assert replay.status_code == 200
    assert replay.json()["order"]["id"] == first.json()["order"]["id"]


def test_checkout_empty_cart(client):
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    response = client.post(
        "/api/v1/checkout",
        json=checkout_payload(cart_id),
        headers={"Idempotency-Key": "key-empty"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "CART_IS_EMPTY"


def test_checkout_checked_out_cart_conflict(client):
    cart_id, _ = create_cart_with_items(client, [("prod-004", 1)])
    body = checkout_payload(cart_id)
    assert (
        client.post(
            "/api/v1/checkout", json=body, headers={"Idempotency-Key": "k-1"}
        ).status_code
        == 201
    )
    response = client.post(
        "/api/v1/checkout", json=body, headers={"Idempotency-Key": "k-2"}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "CART_ALREADY_CHECKED_OUT"


def test_checkout_offer_outdated_after_cart_change(client):
    cart_id, _ = create_cart_with_items(client, [("prod-005", 1)])
    offer_id = client.post(f"/api/v1/carts/{cart_id}/insurance-offer").json()["offer"][
        "id"
    ]
    # Изменение корзины делает оффер устаревшим
    client.post(
        f"/api/v1/carts/{cart_id}/items",
        json={"product_id": "prod-006", "quantity": 1},
    )
    response = client.post(
        "/api/v1/checkout",
        json=checkout_payload(cart_id, offer_id),
        headers={"Idempotency-Key": "k-outdated"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "OFFER_OUTDATED"


def test_checkout_missing_idempotency_key(client):
    cart_id, _ = create_cart_with_items(client, [("prod-004", 1)])
    response = client.post("/api/v1/checkout", json=checkout_payload(cart_id))
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_checkout_offer_from_another_cart(client):
    cart_id, _ = create_cart_with_items(client, [("prod-005", 1)])
    other_id, _ = create_cart_with_items(client, [("prod-006", 1)])
    offer_id = client.post(f"/api/v1/carts/{other_id}/insurance-offer").json()["offer"][
        "id"
    ]
    response = client.post(
        "/api/v1/checkout",
        json=checkout_payload(cart_id, offer_id),
        headers={"Idempotency-Key": "k-alien-offer"},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "OFFER_NOT_FOUND"
