"""Пустые узлы-обработчики трёх операций Agent API v1.

Каждый узел получает AgentState с уже валидированным `validated` и
должен вернуть dict с полем `response` — итоговый JSON по контракту.
Реальная логика (LLM/правила) будет добавлена отдельно; сейчас это
стабы с корректной формой ответа-заглушки.
"""

from __future__ import annotations

from agent.state import AgentState


def recommend_policy(state: AgentState) -> dict:
    """Узел POST /v1/recommend-policy (подбор страхового продукта). TODO: логика агента."""
    req = state["validated"]
    return {
        "response": {
            "request_id": req.request_id,
            "recommendation": None,  # stub: заполнит модуль подбора
        }
    }


def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage (объяснение покрытия). TODO: логика агента."""
    req = state["validated"]
    return {
        "response": {
            "request_id": req.request_id,
            "explanation": None,  # stub: заполнит модуль объяснения
        }
    }


def issue_policy(state: AgentState) -> dict:
    """Узел POST /v1/issue-policy (выпуск полиса, идемпотентность по operation_id). TODO."""
    req = state["validated"]
    return {
        "response": {
            "request_id": req.request_id,
            "operation_id": req.operation_id,
            "result": None,  # stub: заполнит модуль выпуска
        }
    }


def error_handler(state: AgentState) -> dict:
    """Служебный узел: конвертирует validation_error в контрактный ответ с ошибкой."""
    err = state.get("validation_error") or {
        "code": "INVALID_RESPONSE_SCHEMA",
        "message": "Неизвестная ошибка маршрутизации",
    }
    return {
        "response": {
            "request_id": state.get("request_id"),
            "error": err,
        }
    }


__all__ = ["recommend_policy", "explain_coverage", "issue_policy", "error_handler"]