"""Тесты keyword-RAG модуля и узла retrieval (Domain 2.5)."""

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

# Правило COVERAGE-5 НЕ входит в payload EXPLAIN: его появление в результате
# доказывает, что узел ищет по глобальному индексу, а не по правилам запроса.
INDEX_RULES = [
    {
        "clause_id": "COVERAGE-5",
        "type": "coverage",
        "text": "Защита техники от пожара",
    },
    {
        "clause_id": "EXCLUSION-7",
        "type": "exclusion",
        "text": "Кража вне места хранения (улица, транспорт) не покрывается",
    },
]


@pytest.fixture
def indexed():
    """Заполняет глобальный индекс (изоляция — autouse в conftest)."""
    retrieval.build_index(INDEX_RULES)
    return INDEX_RULES


def _validated() -> ExplainCoverageRequest:
    return ExplainCoverageRequest.model_validate(EXPLAIN)


def test_retrieval_node_uses_global_index(indexed):
    """Узел ищет по глобальному индексу, а не по правилам из payload."""
    result = retrieval_node({"validated": _validated()})
    # COVERAGE-5 отсутствует в payload — значит использован индекс.
    assert result["retrieved_clause_ids"] == ["COVERAGE-5"]
    ids = {rule["clause_id"] for rule in result["retrieved_rules"]}
    assert ids == set(result["retrieved_clause_ids"])


def test_retrieval_node_without_index_returns_empty():
    """Без построенного индекса узел не подменяет его правилами из payload."""
    result = retrieval_node({"validated": _validated()})
    assert result["retrieved_clause_ids"] == []
    assert result["retrieved_rules"] == []


def test_retrieve_rules_ranks_relevant_first(indexed):
    top = retrieval.retrieve_rules("кража на улице", None, limit=2)
    assert top
    assert top[0]["clause_id"] == "EXCLUSION-7"


def test_build_index_fills_reverse_map(indexed):
    assert "EXCLUSION-7" in retrieval.get_index().get("кража", set())


def test_reset_index_clears_global_index(indexed):
    assert retrieval.get_index()
    retrieval.reset_index()
    assert retrieval.get_index() == {}
