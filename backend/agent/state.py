"""AgentState — состояние графа LangGraph (Agent API v1).

Хранит сырой вход, результат валидации Pydantic-схемой, определённое
намерение (intent), историю сообщений (краткосрочная память) и выход
узла-обработчика вместе со служебными флагами самопроверки.
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from backend.agent.schemas import (
    ClaimAssistRequest,
    ExplainCoverageRequest,
    ExplainDenialRequest,
    IssuePolicyRequest,
    PolicyReceiptRequest,
    RecommendPolicyRequest,
    ValueNarrativeRequest,
)


class AgentState(TypedDict, total=False):
    """Схема состояния графа страхового агента.

    Поля:
        raw_payload:    исходный JSON запроса от backend (до валидации).
        endpoint:       путь HTTP-эндпоинта, если известен.
        request_id:     идентификатор запроса — присутствует всегда.
        intent:         намерение, определённое роутером (значение Intent).
        routing_source: чем выбрано намерение: llm / heuristic / endpoint.
        validated:      распарсенная Pydantic-модель запроса.
        validation_error: структурированная ошибка валидации/роутинга.
        response:       итоговый словарь ответа агента (JSON-совместимый).
        messages:       история обмена с LLM (краткосрочная память потока).
        llm_used:       ответ узла сгенерирован LLM, а не шаблоном.
        llm_failed:     LLM была доступна, но узел ушёл в детерминированный
                        fallback (для внутренней отладки, не в ответе API).
        retry_count:    сколько раз узел уже перезапускался после reflection.
        reflection_error: замечания самопроверки, которые видны следующей
                        попытке генерации.
        retrieved_clause_ids: правила, отобранные RAG-поиском для промпта.
        retrieved_rules: сами объекты отобранных правил (не только id).
        plan_use_retrieval: решение planner — вызывать ли узел retrieval.
        plan_reasoning: короткое обоснование решения планировщика.
    """

    raw_payload: dict[str, Any]
    endpoint: str | None
    request_id: str | None
    intent: str | None
    routing_source: str | None
    validated: (
        RecommendPolicyRequest
        | ExplainCoverageRequest
        | IssuePolicyRequest
        | ValueNarrativeRequest
        | PolicyReceiptRequest
        | ClaimAssistRequest
        | ExplainDenialRequest
        | None
    )
    validation_error: dict[str, str] | None
    response: dict[str, Any] | None
    messages: Annotated[list[AnyMessage], add_messages]
    llm_used: bool
    llm_failed: bool
    retry_count: int
    reflection_error: str | None
    retrieved_clause_ids: list[str]
    retrieved_rules: list[dict[str, Any]]
    plan_use_retrieval: bool
    plan_reasoning: str


def make_initial_state(
    raw_payload: dict[str, Any], endpoint: str | None = None
) -> AgentState:
    """Начальное состояние для вызова графа."""
    return AgentState(
        raw_payload=raw_payload,
        endpoint=endpoint,
        request_id=raw_payload.get("request_id"),
        intent=None,
        routing_source=None,
        validated=None,
        validation_error=None,
        response=None,
        messages=[],
        llm_used=False,
        llm_failed=False,
        retry_count=0,
        reflection_error=None,
        retrieved_clause_ids=[],
        retrieved_rules=[],
        plan_use_retrieval=False,
        plan_reasoning="",
    )


__all__ = ["AgentState", "make_initial_state"]
