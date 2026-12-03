"""Тесты для реализации RAG-компонента в explain_coverage."""

import pytest
from typing import List, Dict

from backend.agent.nodes.handlers import (
    explain_coverage,
    _validate_citations,
    _generate_explanation_summary,
)
from backend.agent.schemas import ExplainCoverageRequest
from backend.agent.state import make_initial_state


def test_validate_citations_valid():
    """Тест валидации цитат с корректными clause_id."""
    clause_ids = ["COVERAGE-1", "EXCLUSION-7"]
    coverage_rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "П. 2.1"},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "П. 3.4"},
    ]

    assert _validate_citations(clause_ids, coverage_rules) is True


def test_validate_citations_invalid():
    """Тест валидации цитат с некорректными clause_id."""
    clause_ids = ["COVERAGE-1", "INVALID-999"]
    coverage_rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "П. 2.1"},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "П. 3.4"},
    ]

    assert _validate_citations(clause_ids, coverage_rules) is False


def test_generate_explanation_summary():
    """Тест генерации краткого объяснения."""
    coverage_rules = [
        {
            "clause_id": "COVERAGE-1",
            "type": "coverage",
            "text": "П. 2.1: Повреждение при падении",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "text": "П. 3.4: Кража вне места хранения",
        },
        {
            "clause_id": "LIMIT-1",
            "type": "limit",
            "text": "Сумма выплаты ограничена",
        },
    ]

    summary, clause_ids = _generate_explanation_summary(coverage_rules)

    assert len(summary) <= 6
    assert "COVERAGE-1" in clause_ids
    assert "EXCLUSION-7" in clause_ids
    assert "LIMIT-1" in clause_ids


def test_generate_explanation_summary_limit():
    """Тест ограничения количества пунктов в summary."""
    coverage_rules = [
        {"clause_id": f"COVERAGE-{i}", "type": "coverage", "text": f"П. 2.{i}"}
        for i in range(1, 8)
    ]

    summary, clause_ids = _generate_explanation_summary(coverage_rules)

    # Должно быть не более 6 пунктов
    assert len(summary) <= 6


def test_explain_coverage_valid_request():
    """Тест explain_coverage с корректным запросом."""
    # Создаем тестовый запрос
    request_data = {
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
                "text": "П. 2.1: Повреждение устройства в результате падения с высоты",
            },
            {
                "clause_id": "EXCLUSION-7",
                "type": "exclusion",
                "risk_code": "THEFT_STREET",
                "text": (
                    "П. 3.4: Кража вне места хранения "
                    "(улица, транспорт) не покрывается"
                ),
            },
        ],
    }

    # Валидируем запрос
    explain_request = ExplainCoverageRequest.model_validate(request_data)

    # Создаем состояние агента
    state = make_initial_state(request_data, "/v1/explain-coverage")
    state["validated"] = explain_request

    # Выполняем обработку
    result = explain_coverage(state)

    # Проверяем результат
    assert "response" in result
    assert result["response"]["request_id"] == "req-002"
    assert "explanation" in result["response"]
    assert "summary" in result["response"]["explanation"]
    assert "clause_ids" in result["response"]["explanation"]


def test_explain_coverage_invalid_citation():
    """Тест explain_coverage с некорректными clause_id."""
    # Создаем тестовый запрос
    request_data = {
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
                "text": "П. 2.1: Повреждение устройства в результате падения с высоты",
            },
        ],
    }

    # Валидируем запрос
    explain_request = ExplainCoverageRequest.model_validate(request_data)

    # Создаем состояние агента
    state = make_initial_state(request_data, "/v1/explain-coverage")
    state["validated"] = explain_request

    # Проверяем валидацию цитат отдельно
    # Замена dict() на model_dump() для Pydantic v2
    coverage_rules = [rule.model_dump() for rule in explain_request.coverage_rules]
    clause_ids = ["COVERAGE-1", "INVALID-999"]  # Некорректный clause_id

    assert _validate_citations(clause_ids, coverage_rules) is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])