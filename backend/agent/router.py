"""Роутер намерений (route_intent) + узел ошибки.

Порядок определения намерения:

1. явный путь HTTP-эндпоинта (``state["endpoint"]``) — источник истины
   сетевого контракта, LLM его не переопределяет;
2. LLM-классификатор (function calling) — когда путь неизвестен;
3. эвристика по operation_id / request_id и уникальным полям payload —
   гарантированный фолбэк, если LLM выключен или ответил мусором.

Результат работы роутера — обновление state (intent, routing_source,
validated, validation_error); conditional edge графа отправляет выполнение
в нужный узел-обработчик либо в error_handler.
"""

from __future__ import annotations

import json
import os
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from backend.agent import llm
from backend.agent.schemas import (
    ENDPOINT_INTENTS,
    INTENT_KEYWORDS,
    Intent,
    RouteDecision,
)
from backend.agent.state import AgentState

#: сколько символов payload показывать классификатору
_MAX_PAYLOAD_CHARS = 4000

_ROUTER_PROMPT = (
    "Ты — диспетчер Agent API микрострахования. По JSON-запросу определи "
    "одно намерение:\n"
    "- recommend_policy — подбор страхового продукта для товаров корзины "
    "(есть items и available_insurance_products);\n"
    "- explain_coverage — объяснение условий полиса простым языком "
    "(есть coverage_rules);\n"
    "- issue_policy — выпуск полиса по офферу "
    "(есть operation_id, offer, insured_item);\n"
    "- value_narrative — объяснение ценности страховки до покупки "
    "(есть value_facts).\n"
    "- policy_receipt — подтверждение ценности полиса после покупки "
    "(policy, value_facts).\n"
    "- claim_assist — помощь по страховому случаю "
    "(user_description, policy_context).\n"
    "- explain_denial — объяснение отказа в выплате "
    "(verdict, clause_id, claim).\n"
    "Опирайся только на поля запроса. Верни JSON с полем intent."
)

_INTENT_HINTS = {
    "recommend_policy": "подбор продукта: items, available_insurance_products",
    "explain_coverage": "объяснение условий: coverage_rules, product",
    "issue_policy": "выпуск полиса: operation_id, offer, insured_item",
    "value_narrative": "ценность страховки: value_facts, product, coverage_rules",
    "policy_receipt": "квитанция ценности: policy, value_facts, coverage_rules",
    "claim_assist": "помощь по случаю: user_description, policy_context",
    "explain_denial": "объяснение отказа: verdict, clause_id, claim",
}


def _detect_by_keywords(payload: dict[str, Any]) -> Intent | None:
    """Эвристика: уникальные поля payload как голоса за каждый интент."""
    keys = {k.lower() for k in payload}

    scores: dict[Intent, int] = {i: 0 for i in Intent}
    for key in ("items", "cart_id", "available_insurance_products"):
        if key in keys:
            scores[Intent.RECOMMEND_POLICY] += 1
    if "coverage_rules" in keys:
        scores[Intent.EXPLAIN_COVERAGE] += 1
    # value_facts присутствует и в explain-запросах как coverage_rules, поэтому
    # его вес выше: наличие value_facts однозначно указывает на value_narrative.
    if "value_facts" in keys:
        scores[Intent.VALUE_NARRATIVE] += 2
    for key in ("operation_id", "offer", "insured_item"):
        if key in keys:
            scores[Intent.ISSUE_POLICY] += 1
    # policy_receipt: квитанция ценности после покупки (policy + value_facts).
    if "policy" in keys and "value_facts" in keys and "coverage_rules" in keys:
        scores[Intent.POLICY_RECEIPT] += 3
    # claim_assist: свободное описание случая (уникальное поле user_description).
    if "user_description" in keys:
        scores[Intent.CLAIM_ASSIST] += 2
    # explain_denial: объяснение отказа (claim + verdict + clause_id).
    if "clause_id" in keys and "verdict" in keys and "claim" in keys:
        scores[Intent.EXPLAIN_DENIAL] += 2

    best = max(scores, key=lambda i: scores[i])
    return best if scores[best] >= 1 else None


