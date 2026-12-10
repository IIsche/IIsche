"""Тесты для узла explain_coverage и его внутренних функций.

Покрывают:
  - интеграционный путь через explain_coverage (включая ветку INVALID_RESPONSE_SCHEMA);
  - фикс TypeError при передаче Pydantic-моделей;
  - отсутствие поля `recommendation` в ответе explain_coverage;
  - строгий лимит summary <= max_items с приоритетом exclusion -> limit -> coverage;
  - unit-тесты на _validate_citations.
"""

from backend.agent.nodes.handlers import (
    _generate_explanation_summary,
    _validate_citations,
    explain_coverage,
)
from backend.agent.schemas import ExplainCoverageRequest


def _make_request(
    coverage_rules: list[dict], request_id: str = "req-001"
) -> ExplainCoverageRequest:
    return ExplainCoverageRequest(
        request_id=request_id,
        product={
            "id": "prod-001",
            "name": "Смартфон Aurora X5",
            "category": "smartphones",
            "price": 8999,
        },
        insurance_product={
            "id": "device-protection",
            "name": "Защита техники",
            "terms_version": "1.0.0",
        },
        coverage_rules=coverage_rules,
    )


# ---------------------------------------------------------------------------
# Интеграционные тесты через explain_coverage
# ---------------------------------------------------------------------------


