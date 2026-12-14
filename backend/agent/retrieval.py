"""Keyword-RAG: обратный индекс правил и отбор релевантных пунктов.

Модуль держит глобальный индекс ``token -> {clause_id}``, который строится
один раз при старте сервиса (``build_index``) из базовой базы правил. Поиск
без явного списка правил идёт по этому индексу; поиск со списком — прежний
keyword-скоринг (обратная совместимость с ``handlers.retrieve_rules``).

ChromaDB/FAISS не используются намеренно: 14 правил ищутся по ключевым словам
быстрее, чем строится векторный индекс, а интерфейс ``retrieve_rules``
позволяет подменить реализацию без изменения узлов графа.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: сколько правил возвращать по умолчанию
DEFAULT_LIMIT = 8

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

#: token -> множество clause_id
_INDEX: dict[str, set[str]] = {}
#: clause_id -> правило
_INDEX_RULES: dict[str, dict[str, Any]] = {}

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _tokens(text: str) -> set[str]:
    """Нормализованные слова: нижний регистр, длина > 2, без стоп-слов."""
    words = _WORD_RE.findall(text.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _rule_text(rule: dict[str, Any]) -> str:
    """Текст правила для токенизации: поля text, risk_code, type, clause_id."""
    return " ".join(
        str(rule.get(field, ""))
        for field in ("text", "risk_code", "type", "clause_id")
    )


def build_index(rules: list[dict[str, Any]]) -> None:
    """Строит обратный индекс ``token -> {clause_id}`` из списка правил.

    Полностью заменяет предыдущий индекс. Правила без ``clause_id``
    пропускаются.
    """
    global _INDEX, _INDEX_RULES
    index: dict[str, set[str]] = {}
    rules_by_id: dict[str, dict[str, Any]] = {}
    for rule in rules:
        clause_id = rule.get("clause_id")
        if not clause_id:
            continue
        rules_by_id[clause_id] = rule
        for token in _tokens(_rule_text(rule)):
            index.setdefault(token, set()).add(clause_id)
    _INDEX = index
    _INDEX_RULES = rules_by_id


def get_index() -> dict[str, set[str]]:
    """Текущий обратный индекс (для тестов и отладки)."""
    return _INDEX


def reset_index() -> None:
    """Очищает глобальный индекс (изоляция тестов)."""
    global _INDEX, _INDEX_RULES
    _INDEX = {}
    _INDEX_RULES = {}


def _retrieve_from_index(query: str, limit: int) -> list[dict[str, Any]]:
    """Отбор по глобальному индексу: голосование по совпавшим токенам."""
    scores: dict[str, int] = {}
    for token in _tokens(query):
        for clause_id in _INDEX.get(token, ()):
            scores[clause_id] = scores.get(clause_id, 0) + 1
    if not scores:
        return []
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    result: list[dict[str, Any]] = []
    for clause_id, _ in ordered[:limit]:
        rule = _INDEX_RULES.get(clause_id)
        if rule is not None:
            result.append(rule)
    return result


def retrieve_rules(
    query: str,
    rules: list[dict[str, Any]] | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Отбирает релевантные запросу правила (keyword RAG).

    Если ``rules`` заданы — скоринг по пересечению токенов запроса и правила;
    при равенстве сохраняется исходный порядок правил (детерминизм). Если
    ``rules is None`` — поиск идёт по глобальному индексу, построенному
    ``build_index``. Если ни одно правило не совпало, для явного списка
    возвращаются первые ``limit`` правил: промпт не должен остаться пустым.
    """
    if limit <= 0:
        return []
    if rules is None:
        return _retrieve_from_index(query, limit)
    if not rules:
        return []
    query_tokens = _tokens(query)
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for index, rule in enumerate(rules):
        overlap = len(query_tokens & _tokens(_rule_text(rule)))
        scored.append((overlap, index, rule))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [rule for _, _, rule in scored[:limit]]


def _load_shop_seed() -> list[dict[str, Any]]:
    """Правила из seed магазина (14 пунктов) или [] при недоступности."""
    try:
        from backend.shop.seed import COVERAGE_RULES_SEED
    except Exception as exc:  # noqa: BLE001 — агент может работать без магазина
        logger.debug("COVERAGE_RULES_SEED недоступен: %s", exc)
        return []
    rules: list[dict[str, Any]] = []
    for row in COVERAGE_RULES_SEED:
        rid, clause_id, text, rtype, risk, pct, max_pay, citation = row
        rules.append(
            {
                "id": rid,
                "clause_id": clause_id,
                "text": text,
                "type": rtype,
                "risk_code": risk,
                "payout_percent": pct,
                "max_payout": max_pay,
                "citation": citation,
            }
        )
    return rules


def _load_json_rules() -> list[dict[str, Any]]:
    """Резервный источник правил: ``data/coverage_rules.json``."""
    path = _REPO_ROOT / "data" / "coverage_rules.json"
    if not path.exists():
        logger.warning("файл правил не найден: %s", path)
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("не удалось прочитать %s: %s", path, exc)
        return []
    return [
        rule
        for rule in data
        if isinstance(rule, dict) and rule.get("clause_id")
    ]


def load_default_rules() -> list[dict[str, Any]]:
    """Правила по умолчанию для индекса: seed магазина или JSON-файл."""
    rules = _load_shop_seed()
    if rules:
        return rules
    return _load_json_rules()


__all__ = [
    "DEFAULT_LIMIT",
    "build_index",
    "get_index",
    "load_default_rules",
    "reset_index",
    "retrieve_rules",
]
