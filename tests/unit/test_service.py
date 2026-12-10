"""Интеграционные тесты сервиса + unit-проверка «герметичности» узлов.

Покрывает:
  - happy path через FastAPI TestClient для всех трёх операций;
  - контрактную ошибку (200 + error) на битый/невалидный payload
    вместо 422/500 от FastAPI;
  - «герметичность» узлов: битый state -> INTERNAL_ERROR, а не исключение.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.agent.nodes.handlers import (
    explain_coverage,
    issue_policy,
    recommend_policy,
)
from backend.agent.service import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    """TestClient с изолированной БД (env-переменная читается в _db())."""
    monkeypatch.setenv("AGENT_DB_PATH", str(tmp_path / "test_agent.sqlite"))
    return TestClient(app)


# ---------------------------------------------------------------------------
# Happy path через HTTP
# ---------------------------------------------------------------------------


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_recommend_policy_happy_path(client):
    payload = {
        "request_id": "req-001",
        "cart_id": "cart-001",
        "items": [
            {
                "product_id": "prod-001",
                "name": "Смартфон Aurora X5",
                "category": "smartphones",
                "price": 8999,
                "risk_factors": ["FALL", "LIQUID"],
            }
        ],
        "available_insurance_products": [
            {
                "id": "device-protection",
                "name": "Защита техники",
                "applicable_categories": ["smartphones", "laptops"],
            }
        ],
    }
    r = client.post("/v1/recommend-policy", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["request_id"] == "req-001"
    assert body["recommendation"]["applicable"] is True
    assert body["recommendation"]["insurance_product_id"] == "device-protection"


def test_explain_coverage_happy_path(client):
    payload = {
        "request_id": "req-002",
        "product": {
            "id": "prod-001",
            "name": "Смартфон",
            "category": "smartphones",
            "price": 8999,
        },
        "insurance_product": {
            "id": "device-protection",
            "name": "Защита",
            "terms_version": "1.0.0",
        },
        "coverage_rules": [
            {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
            {
                "clause_id": "EXCLUSION-7",
                "type": "exclusion",
                "text": "Кража на улице",
            },
        ],
    }
    r = client.post("/v1/explain-coverage", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["request_id"] == "req-002"
    assert len(body["explanation"]["summary"]) == 2
    assert set(body["explanation"]["clause_ids"]) == {
        "COVERAGE-1",
        "EXCLUSION-7",
    }


def test_issue_policy_happy_path_and_idempotency(client):
    payload = {
        "request_id": "req-003",
        "operation_id": "issue-order-001-policy-001",
        "offer": {
            "id": "offer-001",
            "insurance_product_id": "device-protection",
            "premium": 270,
            "coverage_amount": 50000,
            "coverage_period_days": 365,
            "terms_version": "1.0.0",
        },
        "insured_item": {
            "product_id": "prod-001",
            "name": "Смартфон",
            "price": 8999,
        },
        "customer": {"name": "Иван", "contact": "ivan@example.com"},
    }
    r1 = client.post("/v1/issue-policy", json=payload).json()
    r2 = client.post("/v1/issue-policy", json=payload).json()

    assert r1["result"]["status"] == "issued"
    assert r1["result"]["policy_number"].startswith("POL-")
    assert r1 == r2  # идемпотентность: тот же ответ, второй полис не создан


# ---------------------------------------------------------------------------
# Контрактные ошибки через HTTP (200 + error, а не 422/500)
# ---------------------------------------------------------------------------


def test_recommend_policy_invalid_payload_returns_contract_error(client):
    """Пустой items -> router отклонит схему -> контрактная ошибка."""
    r = client.post("/v1/recommend-policy", json={"request_id": "req-bad", "items": []})
    assert r.status_code == 200
    body = r.json()
    assert body["request_id"] == "req-bad"
    assert body["error"]["code"] == "INVALID_RESPONSE_SCHEMA"


def test_non_json_body_returns_contract_error(client):
    """Не-JSON тело -> 200 + INTERNAL_ERROR, а не 422 от FastAPI."""
    r = client.post(
        "/v1/explain-coverage",
        content=b"not a json",
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"


def test_json_array_instead_of_object_returns_contract_error(client):
    r = client.post("/v1/issue-policy", json=["not", "an", "object"])
    assert r.status_code == 200
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"


# ---------------------------------------------------------------------------
# «Герметичность» узлов: битый state -> INTERNAL_ERROR, не исключение
# ---------------------------------------------------------------------------


def test_recommend_policy_does_not_raise_on_broken_state():
    result = recommend_policy({"request_id": "x", "validated": None})
    assert result["response"]["error"]["code"] == "INTERNAL_ERROR"
    assert result["response"]["request_id"] == "x"


def test_explain_coverage_does_not_raise_on_broken_state():
    result = explain_coverage({"request_id": "x", "validated": None})
    assert result["response"]["error"]["code"] == "INTERNAL_ERROR"


def test_issue_policy_does_not_raise_on_broken_state():
    result = issue_policy({"request_id": "x", "validated": None})
    assert result["response"]["error"]["code"] == "INTERNAL_ERROR"
