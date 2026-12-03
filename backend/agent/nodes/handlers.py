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
    """Генерирует summary со строгим лимитом ``max_items`` и приоритизацией.

    Приоритет (при жёстком лимите ``len(summary) <= max_items``):

      1. exclusion — первыми, самые критичные для безопасности покупателя
         (пропуск исключения = клиент не узнает, что не покрывается).
      2. limit     — вторыми.
      3. coverage  — последними (меньше риск «сюрприза»).

    Каждое правило — отдельная строка-предложение с префиксом
    («Не покрывается:», «Ограничение:», «Покрытие:»).

    ВНИМАНИЕ (trade-off): если в ``coverage_rules`` больше ``max_items``
    правил типа ``exclusion``, часть исключений не попадёт в summary из-за
    жёсткого лимита контракта. В реальных данных rule_base.xlsx исключений
    ровно 6 при max_items=6 — все помещаются, но для limit/coverage места
    уже не остаётся. Если backend увеличит число исключений или снизит
    лимит — потребуется пересмотр приоритета на уровне контракта.

    Возвращает ``(summary, clause_ids)``, где ``clause_ids`` — ВСЕ
    переданные идентификаторы (для валидации на backend).
    """
    if max_items < 0:
        max_items = 0

    by_type: dict[str, list[dict[str, Any]]] = {
        "exclusion": [],
        "limit": [],
        "coverage": [],
    }
    clause_ids: list[str] = []

    for rule in coverage_rules:
        rule_type = rule.get("type", "coverage")
        by_type.setdefault(rule_type, []).append(rule)
        clause_ids.append(rule["clause_id"])

    summary: list[str] = []

    # 1. Исключения — первыми, в порядке поступления
    for rule in by_type["exclusion"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Не покрывается: {rule['text']}")

    # 2. Ограничения — следующие
    for rule in by_type["limit"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Ограничение: {rule['text']}")

    # 3. Покрытия — на оставшееся место
    for rule in by_type["coverage"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Покрытие: {rule['text']}")

    return summary, clause_ids


def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage (объяснение покрытия)."""
    req = state["validated"]

    # Нормализуем Pydantic-модели в словари ОДИН раз (фикс TypeError)
    rules_as_dicts = [rule.model_dump() for rule in req.coverage_rules]

    # Генерация объяснения (детерминированно; при замене на LLM — та же защита ниже)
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