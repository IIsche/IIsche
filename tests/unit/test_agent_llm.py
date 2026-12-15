"""Тесты LLM-слоя агента: ройтинг, tools, reflection, память, RAG.

Сеть не используется: вместо GigaChat подставляется скриптованная модель,
которая повторяет нужный интерфейс (with_structured_output / bind_tools /
invoke). Так проверяется логика агента, а не доступность внешнего API.
"""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from backend.agent import llm as llm_module
from backend.agent.graph import build_agent_graph
from backend.agent.nodes.handlers import (
    SYSTEM_PROMPT,
    TOOLS,
    check_operation_id,
    generate_policy_number,
    reflection,
    retrieve_rules,
    save_policy,
)
from backend.agent.nodes.planner import PlanDecision
from backend.agent.router import route_intent
from backend.agent.schemas import (
    ExplanationDraft,
    Intent,
    RecommendationDraft,
    RouteDecision,
)
from backend.agent.state import make_initial_state

EXPLAIN = {
    "request_id": "req-explain",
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
            "text": "Падение и механические повреждения",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "Кража на улице не покрывается",
        },
    ],
}

RECOMMEND = {
    "request_id": "req-recommend",
    "cart_id": "cart-001",
    "items": [
        {
            "product_id": "prod-001",
            "name": "Смартфон Aurora X5",
            "category": "smartphones",
            "price": 8999,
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

ISSUE = {
    "request_id": "req-issue",
    "operation_id": "op-llm-001",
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


class _Runner:
    def __init__(self, model: _ScriptedModel) -> None:
        self._model = model

    def invoke(self, messages):
        self._model.calls.append(list(messages))
        if not self._model.structured:
            raise RuntimeError("нет скриптованного structured-ответа")
        value = self._model.structured.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


class _Bound:
    def __init__(self, model: _ScriptedModel) -> None:
        self._model = model

    def invoke(self, messages):
        self._model.calls.append(list(messages))
        if not self._model.tool_script:
            return AIMessage(content="готово")
        return self._model.tool_script.pop(0)


class _ScriptedModel:
    """Минимальная замена ChatGigaChat для тестов без сети."""

    def __init__(self, structured=None, chat=None, tool_script=None) -> None:
        self.structured = list(structured or [])
        self.chat = list(chat or [])
        self.tool_script = list(tool_script or [])
        self.calls: list[list] = []

    def with_structured_output(self, schema):
        return _Runner(self)

    def bind_tools(self, tools):
        self.bound_tools = list(tools)
        return _Bound(self)

    def invoke(self, messages):
        self.calls.append(list(messages))
        if not self.chat:
            raise RuntimeError("нет скриптованного текстового ответа")
        return AIMessage(content=self.chat.pop(0))


@pytest.fixture
def agent_db(tmp_path, monkeypatch):
    path = tmp_path / "agent.sqlite"
    monkeypatch.setenv("AGENT_DB_PATH", str(path))
    return path


def _patch_model(monkeypatch, model: _ScriptedModel) -> _ScriptedModel:
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-credentials")
    # conftest выключает LLM по умолчанию; для этих тестов включаем обратно,
    # иначе роутер не станет использовать подменённую модель.
    monkeypatch.setenv("AGENT_LLM", "on")
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: model)
    return model


def _run(payload: dict, endpoint: str, thread_id: str | None = None) -> dict:
    """Прогон локального графа (свой MemorySaver, без глобального кэша)."""
    graph = build_agent_graph()
    thread = thread_id or payload["request_id"]
    config = {"configurable": {"thread_id": thread}}
    state = graph.invoke(make_initial_state(payload, endpoint=endpoint), config=config)
    return state


# ---------------------------------------------------------------------------
# Role и конфигурация
# ---------------------------------------------------------------------------


def test_system_prompt_sets_role_and_limits():
    lowered = SYSTEM_PROMPT.lower()
    assert "микрострахованию" in lowered
    assert "6" in SYSTEM_PROMPT and "пунктов" in lowered
    assert "не имеешь права выдумывать" in lowered


def test_llm_disabled_without_credentials(monkeypatch):
    monkeypatch.delenv("GIGACHAT_CREDENTIALS", raising=False)
    monkeypatch.delenv("GIGACHAT_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("AGENT_LLM", raising=False)
    assert llm_module.llm_enabled() is False
    assert llm_module.get_chat_model() is None


def test_llm_can_be_forced_off_with_env(monkeypatch):
    monkeypatch.setenv("GIGACHAT_CREDENTIALS", "test-credentials")
    monkeypatch.setenv("AGENT_LLM", "off")
    assert llm_module.llm_enabled() is False


def test_cloud_ru_unavailable_falls_back_to_deterministic(monkeypatch, agent_db):
    """Ошибка Cloud.ru не должна ронять граф или возвращать ошибку клиенту."""
    monkeypatch.setenv("CLOUD_RU_API_KEY", "invalid-key")
    monkeypatch.setenv("AGENT_LLM", "on")
    monkeypatch.delenv("GIGACHAT_CREDENTIALS", raising=False)
    monkeypatch.delenv("GIGACHAT_ACCESS_TOKEN", raising=False)

    model = _ScriptedModel(structured=[RuntimeError("Cloud.ru unavailable")])
    monkeypatch.setitem(
        sys.modules,
        "langchain_openai",
        SimpleNamespace(ChatOpenAI=lambda **kwargs: model),
    )

    result = _run(EXPLAIN, "/v1/explain-coverage")
    assert "error" not in result["response"]
    assert result["llm_used"] is False
    assert set(result["response"]["explanation"]["clause_ids"]) == {
        "COVERAGE-1",
        "EXCLUSION-7",
    }
    assert result["response"]["explanation"]["summary"]


# ---------------------------------------------------------------------------
# Reasoning: LLM-ройтинг
# ---------------------------------------------------------------------------


def test_router_uses_llm_when_endpoint_unknown(monkeypatch):
    model = _ScriptedModel(structured=[RouteDecision(intent=Intent.EXPLAIN_COVERAGE)])
    _patch_model(monkeypatch, model)

    state = route_intent(make_initial_state({"request_id": "req-x"}))
    assert state["intent"] == "explain_coverage"
    assert state["routing_source"] == "llm"
    system_message = model.calls[0][0]
    assert system_message.content == SYSTEM_PROMPT or "диспетчер" in (
        system_message.content
    )


def test_explicit_endpoint_wins_over_llm(monkeypatch):
    model = _ScriptedModel(structured=[RouteDecision(intent=Intent.ISSUE_POLICY)])
    _patch_model(monkeypatch, model)
    monkeypatch.delenv("AGENT_LLM_ROUTER", raising=False)

    state = route_intent(
        make_initial_state({"request_id": "req-y"}, "/v1/recommend-policy")
    )
    assert state["intent"] == "recommend_policy"
    assert state["routing_source"] == "endpoint"
    assert model.calls == []


def test_router_falls_back_to_heuristics_when_llm_fails(monkeypatch):
    model = _ScriptedModel(structured=[RuntimeError("model is down")], chat=[])
    _patch_model(monkeypatch, model)

    state = route_intent(make_initial_state(EXPLAIN))
    assert state["intent"] == "explain_coverage"
    assert state["routing_source"] == "heuristic"


# ---------------------------------------------------------------------------
# Reasoning + Action: рекомендация и объяснение через LLM
# ---------------------------------------------------------------------------


def test_llm_recommendation_is_used(monkeypatch, agent_db):
    model = _ScriptedModel(
        structured=[
            RecommendationDraft(
                insurance_product_id="device-protection",
                reason="Смартфон с риском падения — подходит защита техники.",
                applicable=True,
            )
        ]
    )
    _patch_model(monkeypatch, model)

    result = _run(RECOMMEND, "/v1/recommend-policy")
    rec = result["response"]["recommendation"]
    assert rec["insurance_product_id"] == "device-protection"
    assert rec["reason"].startswith("Смартфон с риском падения")
    assert result["llm_used"] is True
    assert model.calls[0][0].content == SYSTEM_PROMPT


def test_llm_recommendation_with_unknown_product_falls_back(monkeypatch, agent_db):
    model = _ScriptedModel(
        structured=[
            RecommendationDraft(
                insurance_product_id="ghost-product",
                reason="Выдуманный продукт",
                applicable=True,
            )
        ]
    )
    _patch_model(monkeypatch, model)

    result = _run(RECOMMEND, "/v1/recommend-policy")
    rec = result["response"]["recommendation"]
    assert rec["insurance_product_id"] == "device-protection"
    assert result["llm_used"] is False


def test_llm_explanation_uses_rules_and_passes_reflection(monkeypatch, agent_db):
    model = _ScriptedModel(
        structured=[
            PlanDecision(use_retrieval=False, reasoning="правил достаточно"),
            ExplanationDraft(
                summary=[
                    "Падение покрывается: выплата 80%.",
                    "Кража на улице не покрывается.",
                ],
                clause_ids=["COVERAGE-1", "EXCLUSION-7"],
            ),
        ]
    )
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN, "/v1/explain-coverage")
    explanation = result["response"]["explanation"]
    assert explanation["summary"][0].startswith("Падение покрывается")
    assert explanation["clause_ids"] == ["COVERAGE-1", "EXCLUSION-7"]
    assert result["llm_used"] is True
    # RAG отобрал правила, которые попали в промпт
    assert "COVERAGE-1" in result["retrieved_clause_ids"]


def test_hallucinated_clause_triggers_reflection_retry(monkeypatch, agent_db):
    model = _ScriptedModel(
        structured=[
            PlanDecision(use_retrieval=False),
            ExplanationDraft(summary=["Придуманный пункт"], clause_ids=["INVALID-999"]),
            ExplanationDraft(
                summary=["Падение покрывается."], clause_ids=["COVERAGE-1"]
            ),
        ]
    )
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN, "/v1/explain-coverage")
    explanation = result["response"]["explanation"]
    assert explanation["clause_ids"] == ["COVERAGE-1"]
    assert result["retry_count"] == 1
    assert result["reflection_error"] is None
    # calls[0] — планировщик, calls[1] — первая генерация; retry — calls[2]
    second_attempt = model.calls[2]
    assert "INVALID-999" in second_attempt[1].content


def test_two_bad_answers_fall_back_to_deterministic(monkeypatch, agent_db):
    bad = ExplanationDraft(summary=["Мимо"], clause_ids=["INVALID-999"])
    model = _ScriptedModel(structured=[PlanDecision(use_retrieval=False), bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN, "/v1/explain-coverage")
    explanation = result["response"]["explanation"]
    assert "error" not in result["response"]
    assert set(explanation["clause_ids"]) == {"COVERAGE-1", "EXCLUSION-7"}
    assert result["llm_used"] is False
    assert result["retry_count"] == 1
    # планировщик (1) + две попытки объяснения (первая и retry после reflection)
    assert len(model.calls) == 3


# ---------------------------------------------------------------------------
# Action: tool calling при выпуске полиса
# ---------------------------------------------------------------------------


def test_issue_policy_runs_tool_loop_and_stays_idempotent(monkeypatch, agent_db):
    tool_script = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "check_operation_id",
                    "args": {"operation_id": ISSUE["operation_id"]},
                    "id": "call-1",
                }
            ],
        ),
        AIMessage(content="Полиса ещё нет, выпускаю."),
    ]
    model = _ScriptedModel(tool_script=tool_script)
    _patch_model(monkeypatch, model)

    first = _run(ISSUE, "/v1/issue-policy")
    assert first["response"]["result"]["status"] == "issued"
    assert first["llm_used"] is True
    number = first["response"]["result"]["policy_number"]
    assert isinstance(model.bound_tools, list)
    assert {tool.name for tool in model.bound_tools} == {
        "check_operation_id",
        "generate_policy_number",
        "save_policy",
    }

    second = _run(ISSUE, "/v1/issue-policy")
    assert second["response"]["result"]["policy_number"] == number


