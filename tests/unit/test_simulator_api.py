# -*- coding: utf-8 -*-
"""Симулятор событий и batch-раннер 40 кейсов через API."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from insurance_core.claims_api import create_app
from insurance_core.models import PayoutResult
from insurance_core.simulator import load_cases, run_batch
from tests.claims_data import claim_payload, policy_payload


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "claims.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def create_policy(client: TestClient, **overrides):
    return client.post("/api/v1/policies", json=policy_payload(**overrides))


def test_simulator_returns_payout_without_persisting(client):
    assert create_policy(client).status_code == 201

    response = client.post(
        "/api/v1/simulator/events",
        json=claim_payload(),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verdict"] == "payout"
    assert Decimal(body["amount"]) == Decimal("8000.00")
    assert body["amount_rub"] == 8000
    assert body["clause_id"] == "COVERAGE-1"
    assert body["citation"] == "П. 2.1"
    assert body["clause_text"].strip()
    assert body["breakdown"]

    # Симулятор не создаёт заявление.
    listed = client.get("/api/v1/policies/policy-001/claims")
    assert listed.status_code == 200
    assert listed.json()["total"] == 0


def test_simulator_exclusion_has_citation(client):
    assert create_policy(client).status_code == 201
    response = client.post(
        "/api/v1/simulator/events",
        json=claim_payload(risk_code="THEFT_STREET", damage_amount="10000.00"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] == "denial"
    assert body["amount_rub"] == 0
    assert body["clause_id"] == "EXCLUSION-7"
    assert body["citation"] == "П. 3.4"
    assert body["clause_text"].strip()


def test_simulator_unknown_policy(client):
    response = client.post(
        "/api/v1/simulator/events",
        json=claim_payload(policy_id="missing"),
    )
    assert response.status_code == 404
    assert response.json()["code"] == "POLICY_NOT_FOUND"


def test_simulator_inactive_policy(client):
    assert create_policy(client, status="issuing").status_code == 201
    response = client.post("/api/v1/simulator/events", json=claim_payload())
    assert response.status_code == 409
    assert response.json()["code"] == "POLICY_NOT_ACTIVE"


def test_batch_runner_40_cases_metrics(client):
    response = client.post("/api/v1/simulator/batch")
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["total"] == 40
    assert report["verdict_correct"] == 40
    assert report["verdict_accuracy"] == 1.0
    assert report["payout_cases"] == 20
    assert report["amount_exact"] == 20
    assert report["calc_accuracy"] == 1.0
    assert report["denials_without_clause"] == 0
    assert report["failures"] == []
    assert report["gates"] == {
        "verdict_accuracy_ge_0_9": True,
        "calc_accuracy_eq_1": True,
        "denials_without_clause_eq_0": True,
    }


def test_batch_runner_counts_wrong_calculation():
    cases = load_cases()
    first = cases[0]

    def wrong(case):
        result = PayoutResult(
            verdict="payout",
            amount=Decimal("1.00"),
            clause_code=case.expected.clause_code,
            clause_id=case.expected.clause_id,
            citation=case.expected.citation or "",
            clause_text="цитата",
        )
        return result

    report = run_batch([first], wrong)
    assert report.total == 1
    assert report.verdict_correct == 1
    assert report.amount_exact == 0
    assert report.calc_accuracy == 0.0
    assert report.gates["calc_accuracy_eq_1"] is False
