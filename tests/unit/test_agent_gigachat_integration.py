"""Интеграционный тест с настоящим GigaChat (opt-in, иначе пропускается).

Проверяет, что живая модель действительно принимает роль из SystemMessage и
возвращает валидный контрактный ответ по Agent API v1.

Обычный ``pytest`` держит агент в детерминированном режиме (см. autouse-фикстуру
в ``tests/conftest.py``), поэтому тест помечен ``llm_live`` и по умолчанию
пропускается — прогон остаётся офлайн-дружелюбным и быстрым. Живой вызов
включается явно:

    export GIGACHAT_CREDENTIALS=<authorization key>
    export GIGACHAT_SCOPE=GIGACHAT_API_PERS
    export GIGACHAT_VERIFY_SSL=false
    export AGENT_LLM_TEST_LIVE=1
    python -m pytest -o addopts="" -q tests/unit/test_agent_gigachat_integration.py
"""

from __future__ import annotations

import os

import pytest

from backend.agent import llm
from backend.agent.graph import run_agent

_LIVE = os.environ.get("AGENT_LLM_TEST_LIVE") == "1"

pytestmark = [
    pytest.mark.llm_live,
    pytest.mark.skipif(
        not (_LIVE and llm.llm_enabled()),
        reason=(
            "Live-тест GigaChat включается через AGENT_LLM_TEST_LIVE=1 "
            "при настроенных ключах GigaChat"
        ),
    ),
]

EXPLAIN = {
    "request_id": "it-explain-1",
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
            "text": "П. 2.1: Падение и механические повреждения",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "П. 3.4: Кража на улице не покрывается",
        },
    ],
}


def test_live_gigachat_explain_coverage(monkeypatch, tmp_path):
    """Живой вызов: LLM отвечает, цитаты валидны, контракт не нарушен."""
    monkeypatch.setenv("AGENT_DB_PATH", str(tmp_path / "agent.sqlite"))

    response = run_agent(EXPLAIN, endpoint="/v1/explain-coverage")

    assert response["request_id"] == "it-explain-1"
    assert "error" not in response, response.get("error")
    explanation = response["explanation"]
    assert explanation["summary"], "summary не должен быть пустым"
    allowed = {"COVERAGE-1", "EXCLUSION-7"}
    assert set(explanation["clause_ids"]) <= allowed
