"""Тест старта сервиса: RAG-индекс строится из базовых правил."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.agent import retrieval
from backend.agent.service import app


def test_startup_builds_retrieval_index():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        index = retrieval.get_index()
    assert index, "индекс должен быть построен при старте сервиса"
    assert "EXCLUSION-7" in index.get("кража", set())


def test_default_rules_available():
    rules = retrieval.load_default_rules()
    assert len(rules) == 14
    clause_ids = {rule["clause_id"] for rule in rules}
    assert {"COVERAGE-1", "EXCLUSION-7", "LIMIT-1"} <= clause_ids