def classify_intent(state: AgentState) -> Intent | None:
    """Чистая функция: endpoint/payload -> Intent (или None)."""
    endpoint = (state.get("endpoint") or "").strip()
    if endpoint in ENDPOINT_INTENTS:
        return ENDPOINT_INTENTS[endpoint][0]

    payload = state.get("raw_payload") or {}

    op = str(payload.get("operation_id", "")).lower()
    if any(word in op for word in ("issue", "policy")):
        return Intent.ISSUE_POLICY
    rid = str(payload.get("request_id", "")).lower()
    for intent_value, keywords in INTENT_KEYWORDS.items():
        if any(word in rid for word in keywords[:1]):
            return Intent(intent_value)

    return _detect_by_keywords(payload)


def classify_intent_llm(state: AgentState) -> Intent | None:
    """LLM-классификатор намерения; None, если LLM недоступен или ошибся."""
    model = llm.get_chat_model()
    if model is None:
        return None
    payload = state.get("raw_payload") or {}
    try:
        payload_text = json.dumps(payload, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        payload_text = str(payload)
    hints = "\n".join(f"- {name}: {text}" for name, text in _INTENT_HINTS.items())
    user_prompt = (
        f"Возможные намерения:\n{hints}\n\n"
        f"Запрос (JSON, обрезан до {_MAX_PAYLOAD_CHARS} символов):\n"
        f"{payload_text[:_MAX_PAYLOAD_CHARS]}"
    )
    messages = [
        SystemMessage(content=_ROUTER_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    decision = llm.call_structured(model, RouteDecision, messages)
    if decision is None:
        return None
    return decision.intent


def _llm_router_active(state: AgentState) -> bool:
    """LLM-роутер работает, если он включён и endpoint не задан явно."""
    if (state.get("endpoint") or "").strip() in ENDPOINT_INTENTS:
        forced = os.environ.get("AGENT_LLM_ROUTER", "").strip().lower()
        return forced in {"1", "on", "true", "always", "yes"}
    return llm.llm_enabled()


def route_intent(state: AgentState) -> AgentState:
    """Узел графа: определяет намерение и валидирует payload Pydantic-схемой.

    Пишет в state: intent, routing_source, validated (или validation_error)
    и обнуляет счётчики самопроверки — каждый вызов начинается заново.
    """
    payload = state.get("raw_payload") or {}
    request_id = payload.get("request_id") or state.get("request_id")
    endpoint = (state.get("endpoint") or "").strip()

    intent = classify_intent(state)
    routing_source = "endpoint" if endpoint in ENDPOINT_INTENTS else "heuristic"

    if _llm_router_active(state):
        llm_intent = classify_intent_llm(state)
        if llm_intent is not None:
            intent = llm_intent
            routing_source = "llm"

    base: dict[str, Any] = {
        "intent": intent.value if intent else None,
        "routing_source": routing_source,
        "retry_count": 0,
        "reflection_error": None,
        "response": None,
    }

    if intent is None:
        return {
            **base,
            "validated": None,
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
            **base,
            "validated": None,
            "validation_error": {
                "code": "INVALID_RESPONSE_SCHEMA",
                "message": f"Payload не прошёл валидацию схемы "
                f"{schema.__name__}: {exc.errors(include_url=False)[:3]}",
            },
        }

    return {
        **base,
        "request_id": request_id or validated.request_id,
        "validated": validated,
        "validation_error": None,
    }


#: reverse-map: значение Intent -> схема запроса
_SCHEMA_BY_INTENT = {i.value: s for i, s in ENDPOINT_INTENTS.values()}


def route_after_intent(state: AgentState) -> str:
    """Conditional-edge function: имя следующего узла по результатам роутинга.

    Для explain_coverage следующая остановка — planner: он решает, нужен ли
    узел retrieval, или можно сразу переходить к explain_coverage.
    """
    if state.get("validation_error"):
        return "error_handler"
    intent = state.get("intent")
    if intent == "explain_coverage":
        return "planner"
    return intent or "error_handler"


def route_after_planner(state: AgentState) -> str:
    """Conditional-edge function: после planner — retrieval или explain."""
    if state.get("plan_use_retrieval"):
        return "retrieval"
    return "explain_coverage"


def route_after_reflection(state: AgentState) -> str:
    """Conditional-edge function: повторить генерацию или завершить граф."""
    if state.get("reflection_error") and not state.get("response"):
        return "explain_coverage"
    return "end"


__all__ = [
    "classify_intent",
    "classify_intent_llm",
    "route_after_intent",
    "route_after_planner",
    "route_after_reflection",
    "route_intent",
]
