"""Сборка графа LangGraph (Agent API v1).

Топология:

    START -> route_intent --(conditional)--> recommend_policy --> END
                                        ├──> planner --(plan)--> retrieval
                                        │        └─────────────> explain_coverage
                                        │                              │
                                        │                              v
                                        │        reflection --(retry)--> explain_coverage
                                        ├──> issue_policy      --> END
                                        ├──> value_narrative   --> END
                                        ├──> policy_receipt    --> END
                                        ├──> claim_assist      --> END
                                        ├──> explain_denial    --> END
                                        └──> error_handler     --> END

Краткосрочная память — ``MemorySaver``: состояние потока (thread_id)
сохраняется между вызовами, история сообщений накапливается. Долгосрочная
память — SQLite с выпущенными полисами (идемпотентность по operation_id).
"""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from backend.agent.nodes.claim_assist import claim_assist
from backend.agent.nodes.explain_denial import explain_denial
from backend.agent.nodes.handlers import (
    error_handler,
    explain_coverage,
    issue_policy,
    recommend_policy,
    reflection,
)
from backend.agent.nodes.planner import planner
from backend.agent.nodes.policy_receipt import policy_receipt
from backend.agent.nodes.retrieval import retrieval_node
from backend.agent.nodes.value_narrative import value_narrative
from backend.agent.router import (
    route_after_intent,
    route_after_planner,
    route_after_reflection,
    route_intent,
)
from backend.agent.state import AgentState, make_initial_state


def build_agent_graph(checkpointer: Any | None = None) -> Any:
    """Строит и компилирует граф агента (Agent API v1).

    Без явного checkpointer используется MemorySaver: у каждого потока
    (thread_id) своя история. Для тестов можно передать свой saver.
    """
    builder = StateGraph(AgentState)

    builder.add_node("route_intent", route_intent)
    builder.add_node("planner", planner)
    builder.add_node("retrieval", retrieval_node)
    builder.add_node("recommend_policy", recommend_policy)
    builder.add_node("explain_coverage", explain_coverage)
    builder.add_node("issue_policy", issue_policy)
    builder.add_node("value_narrative", value_narrative)
    builder.add_node("policy_receipt", policy_receipt)
    builder.add_node("claim_assist", claim_assist)
    builder.add_node("explain_denial", explain_denial)
    builder.add_node("reflection", reflection)
    builder.add_node("error_handler", error_handler)

    builder.add_edge(START, "route_intent")

    builder.add_conditional_edges(
        "route_intent",
        route_after_intent,
        {
            "recommend_policy": "recommend_policy",
            "planner": "planner",
            "issue_policy": "issue_policy",
            "value_narrative": "value_narrative",
            "policy_receipt": "policy_receipt",
            "claim_assist": "claim_assist",
            "explain_denial": "explain_denial",
            "error_handler": "error_handler",
        },
    )

    # Planner решает, нужен ли retrieval перед объяснением покрытия.
    builder.add_conditional_edges(
        "planner",
        route_after_planner,
        {
            "retrieval": "retrieval",
            "explain_coverage": "explain_coverage",
        },
    )

    builder.add_edge("recommend_policy", END)
    builder.add_edge("issue_policy", END)
    builder.add_edge("value_narrative", END)
    builder.add_edge("policy_receipt", END)
    builder.add_edge("claim_assist", END)
    builder.add_edge("explain_denial", END)
    builder.add_edge("error_handler", END)

    builder.add_edge("retrieval", "explain_coverage")

    # Reflection: самопроверка объяснения и, при провале, повтор генерации.
    builder.add_edge("explain_coverage", "reflection")
    builder.add_conditional_edges(
        "reflection",
        route_after_reflection,
        {"explain_coverage": "explain_coverage", "end": END},
    )

    return builder.compile(checkpointer=checkpointer or MemorySaver())


#: скомпилированный граф-синглтон для использования в сервисе/обработчиках
agent_graph = build_agent_graph()


def run_agent(
    payload: dict,
    endpoint: str | None = None,
    thread_id: str | None = None,
) -> dict:
    """Синхронный вызов графа: JSON на вход -> контрактный JSON на выход.

    ``thread_id`` задаёт поток памяти. По умолчанию это request_id, поэтому
    повторные вызовы в рамках одного запроса видят историю сообщений.
    """
    initial = make_initial_state(payload, endpoint=endpoint)
    thread = thread_id or initial.get("request_id") or uuid.uuid4().hex
    config = {"configurable": {"thread_id": str(thread)}}
    final_state = agent_graph.invoke(initial, config=config)
    return final_state.get("response") or {
        "request_id": payload.get("request_id"),
        "error": {"code": "INVALID_RESPONSE_SCHEMA", "message": "Граф не вернул response"},
    }


__all__ = ["agent_graph", "build_agent_graph", "run_agent"]
