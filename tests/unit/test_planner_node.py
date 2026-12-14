"""Тесты для узла planner: LLM решает, нужен ли retrieval."""

from __future__ import annotations

from backend.agent import llm as llm_module
from backend.agent.nodes.planner import PlanDecision, planner
from backend.agent.schemas import ExplainCoverageRequest


def _make_state(rules_count: int = 1) -> dict:
    """Создаёт валидное состояние с ExplainCoverageRequest."""
    rules = [
        {"clause_id": f"COVERAGE-{i}", "type": "coverage", "text": f"Правило {i}"}
        for i in range(1, rules_count + 1)
    ]
    req = ExplainCoverageRequest(
        request_id="req-planner-test",
        product={"id": "prod-001", "name": "Смартфон"},
        insurance_product={"id": "device-protection", "name": "Защита"},
        coverage_rules=rules,
    )
    return {"validated": req}


class _MockRunner:
    def __init__(self, decision: PlanDecision):
        self.decision = decision

    def invoke(self, messages):
        return self.decision


class _MockModel:
    """Минимальная заглушка GigaChat для planner."""

    def __init__(self, decision: PlanDecision):
        self.decision = decision

    def with_structured_output(self, schema):
        return _MockRunner(self.decision)


def test_planner_respects_llm_skip_decision(monkeypatch):
    """LLM решила, что правил достаточно → retrieval пропускается."""
    model = _MockModel(
        PlanDecision(use_retrieval=False, reasoning="правил достаточно")
    )
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: model)

    result = planner(_make_state(rules_count=6))
    assert result["plan_use_retrieval"] is False
    assert result["plan_reasoning"] == "правил достаточно"


def test_planner_respects_llm_retrieve_decision(monkeypatch):
    """LLM решила, что правил мало → retrieval выполняется."""
    model = _MockModel(
        PlanDecision(use_retrieval=True, reasoning="правил мало")
    )
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: model)

    result = planner(_make_state(rules_count=1))
    assert result["plan_use_retrieval"] is True
    assert result["plan_reasoning"] == "правил мало"


def test_planner_falls_back_when_llm_disabled(monkeypatch):
    """Если LLM недоступна, planner консервативно выбирает retrieval."""
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: None)

    result = planner(_make_state(rules_count=1))
    assert result["plan_use_retrieval"] is True
    assert "LLM недоступен" in result["plan_reasoning"]


def test_planner_skips_retrieval_when_many_rules(monkeypatch):
    """Эвристика: при >=10 правилах retrieval пропускается без вызова LLM."""

    def _boom():
        raise AssertionError("LLM не должна вызываться при большом числе правил")

    monkeypatch.setattr(llm_module, "get_chat_model", _boom)

    result = planner(_make_state(rules_count=10))
    assert result["plan_use_retrieval"] is False
    assert "правил достаточно" in result["plan_reasoning"]


def test_planner_below_threshold_asks_llm(monkeypatch):
    """9 правил — порог не достигнут, решение принимает LLM."""
    model = _MockModel(PlanDecision(use_retrieval=True, reasoning="правил мало"))
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: model)

    result = planner(_make_state(rules_count=9))
    assert result["plan_use_retrieval"] is True
    assert result["plan_reasoning"] == "правил мало"