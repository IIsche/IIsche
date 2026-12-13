"""Тесты keyword-RAG модуля и узла retrieval (Domain 3)."""

from __future__ import annotations

import pytest

from backend.agent import retrieval
from backend.agent.nodes.retrieval import retrieval_node
from backend.agent.schemas import ExplainCoverageRequest

EXPLAIN = {
    "request_id": "req-expl",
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
            "text": "Падение с высоты",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "Кража на улице",
        },
    ],
}

INDEX_RULES = [
    {
        "clause_id": "EXCLUSION-7",
        "type": "exclusion",
        "text": "Кража вне места хранения (улица, транспорт) не покрывается",
    },
    {
        "clause_id": "COVERAGE-1",
        "type": "coverage",
        "text": "Повреждение устройства в результате падения с высоты",
    },
    {
        "clause_id": "LIMIT-1",
        "type": "limit",
        "text": "Сумма выплаты не превышает страховую сумму",
    },
]


@pytest.fixture
def indexed():
    """Заполняет глобальный индекс (изоляция — autouse в conftest)."""
    retrieval.build_index(INDEX_RULES)
    return INDEX_RULES


def _validated() -> ExplainCoverageRequest:
    return ExplainCoverageRequest.model_validate(EXPLAIN)


def test_retrieval_node_extracts_rules_from_payload():
    result = retrieval_node({"validated": _validated()})
    assert result["retrieved_clause_ids"]
    assert "COVERAGE-1" in result["retrieved_clause_ids"]
    ids = {rule["clause_id"] for rule in result["retrieved_rules"]}
    assert ids == set(result["retrieved_clause_ids"])


def test_retrieval_node_uses_global_index(indexed):
    top = retrieval.retrieve_rules("кража на улице", None, limit=2)
    assert top
    assert top[0]["clause_id"] == "EXCLUSION-7"


def test_build_index_fills_reverse_map(indexed):
    assert "EXCLUSION-7" in retrieval.get_index().get("кража", set())


def test_reset_index_clears_global_index(indexed):
    assert retrieval.get_index()
    retrieval.reset_index()
    assert retrieval.get_index() == {}