def test_tools_persist_and_validate_policy(agent_db):
    number = generate_policy_number.invoke({})
    assert number.startswith("POL-")
    assert check_operation_id.invoke({"operation_id": "op-tool"}) is None

    payload = {
        "request_id": "req-tool",
        "operation_id": "op-tool",
        "result": {"status": "issued", "policy_number": number},
    }
    saved = save_policy.invoke(
        {
            "operation_id": "op-tool",
            "response_json": json.dumps(payload),
        }
    )
    assert saved == {"saved": True, "duplicate": False}

    stored = check_operation_id.invoke({"operation_id": "op-tool"})
    assert stored["result"]["policy_number"] == number

    duplicate = save_policy.invoke(
        {"operation_id": "op-tool", "response_json": json.dumps(payload)}
    )
    assert duplicate["duplicate"] is True


def test_save_policy_rejects_invalid_contract(agent_db):
    rejected = save_policy.invoke({"operation_id": "op-bad", "response_json": "{}"})
    assert rejected["saved"] is False
    assert rejected["error"].startswith("invalid_schema")
    assert check_operation_id.invoke({"operation_id": "op-bad"}) is None


# ---------------------------------------------------------------------------
# Reflection и RAG как отдельные единицы
# ---------------------------------------------------------------------------


def test_reflection_flags_summary_over_limit():
    req = make_initial_state(EXPLAIN, "/v1/explain-coverage")
    validated = _validated_explain()
    state = {
        **req,
        "validated": validated,
        "intent": "explain_coverage",
        "llm_used": False,
        "response": {
            "request_id": "req-explain",
            "explanation": {
                "summary": ["пункт"] * 7,
                "clause_ids": ["COVERAGE-1"],
            },
        },
    }
    result = reflection(state)
    assert "summary_too_long" in result["response"]["error"]["message"]


