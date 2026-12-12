"""Узлы-обработчики трёх операций Agent API v1.

Каждый узел получает AgentState с уже валидированным ``validated`` и
возвращает обновление состояния: контрактный ``response`` плюс служебные
поля (``llm_used``, ``retry_count``, ``messages``).

Агентность устроена так:

* Role — единый ``SYSTEM_PROMPT`` передаётся в каждый вызов LLM;
* Reasoning — LLM решает, какой продукт предложить и как объяснить условия;
* Action — LLM сама вызывает инструменты ``check_operation_id``,
  ``generate_policy_number``, ``save_policy`` (tool calling);
* Reflection — узел ``reflection`` проверяет цитаты и длину summary и
  возвращает граф на повторную генерацию (не больше двух попыток);
* Domain knowledge — ``retrieve_rules`` отбирает релевантные правила (RAG);
* Autonomy — агент не спрашивает подтверждений: сам выбирает инструменты,
  сам завершает цепочку.

Любая ошибка LLM не ломает контракт: узел уходит в детерминированную
ветку и всё равно возвращает валидный JSON. Все узлы обёрнуты в try/except,
поэтому граф «герметичен» — он всегда отдаёт ``response``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from pydantic import ValidationError

from backend.agent import llm
from backend.agent.schemas import (
    ExplanationDraft,
    IssuePolicyResponse,
    RecommendationDraft,
)
from backend.agent.state import AgentState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Роль агента и лимиты
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "Ты — экспертный ИИ-ассистент по микрострахованию. Твоя задача — "
    "подбирать полисы, объяснять условия простым языком (строго до 6 "
    "пунктов) и выпускать полисы, опираясь только на переданные правила. "
    "Ты не имеешь права выдумывать условия.\n\n"
    "Правила работы:\n"
    "1. Используй только clause_id из переданного списка правил; "
    "выдуманный пункт — грубая ошибка.\n"
    "2. Не считай суммы выплат и не обещай их: деньги считает "
    "детерминированный калькулятор backend, не ты.\n"
    "3. Пиши по-русски, коротко и без канцелярита.\n"
    "4. Возвращай только JSON по запрошенной схеме, без markdown."
)

MAX_SUMMARY_ITEMS = 6
#: сколько всего раз LLM генерирует ответ (первая попытка + один retry)
MAX_LLM_ATTEMPTS = 2
MAX_REASON_CHARS = 700
MAX_POLICY_MESSAGE_CHARS = 1000
RAG_LIMIT = 8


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


def _load_issued(conn: sqlite3.Connection, operation_id: str) -> dict[str, Any] | None:
    """Ранее сохранённый ответ по operation_id (идемпотентность)."""
    row = conn.execute(
        "SELECT response_json FROM issued_policies WHERE operation_id = ?",
        (operation_id,),
    ).fetchone()
    return json.loads(row[0]) if row else None


def _reserve_policy_number(conn: sqlite3.Connection) -> str:
    """Следующий номер полиса вида POL-2026-000123."""
    conn.execute("UPDATE policy_counter SET value = value + 1 WHERE id = 1")
    next_num = conn.execute("SELECT value FROM policy_counter WHERE id = 1").fetchone()[
        0
    ]
    year = datetime.now(timezone.utc).year
    return f"POL-{year}-{next_num:06d}"


def _store_issued(
    conn: sqlite3.Connection, operation_id: str, response: dict[str, Any]
) -> bool:
    """Сохраняет ответ; False, если операция уже была сохранена."""
    try:
        conn.execute(
            "INSERT INTO issued_policies (operation_id, response_json) VALUES (?, ?)",
            (operation_id, json.dumps(response, ensure_ascii=False)),
        )
    except sqlite3.IntegrityError:
        return False
    return True


def _issue_response(req: Any, policy_number: str) -> dict[str, Any]:
    """Контрактный ответ об успешном выпуске полиса."""
    return {
        "request_id": req.request_id,
        "operation_id": req.operation_id,
        "result": {
            "status": "issued",
            "policy_number": policy_number,
            "issued_at": datetime.now(timezone.utc).isoformat(),
        },
    }


# ---------------------------------------------------------------------------
# Inference tools (Action): вызываются агентом через tool calling
# ---------------------------------------------------------------------------


@tool
def check_operation_id(operation_id: str) -> dict[str, Any] | None:
    """Вернуть ранее выпущенный полис по operation_id или None."""
    with _db() as conn:
        return _load_issued(conn, operation_id)


@tool
def generate_policy_number() -> str:
    """Сгенерировать следующий номер полиса вида POL-2026-000123."""
    with _db() as conn:
        return _reserve_policy_number(conn)


@tool
def save_policy(operation_id: str, response_json: str) -> dict[str, Any]:
    """Сохранить выпущенный полис по operation_id (идемпотентно).

    response_json — контрактный ответ IssuePolicyResponse в виде строки.
    Невалидный JSON или несоответствие схеме возвращаются как ошибка,
    чтобы модель могла исправить аргументы и повторить вызов.
    """
    try:
        payload = json.loads(response_json)
    except json.JSONDecodeError as exc:
        return {"saved": False, "error": f"invalid_json: {exc}"}
    try:
        IssuePolicyResponse.model_validate(payload)
    except ValidationError as exc:
        return {"saved": False, "error": f"invalid_schema: {exc.error_count()}"}

    with _db() as conn:
        existing = _load_issued(conn, operation_id)
        if existing is not None:
            return {"saved": True, "duplicate": True, "response": existing}
        saved = _store_issued(conn, operation_id, payload)
        if not saved:
            duplicate = _load_issued(conn, operation_id)
            return {"saved": True, "duplicate": True, "response": duplicate}
    return {"saved": True, "duplicate": False}


TOOLS = [check_operation_id, generate_policy_number, save_policy]


# ---------------------------------------------------------------------------
# Domain knowledge (RAG): поиск релевантных правил по ключевым словам
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[0-9a-zA-Zа-яё]+")

_STOPWORDS = frozenset(
    {
        "для",
        "что",
        "это",
        "как",
        "или",
        "при",
        "без",
        "все",
        "его",
        "она",
        "они",
        "так",
        "там",
        "где",
    }
)


def _tokens(text: str) -> set[str]:
    """Нормализованные слова: нижний регистр, длина > 2, без стоп-слов."""
    words = _WORD_RE.findall(text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def retrieve_rules(
    query: str, rules: list[dict[str, Any]], limit: int = RAG_LIMIT
) -> list[dict[str, Any]]:
    """Отбирает релевантные правилу запроса правила (keyword RAG).

    Скоринг — пересечение слов запроса и правила; при равенстве сохраняется
    исходный порядок правил, поэтому результат детерминирован. Если ни одно
    правило не совпало, возвращаются первые ``limit`` правил: промпт не
    должен остаться пустым.
    """
    if limit <= 0 or not rules:
        return []
    query_tokens = _tokens(query)
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for index, rule in enumerate(rules):
        text = " ".join(
            str(rule.get(field, ""))
            for field in ("text", "risk_code", "type", "clause_id")
        )
        overlap = len(query_tokens & _tokens(text))
        scored.append((overlap, index, rule))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [rule for _, _, rule in scored[:limit]]


# ---------------------------------------------------------------------------
# explain_coverage: валидация цитат и детерминированная генерация summary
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
    max_items: int = MAX_SUMMARY_ITEMS,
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
# LLM-ветки узлов
# ---------------------------------------------------------------------------


def _model_for_state(state: AgentState) -> Any | None:
    """Модель для узла; None, если LLM не сконфигурирован."""
    return llm.get_chat_model()


def _explain_query(req: Any) -> str:
    """Текстовый запрос для RAG: товар, категория и продукт страхования."""
    product = getattr(req, "product", None)
    insurance = getattr(req, "insurance_product", None)
    parts = [
        getattr(product, "name", ""),
        getattr(product, "category", "") or "",
        getattr(insurance, "name", ""),
    ]
    return " ".join(part for part in parts if part)


def _rules_digest(rules: list[dict[str, Any]]) -> str:
    """Компактный список правил для промпта: id, тип, текст."""
    lines = []
    for rule in rules:
        lines.append(
            f"- {rule.get('clause_id')}: "
            f"{rule.get('type', 'coverage')} | "
            f"{rule.get('text', '')} | "
            f"risk_code={rule.get('risk_code') or '-'} | "
            f"payout={rule.get('payout_percent')}"
        )
    return "\n".join(lines)


def _explain_with_llm(
    model: Any,
    req: Any,
    rules: list[dict[str, Any]],
    reflection_error: str | None,
) -> ExplanationDraft | None:
    """LLM-объяснение: не больше MAX_SUMMARY_ITEMS пунктов, только свои id."""
    user_prompt = (
        f"Товар: {req.product.name} ({req.product.category or 'без категории'}).\n"
        f"Страховой продукт: {req.insurance_product.name}, "
        f"версия условий {req.insurance_product.terms_version or '-'}.\n"
        f"Правила полиса (используй только эти clause_id):\n"
        f"{_rules_digest(rules)}\n\n"
        f"Сформируй explanation: summary (до {MAX_SUMMARY_ITEMS} пунктов "
        f"простым языком) и clause_ids (все правила, на которые опираешься)."
    )
    if reflection_error:
        user_prompt += (
            f"\n\nПредыдущая попытка отклонена самопроверкой: "
            f"{reflection_error}. Исправь ответ."
        )
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    return llm.call_structured(model, ExplanationDraft, messages)


def _recommend_with_llm(model: Any, req: Any) -> RecommendationDraft | None:
    """LLM-рекомендация: выбор продукта и объяснение выбора."""
    items = "; ".join(
        f"{item.name} ({item.category}), риски: "
        f"{', '.join(item.risk_factors) or 'не указаны'}"
        for item in req.items
    )
    products = "; ".join(
        f"{product.id} — {product.name}, категории: "
        f"{', '.join(product.applicable_categories) or 'любые'}"
        for product in req.available_insurance_products
    )
    user_prompt = (
        f"Товары корзины: {items}.\n"
        f"Доступные продукты: {products}.\n\n"
        "Выбери один продукт из списка и объясни выбор в 1–2 предложениях. "
        "insurance_product_id обязан совпадать с id из списка. "
        "Если ни один продукт не подходит, верни applicable=false и пустой id."
    )
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    return llm.call_structured(model, RecommendationDraft, messages)


def _issue_with_tools(req: Any, state: AgentState) -> Any | None:
    """Даёт LLM самой решить, как выпускать полис (tool calling).

    Модель сама выбирает порядок: проверить operation_id на повтор,
    сгенерировать номер, сохранить полис. Результат инструментов — факт
    в SQLite; контрактный ответ всё равно собирается из БД, поэтому
    галлюцинация модели не может подменить номер или дату.
    """
    model = _model_for_state(state)
    if model is None:
        return None
    user_prompt = (
        f"operation_id: {req.operation_id}\n"
        f"request_id: {req.request_id}\n"
        f"оффер: {req.offer.model_dump_json()}\n"
        f"застрахованный товар: {req.insured_item.model_dump_json()}\n"
        f"клиент: {req.customer.model_dump_json()}\n\n"
        "Выпусти полис: сначала проверь check_operation_id (повторный "
        "запрос не должен создавать второй полис), затем при необходимости "
        "generate_policy_number и save_policy с контрактным JSON ответа. "
        "Ответь коротко, что сделано."
    )
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    return llm.run_tool_loop(model, TOOLS, messages)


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


def _node_output(
    response: dict[str, Any],
    *,
    llm_used: bool,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Обновление состояния: контрактный ответ + сообщение в историю."""
    delta: dict[str, Any] = {
        "response": response,
        "llm_used": llm_used,
        "messages": [
            AIMessage(
                content=json.dumps(response, ensure_ascii=False)[
                    :MAX_POLICY_MESSAGE_CHARS
                ]
            )
        ],
    }
    if extra:
        delta.update(extra)
    return delta


