"""Узел retrieval: отбирает релевантные правила для explain_coverage.

Вынесен из ``handlers.explain_coverage`` в отдельный узел графа, чтобы поиск
по базе знаний был явным шагом конвейера (критерий Domain knowledge): узел
сам решает, что именно попадёт в промпт, и кладёт результат в состояние.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.agent.retrieval import retrieve_rules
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
    """Узел retrieval: отбирает релевантные правила для explain_coverage."""
    try:
        req = state["validated"]
        rules = [rule.model_dump() for rule in req.coverage_rules]
        query = _explain_query(req)
        retrieved = retrieve_rules(query, rules)
        return {
            "retrieved_clause_ids": [rule["clause_id"] for rule in retrieved],
            "retrieved_rules": retrieved,
        }
    except Exception as exc:  # noqa: BLE001 — «герметичность» узла
        logger.warning("retrieval_node failed: %s", exc)
        return {"retrieved_clause_ids": [], "retrieved_rules": []}


__all__ = ["retrieval_node"]
