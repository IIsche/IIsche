"""Сборка графа LangGraph.

route_intent -> {recommend|explain|issue}_policy | error_handler.

Топология:

    START -> route_intent --(conditional)--> recommend_policy --> END
                                        ├──> explain_coverage  --> END
                                        ├──> issue_policy      --> END
                                        └──> error_handler     --> END
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agent.nodes.handlers import (
    error_handler,
    explain_coverage,
    issue_policy,
    recommend_policy,
)
from backend.agent.router import route_after_intent, route_intent
from backend.agent.state import AgentState, make_initial_state


def build_agent_graph():
    """Строит и компилирует граф агента (Agent API v1)."""
    builder = StateGraph(AgentState)

    # Узлы
    builder.add_node("route_intent", route_intent)
    builder.add_node("recommend_policy", recommend_policy)
    builder.add_node("explain_coverage", explain_coverage)
    builder.add_node("issue_policy", issue_policy)
    builder.add_node("error_handler", error_handler)

    # Вход
    builder.add_edge(START, "route_intent")

    # Роутинг после определения намерения
    builder.add_conditional_edges(
        "route_intent",
        route_after_intent,
        {
            "recommend_policy": "recommend_policy",
            "explain_coverage": "explain_coverage",
            "issue_policy": "issue_policy",
            "error_handler": "error_handler",
        },
    )

    # Все обработчики завершают граф
    for node in (
        "recommend_policy",
        "explain_coverage",
        "issue_policy",
        "error_handler",
    ):
        builder.add_edge(node, END)

    return builder.compile()


#: скомпилированный граф-синглтон для использования в сервисе/обработчиках
agent_graph = build_agent_graph()


def run_agent(payload: dict, endpoint: str | None = None) -> dict:
    """Синхронный вызов графа: JSON на вход -> контрактный JSON на выход."""
    initial = make_initial_state(payload, endpoint=endpoint)
    final_state = agent_graph.invoke(initial)
    return final_state.get("response") or {
        "request_id": payload.get("request_id"),
        "error": {
            "code": "INVALID_RESPONSE_SCHEMA",
            "message": "Граф не вернул response",
        },
    }


__all__ = ["build_agent_graph", "agent_graph", "run_agent"]
