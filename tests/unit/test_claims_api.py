# -*- coding: utf-8 -*-
"""API приёма заявлений и реестра полисов (FastAPI TestClient)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from insurance_core.claims_api import create_app
from tests.claims_data import claim_payload, policy_payload


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "claims.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def create_policy(client: TestClient, **overrides):
    return client.post("/api/v1/policies", json=policy_payload(**overrides))


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_read_policy_and_conditions(client):
    response = create_policy(client)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "policy-001"
    assert body["status"] == "issued"
    assert body["terms_count"] == 5

    policy = client.get("/api/v1/policies/policy-001")
    assert policy.status_code == 200
    assert policy.json()["coverage_amount"] == 10000
    assert policy.json()["terms_version"] == "1.0.0"

    conditions = client.get("/api/v1/policies/policy-001/conditions")
    assert conditions.status_code == 200
    terms = conditions.json()["terms"]
    assert len(terms) == 5
    fall = next(t for t in terms if t["clause_id"] == "COVERAGE-1")
    assert fall["payout_percent"] == 80
    assert fall["max_payout"] == 50000


def test_duplicate_policy_conflict(client):
    assert create_policy(client).status_code == 201
    response = create_policy(client)
    assert response.status_code == 409
    assert response.json()["code"] == "POLICY_ALREADY_EXISTS"


def test_policy_not_found(client):
    assert client.get("/api/v1/policies/missing").status_code == 404
    assert client.get("/api/v1/policies/missing/conditions").status_code == 404
    response = client.post("/api/v1/claims", json=claim_payload(policy_id="missing"))
    assert response.status_code == 404
    assert response.json()["code"] == "POLICY_NOT_FOUND"


def test_claim_payout_full_cycle(client):
    assert create_policy(client).status_code == 201
    response = client.post("/api/v1/claims", json=claim_payload())
    assert response.status_code == 201
    claim = response.json()
    assert claim["verdict"] == "payout"
    assert Decimal(claim["amount"]) == Decimal("8000.00")
    assert claim["amount_rub"] == 8000
    assert claim["clause_id"] == "COVERAGE-1"
    assert claim["citation"] == "П. 2.1"
    assert claim["clause_text"].strip()
    assert claim["terms_version"] == "1.0.0"
    assert claim["breakdown"]

    stored = client.get(f"/api/v1/claims/{claim['id']}")
    assert stored.status_code == 200
    assert stored.json()["amount"] == claim["amount"]

    listed = client.get("/api/v1/policies/policy-001/claims")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == claim["id"]


def test_claim_exclusion_denial_has_citation(client):
    assert create_policy(client).status_code == 201
    response = client.post(
        "/api/v1/claims",
        json=claim_payload(risk_code="THEFT_STREET", damage_amount="10000.00"),
    )
    assert response.status_code == 201
    claim = response.json()
    assert claim["verdict"] == "denial"
    assert claim["reason_code"] == "not_covered"
    assert Decimal(claim["amount"]) == Decimal("0")
    assert claim["amount_rub"] == 0
    assert claim["clause_id"] == "EXCLUSION-7"
    assert claim["citation"] == "П. 3.4"
    assert claim["clause_text"].strip()


def test_claim_outside_period_is_exclusion_0(client):
    assert create_policy(client).status_code == 201
    response = client.post(
        "/api/v1/claims",
        json=claim_payload(occurred_at="2025-12-31T12:00:00+05:00"),
    )
    assert response.status_code == 201
    claim = response.json()
    assert claim["verdict"] == "denial"
    assert claim["reason_code"] == "not_covered"
    assert claim["clause_id"] == "EXCLUSION-0"
    assert claim["citation"] == "EXCLUSION-0"
    assert claim["clause_text"].strip()


def test_claim_inactive_policy_conflict(client):
    assert create_policy(client, status="issuing").status_code == 201
    response = client.post("/api/v1/claims", json=claim_payload())
    assert response.status_code == 409
    assert response.json()["code"] == "POLICY_NOT_ACTIVE"


def test_claim_unknown_risk_is_validation_error(client):
    assert create_policy(client).status_code == 201
    response = client.post("/api/v1/claims", json=claim_payload(risk_code="ALIEN"))
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "INVALID_CLAIM"
    assert body["details"]["error"] == "unknown_event_code"


def test_create_policy_with_mismatched_terms_version(client):
    payload = policy_payload()
    payload["terms"][0]["terms_version"] = "0.9.0"
    response = client.post("/api/v1/policies", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_TERMS"


def test_create_policy_with_bad_period(client):
    response = create_policy(client, ends_at="2025-12-31T23:59:59+05:00")
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
