# -*- coding: utf-8 -*-
"""Интеграция магазин → агент → ответ для /check-coverage.

Сценарии: успех через реальный Agent Service, strict proxy, demo fallback,
недоступность, таймаут, невалидная схема и неизвестный clause_id.
"""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agent.service import app as agent_service_app
from backend.shop.agent_client import AgentClient, AgentTimeout
from backend.shop.main import create_app

from .conftest import make_settings


def _json_body(request: httpx.Request) -> dict:
    return json.loads(request.content.decode("utf-8"))


def _real_agent_transport() -> httpx.MockTransport:
    """Мок-транспорт, который реально вызывает backend.agent.service."""

    def handler(request: httpx.Request) -> httpx.Response:
        with TestClient(agent_service_app) as agent_client:
            response = agent_client.post(request.url.path, json=_json_body(request))
        return httpx.Response(response.status_code, json=response.json())

    return httpx.MockTransport(handler)


def _agent_app(tmp_path, transport: httpx.MockTransport):
    agent = AgentClient("http://localhost:8001", 2.5, transport=transport)
    app = create_app(make_settings(tmp_path), agent_client=agent)
    return app


def test_agent_check_coverage_success(tmp_path):
    app = _agent_app(tmp_path, _real_agent_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/check-coverage",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["product_id"] == "prod-001"
    assert body["source"] == "agent"
    assert body["fallback"] is False
    assert body["summary"]
    assert body["clause_ids"]
    assert set(body["clause_ids"]).issubset(
        {"COVERAGE-1", "COVERAGE-2", "COVERAGE-3", "COVERAGE-4",
         "COVERAGE-5", "COVERAGE-6", "LIMIT-1", "EXCLUSION-0",
         "EXCLUSION-7", "EXCLUSION-8", "EXCLUSION-9", "EXCLUSION-10",
         "EXCLUSION-11", "EXCLUSION-12"}
    )


def test_demo_coverage_check_success(tmp_path):
    app = _agent_app(tmp_path, _real_agent_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/demo/coverage-check",
            json={"product_id": "prod-002"},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["product_id"] == "prod-002"
    assert body["fallback"] is False
    assert body["source"] == "agent"


def test_get_product_coverage_returns_frontend_dto(tmp_path):
    app = _agent_app(tmp_path, _real_agent_transport())
    with TestClient(app) as client:
        response = client.get("/api/v1/products/prod-001/coverage")
    assert response.status_code == 200, response.text
    body = response.json()
    # Поля, которые читает site/src/api/shopApi.ts (CoverageDto).
    assert body["insurance_product_id"] == "device-protection"
    assert body["coverage_amount"] == 50000
    assert body["coverage_period_days"] == 365
    assert body["terms_version"] == "1.0.0"
    assert body["agent_summary"]
    assert body["summary"]
    assert isinstance(body["clauses"], list) and len(body["clauses"]) == 14
    for clause in body["clauses"]:
        assert clause["clause_id"]
        assert clause.get("text") or clause.get("clause_text")
    fall = next(c for c in body["clauses"] if c["clause_id"] == "COVERAGE-1")
    assert fall["citation"] == "П. 2.1"
    exclusion = next(c for c in body["clauses"] if c["clause_id"] == "EXCLUSION-7")
    assert exclusion["citation"] == "П. 3.4"


def test_get_product_coverage_maps_timeout_to_408(tmp_path):
    app = _agent_app(tmp_path, _timeout_transport())
    with TestClient(app) as client:
        response = client.get("/api/v1/products/prod-001/coverage")
    assert response.status_code == 408
    assert response.json()["code"] == "AGENT_TIMEOUT"


def test_get_product_coverage_maps_invalid_schema_to_422(tmp_path):
    app = _agent_app(tmp_path, _invalid_schema_transport())
    with TestClient(app) as client:
        response = client.get("/api/v1/products/prod-001/coverage")
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_RESPONSE_SCHEMA"


def test_agent_check_coverage_unavailable(client_no_agent):
    response = client_no_agent.post(
        "/api/v1/agent/check-coverage",
        json={"product_id": "prod-001"},
    )
    assert response.status_code == 502
    assert response.json()["code"] == "AGENT_UNAVAILABLE"


def _timeout_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("agent timeout", request=request)

    return httpx.MockTransport(handler)


def test_agent_timeout_proxy_returns_408(tmp_path):
    app = _agent_app(tmp_path, _timeout_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/check-coverage",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 408
    assert response.json()["code"] == "AGENT_TIMEOUT"


def test_agent_timeout_demo_uses_template_fallback(tmp_path):
    app = _agent_app(tmp_path, _timeout_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/demo/coverage-check",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["fallback"] is True
    assert body["fallback_reason"] == "agent_timeout"
    assert body["source"] == "template"
    assert body["summary"]


def _invalid_schema_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = _json_body(request)
        return httpx.Response(
            200,
            json={"request_id": payload["request_id"], "unexpected": True},
        )

    return httpx.MockTransport(handler)


def test_agent_invalid_schema_proxy_returns_422(tmp_path):
    app = _agent_app(tmp_path, _invalid_schema_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/check-coverage",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_RESPONSE_SCHEMA"


def test_agent_invalid_schema_demo_falls_back(tmp_path):
    app = _agent_app(tmp_path, _invalid_schema_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/demo/coverage-check",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["fallback"] is True
    assert response.json()["fallback_reason"] == "invalid_response"


def _unknown_clause_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = _json_body(request)
        return httpx.Response(
            200,
            json={
                "request_id": payload["request_id"],
                "summary": ["Выдуманное покрытие"],
                "clause_ids": ["EXCLUSION-999"],
                "source": "agent",
            },
        )

    return httpx.MockTransport(handler)


def test_agent_unknown_clause_proxy_returns_422(tmp_path):
    app = _agent_app(tmp_path, _unknown_clause_transport())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/check-coverage",
            json={"product_id": "prod-001"},
        )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_RESPONSE_SCHEMA"


def test_agent_client_calls_check_coverage_url():
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["url"] = str(request.url)
        payload = _json_body(request)
        return httpx.Response(
            200,
            json={
                "request_id": payload["request_id"],
                "summary": ["Покрытие: падение"],
                "clause_ids": ["COVERAGE-1"],
                "source": "agent",
            },
        )

    client = AgentClient(
        "http://localhost:8001",
        2.5,
        transport=httpx.MockTransport(handler),
    )
    result = client.check_coverage(
        {
            "request_id": "req-url",
            "coverage_rules": [{"clause_id": "COVERAGE-1"}],
        }
    )
    assert seen["path"] == "/check-coverage"
    assert seen["url"] == "http://localhost:8001/check-coverage"
    assert result["summary"] == ["Покрытие: падение"]


def test_agent_client_maps_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client = AgentClient(
        "http://localhost:8001",
        2.5,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(AgentTimeout):
        client.check_coverage({"request_id": "req-timeout", "coverage_rules": []})
