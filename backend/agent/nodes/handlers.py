"""Узлы-обработчики трёх операций Agent API v1.

Каждый узел получает AgentState с уже валидированным `validated` и
возвращает dict с полем `response` — итоговый JSON по контракту.
"""

from __future__ import annotations

from typing import Any

from backend.agent.state import AgentState


def _validate_citations(
    clause_ids: list[str],
    coverage_rules: list[dict[str, Any]],
) -> list[str]:
    """Валидация цитат по контракту Agent API v1 (Операция 2).

    Контракт: все clause_id из ответа должны быть в переданных coverage_rules;
    агент не может добавлять собственные пункты.

    Дополнительные проверки:
      - пустой clause_ids при непустых coverage_rules недопустим
        (контракт: «агент не вернул пустой текст»);
      - дубликаты запрещены — clause_ids по контракту это множество;
      - защита от битых правил (нет KeyError при rule без clause_id).

    Возвращает список проблем (пустой = валидация пройдена):
      - "empty"          — clause_ids пуст, а coverage_rules нет;
      - "malformed_rule" — в coverage_rules есть правило без clause_id;
      - "unknown:<id>"   — выдуманный clause_id;
      - "duplicate:<id>" — повтор в clause_ids.
    """
    problems: list[str] = []

    if not clause_ids and coverage_rules:
        problems.append("empty")

    available: set[str] = set()
    for rule in coverage_rules:
        if not isinstance(rule, dict) or "clause_id" not in rule:
            problems.append("malformed_rule")
            continue
        available.add(rule["clause_id"])

    seen: set[str] = set()
    for cid in clause_ids:
        if cid not in available:
            problems.append(f"unknown:{cid}")
        if cid in seen:
            problems.append(f"duplicate:{cid}")
        seen.add(cid)

    return problems


def _generate_explanation_summary(
    coverage_rules: list[dict[str, Any]],
    max_items: int = 6,
) -> tuple[list[str], list[str]]:
    """Генерирует summary с бюджетированием и приоритизацией.

    Приоритет категорий:
      1. exclusion — ВСЕГДА включаются полностью, вне бюджета.
         Пропуск исключения = риск, что клиент купит полис и не узнает,
         что именно не покрывается. Критично для страхования.
      2. limit — включаются из бюджета (первыми).
      3. coverage — получают оставшийся бюджет.

    Каждое правило выводится отдельной строкой-предложением (без склейки
    через запятую). ``max_items`` — бюджет для limit + coverage;
    исключения не расходуют бюджет.

    Возвращает (summary, clause_ids), где clause_ids — ВСЕ переданные
    идентификаторы (нужны для валидации на backend).
    """
    if max_items < 0:
        max_items = 0

    by_type: dict[str, list[dict[str, Any]]] = {}
    clause_ids: list[str] = []

    for rule in coverage_rules:
        by_type.setdefault(rule.get("type", "coverage"), []).append(rule)
        clause_ids.append(rule["clause_id"])

    summary: list[str] = []

    # 1. Исключения: ВСЕ, всегда, вне бюджета
    for rule in by_type.get("exclusion", []):
        summary.append(f"Не покрывается: {rule['text']}")

    # 2. Ограничения: из бюджета
    budget = max_items
    for rule in by_type.get("limit", []):
        if budget <= 0:
            break
        summary.append(f"Ограничение: {rule['text']}")
        budget -= 1

    # 3. Покрытия: из оставшегося бюджета
    for rule in by_type.get("coverage", []):
        if budget <= 0:
            break
        summary.append(f"Покрытие: {rule['text']}")
        budget -= 1

    return summary, clause_ids


def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage (объяснение покрытия).

    Валидация цитат — часть контракта: если генератор (сегодня —
    детерминированный шаблон, завтра — LLM) вернёт выдуманный clause_id,
    узел обязан отдать INVALID_RESPONSE_SCHEMA. Ветка достижима и покрыта
    интеграционным тестом test_explain_coverage_catches_hallucinated_citation.
    """
    req = state["validated"]

    # Нормализуем Pydantic-модели в словари ОДИН раз (фикс TypeError)
    rules_as_dicts = [rule.model_dump() for rule in req.coverage_rules]

    # Генерация объяснения (сегодня — детерминированно, завтра — LLM)
    summary, clause_ids = _generate_explanation_summary(rules_as_dicts)

    # Валидация цитат: возвращает список проблем (пустой = ок)
    problems = _validate_citations(clause_ids, rules_as_dicts)
    if problems:
        return {
            "response": {
                "request_id": req.request_id,
                "error": {
                    "code": "INVALID_RESPONSE_SCHEMA",
                    "message": (
                        "Валидация цитат не пройдена: "
                        + "; ".join(problems)
                    ),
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