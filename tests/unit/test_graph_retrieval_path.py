"""Тест пути графа planner -> retrieval -> explain_coverage (Reasoning/Domain)."""

from __future__ import annotations

from backend.agent import graph as graph_module
from backend.agent.state import make_initial_state

EXPLAIN = {
    "request_id": "req-graph-retr",
    "product": {
        "id": "prod-001",
        "name": "Смартфон Aurora X5",
        "category": "smartphones",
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
            "text": "Падение",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "Кража на улице",
        },
    ],
}


def test_graph_runs_retrieval_then_explain(monkeypatch):
    calls: list[str] = []
    real_retrieval = graph_module.retrieval_node
    real_explain = graph_module.explain_coverage

    def spy_retrieval(state):
        calls.append("retrieval")
        return real_retrieval(state)

    def spy_explain(state):
        calls.append("explain_coverage")
        return real_explain(state)

    monkeypatch.setattr(graph_module, "retrieval_node", spy_retrieval)
    monkeypatch.setattr(graph_module, "explain_coverage", spy_explain)

    compiled = graph_module.build_agent_graph()
    config = {"configurable": {"thread_id": "t-graph-retr"}}
    state = compiled.invoke(
        make_initial_state(EXPLAIN, "/v1/explain-coverage"), config=config
    )

    assert "retrieval" in calls
    assert "explain_coverage" in calls
    assert state["plan_use_retrieval"] is True
    assert state["retrieved_clause_ids"]
    assert "explanation" in state["response"]

    # citation subset: агент не выдумывает идентификаторы
    allowed = {"COVERAGE-1", "EXCLUSION-7"}
    assert set(state["response"]["explanation"]["clause_ids"]) <= allowed