# ---------------------------------------------------------------------------
# Узлы-обработчики
# ---------------------------------------------------------------------------

def explain_coverage(state: AgentState) -> dict:
    """Узел POST /v1/explain-coverage: объяснение условий полиса."""
    try:
        req = state["validated"]
        rules_as_dicts = [rule.model_dump() for rule in req.coverage_rules]
        retrieved = retrieve_rules(_explain_query(req), rules_as_dicts)
        retrieved_ids = [rule["clause_id"] for rule in retrieved]

        model = _model_for_state(state)
        draft = None
        if model is not None:
            draft = _explain_with_llm(
                model, req, retrieved, state.get("reflection_error")
            )

        used_llm = draft is not None
        llm_failed = False
        if draft is not None:
            problems = _validate_citations(draft.clause_ids, rules_as_dicts)
            attempts = int(state.get("retry_count") or 0)
            if problems and attempts + 1 < MAX_LLM_ATTEMPTS:
                return {
                    "response": None,
                    "llm_used": True,
                    "retry_count": attempts + 1,
                    "reflection_error": "; ".join(problems),
                    "retrieved_clause_ids": retrieved_ids,
                }
            if problems:
                draft = None
                used_llm = False
                llm_failed = True
                logger.warning(
                    "LLM failed after %d attempts, using deterministic fallback",
                    attempts + 1,
                )
        elif model is not None:
            # LLM доступна, но валидный черновик не получен — уходим в фолбэк.
            llm_failed = True
            logger.warning(
                "explain_coverage: no valid LLM draft, deterministic fallback"
            )

        if draft is not None:
            summary = draft.summary[:MAX_SUMMARY_ITEMS]
            clause_ids = list(draft.clause_ids)
        else:
            summary, clause_ids = _generate_explanation_summary(rules_as_dicts)

        problems = _validate_citations(clause_ids, rules_as_dicts)
        if problems:
            return {
                "response": {
                    "request_id": req.request_id,
                    "error": {
                        "code": "INVALID_RESPONSE_SCHEMA",
                        "message": "Валидация цитат не пройдена: " + "; ".join(problems),
                    },
                },
                "llm_used": used_llm,
                "retrieved_clause_ids": retrieved_ids,
                "llm_failed": llm_failed,
            }

        response = {
            "request_id": req.request_id,
            "explanation": {"summary": summary, "clause_ids": clause_ids},
        }
        return _node_output(
            response,
            llm_used=used_llm,
            extra={"retrieved_clause_ids": retrieved_ids, "llm_failed": llm_failed},
        )
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "explain_coverage")