def test_retrieve_rules_ranks_relevant_first():
    rules = [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "Кража"},
        {"clause_id": "LIMIT-1", "type": "limit", "text": "Лимит выплаты"},
    ]
    top = retrieve_rules("кража на улице", rules, limit=2)
    assert top[0]["clause_id"] == "EXCLUSION-7"


def _validated_explain():
    from backend.agent.schemas import ExplainCoverageRequest

    return ExplainCoverageRequest.model_validate(EXPLAIN)


# ---------------------------------------------------------------------------
# Memory: краткосрочная память потока
# ---------------------------------------------------------------------------


def test_memory_keeps_thread_history(monkeypatch, agent_db):
    model = _ScriptedModel(
        structured=[
            RecommendationDraft(
                insurance_product_id="device-protection",
                reason="Подходит по категории.",
                applicable=True,
            ),
            RecommendationDraft(
                insurance_product_id="device-protection",
                reason="Повторный запрос в том же потоке.",
                applicable=True,
            ),
        ]
    )
    _patch_model(monkeypatch, model)
    graph = build_agent_graph()
    config = {"configurable": {"thread_id": "thread-memory"}}

    first = graph.invoke(
        make_initial_state(RECOMMEND, "/v1/recommend-policy"), config=config
    )
    second = graph.invoke(
        make_initial_state(RECOMMEND, "/v1/recommend-policy"), config=config
    )
    assert len(second["messages"]) > len(first["messages"])
    assert all(
        not isinstance(message, HumanMessage) or message.content
        for message in second["messages"]
    )
    assert len(second["messages"]) >= 2


def test_tools_registry_exposes_three_tools():
    assert [tool.name for tool in TOOLS] == [
        "check_operation_id",
        "generate_policy_number",
        "save_policy",
    ]
