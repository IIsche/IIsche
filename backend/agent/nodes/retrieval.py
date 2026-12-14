"""Узел retrieval: отбирает релевантные правила для explain_coverage.

Вынесен из ``handlers.explain_coverage`` в отдельный узел графа, чтобы поиск
по базе знаний был явным шагом конвейера (критерий Domain knowledge). Поиск
идёт по глобальному индексу, построенному при старте сервиса
(``retrieval.build_index``): правила из payload не передаются, поэтому
используются знания из базы, а не только пришедшие в запросе. Результат узел
кладёт в состояние (``retrieved_clause_ids`` и ``retrieved_rules``).
"""

from __future__ import annotations

import logging
from typing import Any

from backend.agent.retrieval import DEFAULT_LIMIT, retrieve_rules
from backend.agent.state import AgentState

logger = logging.getLogger(__name__)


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


def retrieval_node(state: AgentState) -> dict:
    """Узел retrieval: ищет правила по глобальному индексу (keyword RAG)."""
    try:
        req = state["validated"]
        query = _explain_query(req)
        # rules=None → поиск по глобальному индексу, построенному при старте.
        retrieved = retrieve_rules(query, rules=None, limit=DEFAULT_LIMIT)
        return {
            "retrieved_clause_ids": [rule["clause_id"] for rule in retrieved],
            "retrieved_rules": retrieved,
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        logger.warning("retrieval_node failed: %s", exc)
        return {"retrieved_clause_ids": [], "retrieved_rules": []}


__all__ = ["retrieval_node"]
