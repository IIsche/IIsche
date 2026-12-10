"""Узлы-обработчики трёх операций Agent API v1.

Каждый узел получает AgentState с уже валидированным `validated` и
возвращает dict с полем `response` — итоговый JSON по контракту.

Все узлы-обработчики обёрнуты в try/except: при любой неожиданной ошибке
возвращается контрактный JSON с INTERNAL_ERROR, а не исключение.
Это гарантирует «герметичность» графа — он всегда отдаёт response.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from backend.agent.state import AgentState


# ---------------------------------------------------------------------------
# SQLite для идемпотентности issue_policy
# ---------------------------------------------------------------------------


@contextmanager
def _db() -> Generator[sqlite3.Connection]:
    """Соединение с SQLite + инициализация таблиц + коммит.

    Путь читается из env-переменной AGENT_DB_PATH при каждом вызове —
    это позволяет тестам подменять БД через monkeypatch.setenv.
    """
    path = os.environ.get("AGENT_DB_PATH", "agent.sqlite")
    conn = sqlite3.connect(path, timeout=5.0)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS issued_policies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_id TEXT UNIQUE NOT NULL,
                response_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS policy_counter (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                value INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute("INSERT OR IGNORE INTO policy_counter (id, value) VALUES (1, 0)")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# explain_coverage: валидация цитат и генерация summary
# ---------------------------------------------------------------------------


def _validate_citations(
    clause_ids: list[str],
    coverage_rules: list[dict[str, Any]],
) -> list[str]:
    """Валидация цитат по контракту Agent API v1 (Операция 2).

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
    """Генерирует summary со строгим лимитом max_items и приоритизацией.

    Приоритет: exclusion -> limit -> coverage. Жёсткий лимит
    ``len(summary) <= max_items``. Каждое правило — отдельная строка.

    Возвращает (summary, clause_ids), где clause_ids — ВСЕ переданные
    идентификаторы (для валидации на backend).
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

    for rule in by_type["exclusion"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Не покрывается: {rule['text']}")

    for rule in by_type["limit"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Ограничение: {rule['text']}")

    for rule in by_type["coverage"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Покрытие: {rule['text']}")

    return summary, clause_ids


# ---------------------------------------------------------------------------
# Хелпер: контрактная ошибка из исключения
# ---------------------------------------------------------------------------


def _internal_error(state: AgentState, exc: Exception, where: str) -> dict:
    """Собирает контрактный ответ-ошибку для try/except в узлах."""
    return {
        "response": {
            "request_id": state.get("request_id"),
            "error": {
                "code": "INTERNAL_ERROR",
                "message": f"{where}: {type(exc).__name__}: {exc}",
            },
        }
    }


# ---------------------------------------------------------------------------
# Узлы-обработчики
# ---------------------------------------------------------------------------


def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage (объяснение покрытия)."""
    try:
        req = state["validated"]
        rules_as_dicts = [rule.model_dump() for rule in req.coverage_rules]
        summary, clause_ids = _generate_explanation_summary(rules_as_dicts)

        problems = _validate_citations(clause_ids, rules_as_dicts)
        if problems:
            return {
                "response": {
                    "request_id": req.request_id,
                    "error": {
                        "code": "INVALID_RESPONSE_SCHEMA",
                        "message": "Валидация цитат не пройдена: "
                        + "; ".join(problems),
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
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "explain_coverage")


def recommend_policy(state: AgentState) -> dict:
    """Узел POST /v1/recommend-policy (детерминированный подбор продукта)."""
    try:
        req = state["validated"]

        item_categories = {item.category for item in req.items}
        item_risks = sorted({risk for item in req.items for risk in item.risk_factors})
        item_names = [item.name for item in req.items]

        chosen = None
        for product in req.available_insurance_products:
            if item_categories & set(product.applicable_categories):
                chosen = product
                break

        if chosen is None:
            reason = (
                f"Для товаров ({', '.join(item_names)}) нет подходящего страхового "
                f"продукта: ни один из доступных продуктов не покрывает категории "
                f"{', '.join(sorted(item_categories))}."
            )
            return {
                "response": {
                    "request_id": req.request_id,
                    "recommendation": {
                        "insurance_product_id": "",
                        "reason": reason,
                        "applicable": False,
                    },
                }
            }

        risk_str = ", ".join(item_risks) if item_risks else "не указаны"
        reason = (
            f"Товары ({', '.join(item_names)}) относятся к категориям "
            f"{', '.join(sorted(item_categories))}; продукт «{chosen.name}» "
            f"применим к этим категориям и покрывает риски: {risk_str}."
        )

        return {
            "response": {
                "request_id": req.request_id,
                "recommendation": {
                    "insurance_product_id": chosen.id,
                    "reason": reason,
                    "applicable": True,
                },
            }
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "recommend_policy")


def issue_policy(state: AgentState) -> dict:
    """Узел POST /v1/issue-policy (выпуск полиса с идемпотентностью)."""
    try:
        req = state["validated"]

        with _db() as conn:
            row = conn.execute(
                "SELECT response_json FROM issued_policies WHERE operation_id = ?",
                (req.operation_id,),
            ).fetchone()
            if row:
                return {"response": json.loads(row[0])}

            conn.execute("UPDATE policy_counter SET value = value + 1 WHERE id = 1")
            next_num = conn.execute(
                "SELECT value FROM policy_counter WHERE id = 1"
            ).fetchone()[0]

            year = datetime.now(timezone.utc).year
            policy_number = f"POL-{year}-{next_num:06d}"
            issued_at = datetime.now(timezone.utc).isoformat()

            response = {
                "request_id": req.request_id,
                "operation_id": req.operation_id,
                "result": {
                    "status": "issued",
                    "policy_number": policy_number,
                    "issued_at": issued_at,
                },
            }

            try:
                conn.execute(
                    "INSERT INTO issued_policies (operation_id, response_json) "
                    "VALUES (?, ?)",
                    (
                        req.operation_id,
                        json.dumps(response, ensure_ascii=False),
                    ),
                )
            except sqlite3.IntegrityError:
                # Гонка: другой запрос успел первым — читаем его ответ
                row = conn.execute(
                    "SELECT response_json FROM issued_policies WHERE operation_id = ?",
                    (req.operation_id,),
                ).fetchone()
                return {"response": json.loads(row[0])}

            return {"response": response}

    except sqlite3.Error as exc:
        # Ошибка БД — честный failed (не 500)
        return {
            "response": {
                "request_id": state.get("request_id"),
                "operation_id": (
                    state.get("validated").operation_id
                    if state.get("validated")
                    else None
                ),
                "result": {
                    "status": "failed",
                    "error_code": "POLICY_ISSUANCE_FAILED",
                    "message": f"Ошибка сохранения полиса: {exc}",
                },
            }
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "issue_policy")


def error_handler(state: AgentState) -> dict:
    """Служебный узел: конвертирует validation_error в контрактный ответ.

    Защитный узел — сам по себе не содержит рискованных операций,
    поэтому без try/except.
    """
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