def recommend_policy(state: AgentState) -> dict:
    """Узел POST /v1/recommend-policy: подбор страхового продукта."""
    try:
        req = state["validated"]
        model = _model_for_state(state)
        draft = _recommend_with_llm(model, req) if model is not None else None

        if draft is not None and _draft_is_valid(draft, req):
            response = {
                "request_id": req.request_id,
                "recommendation": {
                    "insurance_product_id": draft.insurance_product_id,
                    "reason": draft.reason.strip(),
                    "applicable": bool(draft.applicable),
                },
            }
            return _node_output(response, llm_used=True)

        llm_failed = model is not None
        if llm_failed:
            logger.warning(
                "recommend_policy: LLM draft rejected, deterministic fallback"
            )
        return _node_output(
            _recommend_deterministic(req),
            llm_used=False,
            extra={"llm_failed": llm_failed},
        )
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "recommend_policy")


def _draft_is_valid(draft: RecommendationDraft, req: Any) -> bool:
    """Проверка черновика рекомендации перед отдачей в контракт."""
    known = {product.id for product in req.available_insurance_products}
    if draft.applicable and draft.insurance_product_id not in known:
        return False
    if not draft.applicable and draft.insurance_product_id:
        return False
    reason = draft.reason.strip()
    return bool(reason) and len(reason) <= MAX_REASON_CHARS