def test_explain_coverage_accepts_pydantic_models():
    request = _make_request(
        [
            {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
            {
                "clause_id": "EXCLUSION-7",
                "type": "exclusion",
                "text": "Кража на улице",
            },
        ]
    )
    result = explain_coverage({"validated": request})
    assert "error" not in result["response"]
    assert result["response"]["explanation"]["clause_ids"] == [
        "COVERAGE-1",
        "EXCLUSION-7",
    ]


def test_explain_coverage_catches_hallucinated_citation(monkeypatch):
    """Ключевой тест ревью: галлюцинация ловится в узле, а не в валидаторе напрямую."""

    def fake_generator(rules, max_items=6):
        return ["Фейковое"], ["INVALID-999"]

    monkeypatch.setattr(
        "backend.agent.nodes.handlers._generate_explanation_summary",
        fake_generator,
    )
    request = _make_request(
        [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"}]
    )
    result = explain_coverage({"validated": request})
    assert result["response"]["error"]["code"] == "INVALID_RESPONSE_SCHEMA"
    assert "unknown:INVALID-999" in result["response"]["error"]["message"]


def test_explain_coverage_catches_duplicate_citation(monkeypatch):
    def fake_generator(rules, max_items=6):
        return ["Дубль"], ["COVERAGE-1", "COVERAGE-1"]

    monkeypatch.setattr(
        "backend.agent.nodes.handlers._generate_explanation_summary",
        fake_generator,
    )
    request = _make_request(
        [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"}]
    )
    result = explain_coverage({"validated": request})
    assert result["response"]["error"]["code"] == "INVALID_RESPONSE_SCHEMA"
    assert "duplicate:COVERAGE-1" in result["response"]["error"]["message"]


def test_explain_coverage_has_no_recommendation_field():
    request = _make_request(
        [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"}]
    )
    result = explain_coverage({"validated": request})
    assert "recommendation" not in result["response"]


# ---------------------------------------------------------------------------
# Строгий лимит summary <= max_items
# ---------------------------------------------------------------------------


def test_summary_respects_strict_limit():
    """Суммарная длина summary строго <= max_items, даже если правил больше."""
    rules = (
        [
            {
                "clause_id": f"EXCLUSION-{i}",
                "type": "exclusion",
                "text": f"Искл {i}",
            }
            for i in range(1, 9)
        ]
        + [
            {"clause_id": f"LIMIT-{i}", "type": "limit", "text": f"Лим {i}"}
            for i in range(1, 3)
        ]
        + [
            {
                "clause_id": f"COVERAGE-{i}",
                "type": "coverage",
                "text": f"Покр {i}",
            }
            for i in range(1, 8)
        ]
    )
    summary, clause_ids = _generate_explanation_summary(rules, max_items=6)

    assert len(summary) <= 6
    # clause_ids — все переданные, даже если не попали в summary
    # (backend валидирует subset)
    assert len(clause_ids) == len(rules)


def test_priority_exclusion_first():
    """Исключения занимают summary первыми.

    limit/coverage попадают туда, только если осталось место.
    """
    rules = (
        [
            {
                "clause_id": f"EXCLUSION-{i}",
                "type": "exclusion",
                "text": f"Искл {i}",
            }
            for i in range(1, 4)
        ]
        + [{"clause_id": "LIMIT-1", "type": "limit", "text": "Лим"}]
        + [
            {
                "clause_id": f"COVERAGE-{i}",
                "type": "coverage",
                "text": f"Покр {i}",
            }
            for i in range(1, 10)
        ]
    )
    summary, _ = _generate_explanation_summary(rules, max_items=6)

    assert len(summary) == 6
    assert summary[0].startswith("Не покрывается")
    assert summary[1].startswith("Не покрывается")
    assert summary[2].startswith("Не покрывается")
    assert summary[3].startswith("Ограничение")
    assert summary[4].startswith("Покрытие")
    assert summary[5].startswith("Покрытие")


def test_real_data_all_exclusions_fit_but_no_coverage():
    """На реальных данных (6 исключений, 1 лимит, 6 покрытий) при max_items=6:
    все исключения помещаются, а покрытия не показываются — это ожидаемо при жёстком
    лимите. Тест фиксирует поведение, чтобы его нельзя было случайно сломать.
    """
    rules = (
        [
            {
                "clause_id": f"EXCLUSION-{i}",
                "type": "exclusion",
                "text": f"Искл {i}",
            }
            for i in range(7, 13)
        ]
        + [{"clause_id": "LIMIT-1", "type": "limit", "text": "Лимит"}]
        + [
            {
                "clause_id": f"COVERAGE-{i}",
                "type": "coverage",
                "text": f"Покр {i}",
            }
            for i in range(1, 7)
        ]
    )
    summary, _ = _generate_explanation_summary(rules, max_items=6)

    assert len(summary) == 6
    assert all(s.startswith("Не покрывается") for s in summary)
    # ни limit, ни coverage не попали
    assert not any(s.startswith("Ограничение") for s in summary)
    assert not any(s.startswith("Покрытие") for s in summary)


def test_few_exclusions_leave_room_for_coverage():
    """Если исключений мало — в summary попадают и limit, и покрытия."""
    rules = [
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "text": "Кража на улице",
        },
        {"clause_id": "LIMIT-1", "type": "limit", "text": "Не более 50 000 ₽"},
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
        {"clause_id": "COVERAGE-2", "type": "coverage", "text": "Жидкость"},
    ]
    summary, _ = _generate_explanation_summary(rules, max_items=6)

    assert len(summary) == 4
    assert summary[0].startswith("Не покрывается")
    assert summary[1].startswith("Ограничение")
    assert summary[2].startswith("Покрытие")
    assert summary[3].startswith("Покрытие")


def test_generate_explanation_summary_empty():
    summary, clause_ids = _generate_explanation_summary([])
    assert summary == []
    assert clause_ids == []


def test_zero_budget_returns_empty_summary():
    """При max_items=0 summary пуст — жёсткий лимит важнее любого приоритета."""
    rules = [{"clause_id": "EXCLUSION-1", "type": "exclusion", "text": "Искл 1"}]
    summary, clause_ids = _generate_explanation_summary(rules, max_items=0)
    assert summary == []
    assert clause_ids == ["EXCLUSION-1"]


# ---------------------------------------------------------------------------
# Unit-тесты _validate_citations
# ---------------------------------------------------------------------------


def test_validate_citations_ok():
    rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "..."},
    ]
    assert _validate_citations(["COVERAGE-1", "EXCLUSION-7"], rules) == []


def test_validate_citations_unknown_id():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    assert _validate_citations(["COVERAGE-1", "EXCLUSION-99"], rules) == [
        "unknown:EXCLUSION-99"
    ]


def test_validate_citations_duplicate():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    assert "duplicate:COVERAGE-1" in _validate_citations(
        ["COVERAGE-1", "COVERAGE-1"], rules
    )


def test_validate_citations_empty_with_rules():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    assert "empty" in _validate_citations([], rules)


def test_validate_citations_empty_without_rules():
    assert _validate_citations([], []) == []


def test_validate_citations_malformed_rule():
    rules = [{"type": "coverage", "text": "..."}]
    problems = _validate_citations(["COVERAGE-1"], rules)
    assert "malformed_rule" in problems
    assert "unknown:COVERAGE-1" in problems
