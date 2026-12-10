"""Тесты графа агента: AgentState, route_intent, схемы, пустые узлы."""

import pytest

from backend.agent import run_agent
from backend.agent.graph import build_agent_graph
from backend.agent.router import (
    classify_intent,
    route_after_intent,
    route_intent,
)
from backend.agent.schemas import (
    ExplainCoverageRequest,
    IssuePolicyRequest,
    RecommendPolicyRequest,
)
from backend.agent.state import AgentState, make_initial_state

RECOMMEND = {
    "request_id": "req-001",
    "cart_id": "cart-001",
    "customer_context": {"test_scenario": "standard"},
    "items": [
        {
            "product_id": "prod-001",
            "name": "Смартфон Aurora X5",
            "category": "smartphones",
            "price": 8999,
            "attributes": {"storage_gb": 256},
            "risk_factors": ["FALL"],
        }
    ],
    "available_insurance_products": [
        {
            "id": "device-protection",
            "name": "Защита техники",
            "applicable_categories": ["smartphones"],
        }
    ],
}
EXPLAIN = {
    "request_id": "req-002",
    "product": {
        "id": "prod-001",
        "name": "Смартфон Aurora X5",
        "category": "smartphones",
        "price": 8999,
    },
    "insurance_product": {
        "id": "device-protection",
        "name": "Защита техники",
        "terms_version": "1.0.0",
    },
    "coverage_rules": [
        {
            "clause_id": "COVERAGE-1",
            "type": "coverage",
            "risk_code": "FALL",
            "payout_percent": 80,
            "text": "П. 2.1",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "П. 3.4",
        },
    ],
}
ISSUE = {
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
        "name": "Смартфон Aurora X5",
        "price": 8999,
    },
    "customer": {"name": "Иван Петров", "contact": "ivan@example.com"},
}


def test_agent_state_is_typed_dict():
    assert "raw_payload" in AgentState.__annotations__
    st = make_initial_state(RECOMMEND, "/v1/recommend-policy")
    assert st["request_id"] == "req-001" and st["intent"] is None


@pytest.mark.parametrize(
    "payload,expected",
    [
        (RECOMMEND, "recommend_policy"),
        (EXPLAIN, "explain_coverage"),
        (ISSUE, "issue_policy"),
    ],
)
def test_route_intent_by_endpoint(payload, expected):
    st = route_intent(make_initial_state(payload))
    assert st["intent"] == expected
    assert not st.get("validation_error")
    assert route_after_intent(st) == expected


@pytest.mark.parametrize(
    "endpoint,expected",
    [
        ("/v1/recommend-policy", "recommend_policy"),
        ("/v1/explain-coverage", "explain_coverage"),
        ("/v1/issue-policy", "issue_policy"),
    ],
)
def test_classify_intent_explicit_endpoint(endpoint, expected):
    st = make_initial_state({}, endpoint=endpoint)
    assert classify_intent(st).value == expected


def test_schemas_validate_contract_examples():
    RecommendPolicyRequest.model_validate(RECOMMEND)
    ExplainCoverageRequest.model_validate(EXPLAIN)
    IssuePolicyRequest.model_validate(ISSUE)


def test_invalid_payload_goes_to_error_handler():
    resp = run_agent({"foo": "bar"}, "/v1/recommend-policy")
    assert resp["error"]["code"] == "INVALID_RESPONSE_SCHEMA"


def test_unknown_intent_returns_structured_error():
    resp = run_agent({"request_id": "x"})
    assert resp["error"]["code"] == "INVALID_RESPONSE_SCHEMA"


def test_graph_nodes_registered():
    compiled = build_agent_graph()
    nodes = set(compiled.get_graph().nodes)
    assert {
        "route_intent",
        "recommend_policy",
        "explain_coverage",
        "issue_policy",
        "error_handler",
    } <= nodes


@pytest.mark.parametrize(
    "payload,key",
    [
        (RECOMMEND, "recommendation"),
        (EXPLAIN, "explanation"),
        (ISSUE, "result"),
    ],
)
def test_nodes_return_request_id_and_operation_result(
    payload, key, tmp_path, monkeypatch
):
    monkeypatch.setenv("AGENT_DB_PATH", str(tmp_path / "agent.sqlite"))
    resp = run_agent(payload)
    assert resp["request_id"] == payload["request_id"]
    assert isinstance(resp.get(key), dict)


def test_issue_policy_returns_issued_result(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_DB_PATH", str(tmp_path / "agent.sqlite"))
    resp = run_agent(ISSUE)
    assert resp["result"]["status"] == "issued"
    assert resp["result"]["policy_number"].startswith("POL-")
