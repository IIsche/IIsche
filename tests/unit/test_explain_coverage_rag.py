"""Тесты для узла explain_coverage и его внутренних функций.

Покрывают:
  - интеграционный путь через explain_coverage (включая ветку INVALID_RESPONSE_SCHEMA,
    которая раньше была недостижима — замечание ревью);
  - фикс TypeError при передаче Pydantic-моделей;
  - отсутствие лишнего поля `recommendation` в ответе explain_coverage;
  - бюджетирование summary: исключения не теряются, покрытия обрезаются;
  - формат summary — отдельные предложения, а не склейка через запятую;
  - unit-тесты на _validate_citations (ok, unknown, duplicate, empty, malformed).
"""

import pytest

from backend.agent.nodes.handlers import (
    _generate_explanation_summary,
    _validate_citations,
    explain_coverage,
)
from backend.agent.schemas import ExplainCoverageRequest


def _make_request(coverage_rules: list[dict], request_id: str = "req-001") -> ExplainCoverageRequest:
    """Фабрика валидного запроса ExplainCoverageRequest для тестов."""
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
# 1. Интеграционные тесты через explain_coverage
# ---------------------------------------------------------------------------

def test_explain_coverage_accepts_pydantic_models():
    """Фикс TypeError: узел не падает, когда coverage_rules — Pydantic-модели."""
    request = _make_request([
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "Кража на улице"},
    ])
    result = explain_coverage({"validated": request})

    assert "error" not in result["response"]
    assert result["response"]["explanation"]["summary"]
    assert result["response"]["explanation"]["clause_ids"] == ["COVERAGE-1", "EXCLUSION-7"]


def test_explain_coverage_catches_hallucinated_citation(monkeypatch):
    """Ключевой тест ревью: галлюцинация LLM ловится в узле, а не в валидаторе напрямую.

    Подменяем генератор — имитируем будущий LLM-генератор, который выдумал
    clause_id "INVALID-999". Узел обязан вернуть INVALID_RESPONSE_SCHEMA.

    Без этого теста ветка `if problems:` в explain_coverage — мёртвый код:
    детерминированный генератор всегда возвращает только существующие clause_id.
    """
    def fake_generator(rules, max_items=6):
        return ["Фейковое объяснение"], ["INVALID-999"]

    monkeypatch.setattr(
        "backend.agent.nodes.handlers._generate_explanation_summary",
        fake_generator,
    )

    request = _make_request([
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
    ])
    result = explain_coverage({"validated": request})

    assert "error" in result["response"]
    assert result["response"]["error"]["code"] == "INVALID_RESPONSE_SCHEMA"
    assert "unknown:INVALID-999" in result["response"]["error"]["message"]


def test_explain_coverage_catches_duplicate_citation(monkeypatch):
    """Узел ловит дубликаты clause_id (контракт: clause_ids — множество)."""
    def fake_generator(rules, max_items=6):
        return ["Дубль"], ["COVERAGE-1", "COVERAGE-1"]

    monkeypatch.setattr(
        "backend.agent.nodes.handlers._generate_explanation_summary",
        fake_generator,
    )

    request = _make_request([
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
    ])
    result = explain_coverage({"validated": request})

    assert result["response"]["error"]["code"] == "INVALID_RESPONSE_SCHEMA"
    assert "duplicate:COVERAGE-1" in result["response"]["error"]["message"]


def test_explain_coverage_has_no_recommendation_field():
    """В ответе explain_coverage не должно быть поля recommendation."""
    request = _make_request([
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
    ])
    result = explain_coverage({"validated": request})

    assert "recommendation" not in result["response"]


# ---------------------------------------------------------------------------
# 2. Тесты генератора summary (бюджетирование, приоритизация, формат)
# ---------------------------------------------------------------------------

