"""Пустые узлы-обработчики трёх операций Agent API v1.

Каждый узел получает AgentState с уже валидированным `validated` и
должен вернуть dict с полем `response` — итоговый JSON по контракту.
Реальная логика (LLM/правила) будет добавлена отдельно; сейчас это
стабы с корректной формой ответа-заглушки.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from backend.agent.state import AgentState


def _validate_citations(
    clause_ids: List[str], coverage_rules: List[Dict]
) -> bool:
    """Валидация цитат: проверяет, что все clause_id существуют в правилах."""
    available_clause_ids = {rule["clause_id"] for rule in coverage_rules}
    return set(clause_ids).issubset(available_clause_ids)


def _generate_explanation_summary(
    coverage_rules: List[Dict], max_items: int = 6
) -> Tuple[List[str], List[str]]:
    """Генерирует краткое объяснение и список clause_id."""
    # Группировка правил по типу
    coverage_by_type: Dict[str, List[Dict]] = {}
    clause_ids = []

    for rule in coverage_rules:
        rule_type = rule["type"]
        if rule_type not in coverage_by_type:
            coverage_by_type[rule_type] = []
        coverage_by_type[rule_type].append(rule)
        clause_ids.append(rule["clause_id"])

    summary_parts = []

    # Обработка покрытия (coverage)
    if "coverage" in coverage_by_type:
        coverage_items = [
            f"{rule['text']}" for rule in coverage_by_type["coverage"]
        ]
        if coverage_items:
            summary_parts.append(
                f"Покрытие: {', '.join(coverage_items[:max_items])}"
            )

    # Обработка исключений (exclusion)
    if "exclusion" in coverage_by_type:
        exclusion_items = [
            f"{rule['text']}" for rule in coverage_by_type["exclusion"]
        ]
        if exclusion_items:
            summary_parts.append(
                f"Не покрывается: {', '.join(exclusion_items[:max_items])}"
            )

    # Обработка ограничений (limit)
    if "limit" in coverage_by_type:
        limit_items = [
            f"{rule['text']}" for rule in coverage_by_type["limit"]
        ]
        if limit_items:
            summary_parts.append(
                f"Ограничения: {', '.join(limit_items[:max_items])}"
            )

    # Ограничиваем количество пунктов
    if len(summary_parts) > max_items:
        summary_parts = summary_parts[:max_items]

    return summary_parts, clause_ids


def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage (объяснение покрытия)."""
    req = state["validated"]

    # Генерация объяснения
    summary, clause_ids = _generate_explanation_summary(req.coverage_rules)

    # Валидация цитат
    # (Строка разбита для соблюдения лимита длины)
    rules_as_dicts = [rule.model_dump() for rule in req.coverage_rules]
    if not _validate_citations(clause_ids, rules_as_dicts):
        return {
            "response": {
                "request_id": req.request_id,
                "error": {
                    "code": "INVALID_RESPONSE_SCHEMA",
                    "message": "Некорректные clause_id в ответе",
                },
            }
        }

    return {
        "response": {
            "request_id": req.request_id,
            "explanation": {
                "summary": summary,
                "clause_ids": clause_ids,
            },
        }
    }


def recommend_policy(state: AgentState) -> dict:
    """Узел POST /v1/recommend-policy (подбор продукта). TODO: логика агента."""
    req = state["validated"]
    return {
        "response": {
            "request_id": req.request_id,
            "recommendation": None,  # stub: заполнит модуль подбора
        }
    }


def issue_policy(state: AgentState) -> dict:
    """Узел POST /v1/issue-policy (выпуск полиса, идемпотентность). TODO."""
    req = state["validated"]
    return {
        "response": {
            "request_id": req.request_id,
            "operation_id": req.operation_id,
            "result": None,  # stub: заполнит модуль выпуска
        }
    }


def error_handler(state: AgentState) -> dict:
    """Служебный узел: конвертирует validation_error в контрактный ответ."""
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


__all__ = [
    "recommend_policy",
    "explain_coverage",
    "issue_policy",
    "error_handler",
]