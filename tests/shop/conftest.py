# -*- coding: utf-8 -*-
"""Фикстуры тестов магазина: приложение с заглушкой агента и временной БД."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from backend.shop.config import Settings  # noqa: E402
from backend.shop.main import create_app  # noqa: E402


def make_settings(
    tmp_path, agent_base_url: str = "asgi://stub", timeout: float = 10.0
) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path}/shop-test.db",
        claims_db_path=str(tmp_path / "claims-test.sqlite3"),
        agent_base_url=agent_base_url,
        agent_timeout_seconds=timeout,
    )


@pytest.fixture()
def client(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def client_no_agent(tmp_path):
    """Агент недоступен (порт 9, короткий таймаут) — проверка 502 и failed-полиса."""
    app = create_app(
        make_settings(tmp_path, agent_base_url="http://127.0.0.1:9", timeout=0.5)
    )
    with TestClient(app) as c:
        yield c


# --- Вспомогательные сценарии ---


def create_cart_with_items(client, product_quantities) -> tuple[str, list[dict]]:
    cart_id = client.post("/api/v1/carts").json()["cart"]["id"]
    items = []
    for product_id, quantity in product_quantities:
        response = client.post(
            f"/api/v1/carts/{cart_id}/items",
            json={"product_id": product_id, "quantity": quantity},
        )
        assert response.status_code == 201, response.text
        items = response.json()["cart"]["items"]
    return cart_id, items