def test_summary_is_readable_and_keeps_all_exclusions():
    """Все исключения на месте, каждая строка — отдельное правило."""
    rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
        {"clause_id": "COVERAGE-2", "type": "coverage", "text": "Жидкость"},
        {"clause_id": "LIMIT-1", "type": "limit", "text": "Не более 50 000 ₽"},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "Кража на улице"},
        {"clause_id": "EXCLUSION-8", "type": "exclusion", "text": "Утеря"},
        {"clause_id": "EXCLUSION-9", "type": "exclusion", "text": "Износ"},
        {"clause_id": "EXCLUSION-10", "type": "exclusion", "text": "Софт"},
        {"clause_id": "EXCLUSION-11", "type": "exclusion", "text": "Небрежность"},
        {"clause_id": "EXCLUSION-12", "type": "exclusion", "text": "Умысел"},
    ]
    summary, clause_ids = _generate_explanation_summary(rules, max_items=6)

    # Все 6 исключений — на месте, несмотря на бюджет 6
    exclusion_lines = [s for s in summary if s.startswith("Не покрывается")]
    assert len(exclusion_lines) == 6

    # Каждая строка — одно правило, без склейки через запятую
    for line in summary:
        assert line.count(":") >= 1  # "Покрытие: ..." / "Не покрывается: ..."
        assert "," not in line  # склейки правил через запятую нет

    # clause_ids — все переданные
    assert clause_ids == [r["clause_id"] for r in rules]


def test_coverage_budget_respected():
    """Покрытия обрезаются по бюджету после исключений и лимитов."""
    rules = (
        [{"clause_id": "EXCLUSION-1", "type": "exclusion", "text": "Искл 1"}]
        + [{"clause_id": f"LIMIT-{i}", "type": "limit", "text": f"Лим {i}"} for i in range(1, 3)]
        + [{"clause_id": f"COVERAGE-{i}", "type": "coverage", "text": f"Покр {i}"} for i in range(1, 8)]
    )
    summary, _ = _generate_explanation_summary(rules, max_items=6)

    # Бюджет 6 = 2 limit + 4 coverage. Исключение — вне бюджета.
    coverage_lines = [s for s in summary if s.startswith("Покрытие")]
    limit_lines = [s for s in summary if s.startswith("Ограничение")]
    exclusion_lines = [s for s in summary if s.startswith("Не покрывается")]

    assert len(exclusion_lines) == 1
    assert len(limit_lines) == 2
    assert len(coverage_lines) == 4


def test_generate_explanation_summary_empty():
    summary, clause_ids = _generate_explanation_summary([])
    assert summary == []
    assert clause_ids == []


def test_zero_budget_still_shows_exclusions():
    """При max_items=0 исключения всё равно показываются (вне бюджета)."""
    rules = [{"clause_id": "EXCLUSION-1", "type": "exclusion", "text": "Искл 1"}]
    summary, _ = _generate_explanation_summary(rules, max_items=0)

    assert len(summary) == 1
    assert summary[0].startswith("Не покрывается")


# ---------------------------------------------------------------------------
# 3. Unit-тесты на _validate_citations (новая сигнатура: list[str] проблем)
# ---------------------------------------------------------------------------

def test_validate_citations_ok():
    rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "..."},
    ]
    assert _validate_citations(["COVERAGE-1", "EXCLUSION-7"], rules) == []


def test_validate_citations_unknown_id():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    problems = _validate_citations(["COVERAGE-1", "EXCLUSION-99"], rules)
    assert problems == ["unknown:EXCLUSION-99"]


def test_validate_citations_duplicate():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    problems = _validate_citations(["COVERAGE-1", "COVERAGE-1"], rules)
    assert "duplicate:COVERAGE-1" in problems


def test_validate_citations_empty_with_rules():
    rules = [{"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."}]
    assert "empty" in _validate_citations([], rules)


def test_validate_citations_empty_without_rules():
    # Нет правил и нет ссылок — валидно (нечего цитировать)
    assert _validate_citations([], []) == []


def test_validate_citations_malformed_rule():
    rules = [{"type": "coverage", "text": "..."}]  # нет clause_id
    problems = _validate_citations(["COVERAGE-1"], rules)
    assert "malformed_rule" in problems
    assert "unknown:COVERAGE-1" in problems