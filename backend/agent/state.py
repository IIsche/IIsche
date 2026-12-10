"""AgentState — состояние графа LangGraph (Agent API v1).

Хранит сырой вход, результат валидации Pydantic-схемой, определённое
намерение (intent) и выход узла-обработчика.
"""

from __future__ import annotations

from typing import Any, Optional, TypedDict

from backend.agent.schemas import (
    ExplainCoverageRequest,
    IssuePolicyRequest,
    RecommendPolicyRequest,
)


class AgentState(TypedDict, total=False):
    """Схема состояния графа страхового агента.

    Поля:
        raw_payload:    исходный JSON запроса от backend (до валидации).
        endpoint:       путь HTTP-эндпоинта, если известен
                        ("/v1/recommend-policy" и т.п.).
        request_id:     идентификатор запроса — присутствует всегда (контракт).
        intent:         определённое роутером намерение (str значение Intent).
        validated:      распарсенная Pydantic-модель запроса (если валидация прошла).
        validation_error: структурированная ошибка валидации/роутинга
                        (ErrorBody-совместимый dict).
        response:       итоговый словарь ответа агента (JSON-совместимый).
    """

    raw_payload: dict[str, Any]
    endpoint: Optional[str]
    request_id: Optional[str]
    intent: Optional[str]
    validated: Optional[
        RecommendPolicyRequest | ExplainCoverageRequest | IssuePolicyRequest
    ]
    validation_error: Optional[dict[str, str]]
    response: Optional[dict[str, Any]]


#: начальное (пустое) состояние для вызова графа
def make_initial_state(
    raw_payload: dict[str, Any], endpoint: Optional[str] = None
) -> AgentState:
    return AgentState(
        raw_payload=raw_payload,
        endpoint=endpoint,
        request_id=raw_payload.get("request_id"),
        intent=None,
        validated=None,
        validation_error=None,
        response=None,
    )


__all__ = ["AgentState", "make_initial_state"]