def _recommend_deterministic(req: Any) -> dict[str, Any]:
    """Детерминированный подбор по категориям — фолбэк без LLM."""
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
            "request_id": req.request_id,
            "recommendation": {
                "insurance_product_id": "",
                "reason": reason,
                "applicable": False,
            },
        }

    risk_str = ", ".join(item_risks) if item_risks else "не указаны"
    reason = (
        f"Товары ({', '.join(item_names)}) относятся к категориям "
        f"{', '.join(sorted(item_categories))}; продукт «{chosen.name}» "
        f"применим к этим категориям и покрывает риски: {risk_str}."
    )
    return {
        "request_id": req.request_id,
        "recommendation": {
            "insurance_product_id": chosen.id,
            "reason": reason,
            "applicable": True,
        },
    }


def issue_policy(state: AgentState) -> dict:
    """Узел POST /v1/issue-policy: выпуск полиса с идемпотентностью."""
    try:
        req = state["validated"]
        trace = _issue_with_tools(req, state)

        with _db() as conn:
            existing = _load_issued(conn, req.operation_id)
            if existing is not None:
                return _node_output(existing, llm_used=trace is not None)

            response = _issue_response(req, _reserve_policy_number(conn))
            if not _store_issued(conn, req.operation_id, response):
                existing = _load_issued(conn, req.operation_id)
                if existing is not None:
                    return _node_output(existing, llm_used=trace is not None)
        return _node_output(response, llm_used=trace is not None)

    except sqlite3.Error as exc:
        return {
            "response": {
                "request_id": state.get("request_id"),
                "operation_id": (state.get("validated").operation_id
                                 if state.get("validated") else None),
                "result": {
                    "status": "failed",
                    "error_code": "POLICY_ISSUANCE_FAILED",
                    "message": f"Ошибка сохранения полиса: {exc}",
                },
            },
            "llm_used": False,
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        return _internal_error(state, exc, "issue_policy")


def reflection(state: AgentState) -> dict:
    """Самопроверка ответа перед выдачей: цитаты и лимит пунктов.

    Проверяет, что все clause_id существуют в переданных правилах и что
    summary не длиннее MAX_SUMMARY_ITEMS. Если ответ породила LLM, граф
    возвращается к генерации (не больше MAX_LLM_ATTEMPTS попыток);
    если проверка не прошла у шаблонного ответа — отдаётся контрактная
    ошибка INVALID_RESPONSE_SCHEMA.
    """
    response = state.get("response") or {}
    if not response or response.get("error"):
        return {}
    if state.get("intent") != "explain_coverage":
        return {}

    explanation = response.get("explanation") or {}
    req = state.get("validated")
    rules = [rule.model_dump() for rule in req.coverage_rules] if req else []
    problems = _validate_citations(explanation.get("clause_ids") or [], rules)
    if len(explanation.get("summary") or []) > MAX_SUMMARY_ITEMS:
        problems.append("summary_too_long")
    if not problems:
        return {"reflection_error": None}

    attempts = int(state.get("retry_count") or 0)
    if state.get("llm_used") and attempts + 1 < MAX_LLM_ATTEMPTS:
        return {
            "response": None,
            "retry_count": attempts + 1,
            "reflection_error": "; ".join(problems),
        }

    return {
        "response": {
            "request_id": response.get("request_id") or state.get("request_id"),
            "error": {
                "code": "INVALID_RESPONSE_SCHEMA",
                "message": "Самопроверка не пройдена: " + "; ".join(problems),
            },
        }
    }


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
    "SYSTEM_PROMPT",
    "TOOLS",
    "check_operation_id",
    "generate_policy_number",
    "save_policy",
    "retrieve_rules",
    "recommend_policy",
    "explain_coverage",
    "issue_policy",
    "reflection",
    "error_handler",
]