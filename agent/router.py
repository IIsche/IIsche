"""Роутер намерений (route_intent) + узел ошибки.

Определяет, на какой из трёх эндпоинтов Agent API v1 направить запрос:
  1. по явному пути HTTP-эндпоинта (state["endpoint"]);
  2. по ключевым словам в request_id / operation_id;
  3. эвристикой по полям payload (уникальные признаки схемы);
затем валидирует payload соответствующей Pydantic-схемой.

Результат работы роутера — обновлённый state с полями intent, validated
и (при неудаче) validation_error; дальше conditional edge графа
отправляет выполнение в нужный узел-обработчик либо в error_handler.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from agent.schemas import (
    ENDPOINT_INTENTS,
    INTENT_KEYWORDS,
    Intent,
)
from agent.state import AgentState


def _detect_by_keywords(payload: dict[str, Any]) -> Intent | None:
    """Эвристика: уникальные поля payload как голоса за каждый интент."""
    keys = {k.lower() for k in payload.keys()}

    scores: dict[Intent, int] = {i: 0 for i in Intent}
    # уникальные признаки RecommendPolicyRequest
    for k in ("items", "cart_id", "available_insurance_products"):
        if k in keys:
            scores[Intent.RECOMMEND_POLICY] += 1
    # уникальные признаки ExplainCoverageRequest
    for k in ("coverage_rules",):
        if k in keys:
            scores[Intent.EXPLAIN_COVERAGE] += 1
    # уникальные признаки IssuePolicyRequest
    for k in ("operation_id", "offer", "insured_item"):
        if k in keys:
            scores[Intent.ISSUE_POLICY] += 1

    best = max(scores, key=lambda i: scores[i])
    return best if scores[best] >= 1 else None


def classify_intent(state: AgentState) -> Intent | None:
    """Чистая функция: endpoint/payload -> Intent (или None, если не определён)."""
    # 1. Явный путь эндпоинта — источник истины (контракт сетевой).
    endpoint = (state.get("endpoint") or "").strip()
    if endpoint in ENDPOINT_INTENTS:
        return ENDPOINT_INTENTS[endpoint][0]

    payload = state.get("raw_payload") or {}

    # 2. Подсказка в operation_id / request_id (напр. "issue-order-001-policy-001").
    op = str(payload.get("operation_id", "")).lower()
    if any(word in op for word in ("issue", "policy")):
        return Intent.ISSUE_POLICY
    rid = str(payload.get("request_id", "")).lower()
    for intent_value, keywords in INTENT_KEYWORDS.items():
        if any(word in rid for word in keywords[:1]):  # первое слово — префикс-маркер
            return Intent(intent_value)

    # 3. Эвристика по структуре payload.
    return _detect_by_keywords(payload)


def route_intent(state: AgentState) -> AgentState:
    """Узел графа: определяет намерение и валидирует payload Pydantic-схемой.

    Пишет в state: intent, validated (или validation_error).
    """
    payload = state.get("raw_payload") or {}
    request_id = payload.get("request_id") or state.get("request_id")
    intent = classify_intent(state)

    if intent is None:
        return {
            **state,
            "intent": None,
            "validation_error": {
                "code": "INVALID_RESPONSE_SCHEMA",
                "message": "Не удалось определить назначение запроса (recommend/explain/issue)",
            },
        }

    schema = _SCHEMA_BY_INTENT[intent.value]
    try:
        validated = schema.model_validate(payload)
    except ValidationError as exc:
        return {
            **state,
            "intent": intent.value,
            "validation_error": {
                "code": "INVALID_RESPONSE_SCHEMA",
                "message": f"Payload не прошёл валидацию схемы {schema.__name__}: "
                f"{exc.errors(include_url=False)[:3]}",
            },
        }

    return {
        **state,
        "intent": intent.value,
        "request_id": request_id or validated.request_id,
        "validated": validated,
        "validation_error": None,
    }


#: reverse-map: значение Intent -> схема запроса
_SCHEMA_BY_INTENT = {i.value: s for i, s in ENDPOINT_INTENTS.values()}


def route_after_intent(state: AgentState) -> str:
    """Conditional-edge function: имя следующего узла по результатам роутинга."""
    if state.get("validation_error"):
        return "error_handler"
    return state.get("intent") or "error_handler"


__all__ = ["route_intent", "classify_intent", "route_after_intent"]