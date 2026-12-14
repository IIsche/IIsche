"""Узел planner: решает, нужен ли retrieval перед explain_coverage.

Логика выбора:

* эвристика — если в запросе уже много правил (``_ENOUGH_RULES`` и больше),
  они покрывают товар, и retrieval пропускается без обращения к LLM
  (экономия токенов и времени);
* иначе решение принимает LLM: достаточно ли переданных правил для полного
  объяснения покрытия. Если LLM недоступна — консервативно выполняется
  retrieval.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from backend.agent import llm
from backend.agent.state import AgentState

#: сколько правил в payload считаем «достаточно полным», чтобы не звать LLM
_ENOUGH_RULES = 10

_PLANNER_PROMPT = (
    "Ты — планировщик агента микрострахования. Реши, нужно ли подтянуть "
    "правила из базы знаний (retrieval) перед объяснением покрытия. Если "
    "правила уже переданы в запросе — retrieval не нужен. Верни JSON с "
    "полем use_retrieval (bool) и короткой строкой reasoning."
)


class PlanDecision(BaseModel):
    """Решение планировщика о необходимости retrieval."""

    model_config = ConfigDict(extra="ignore")

    use_retrieval: bool
    reasoning: str = ""


def _plan_with_llm(model: Any, req: Any) -> PlanDecision | None:
    product = getattr(req, "product", None)
    insurance = getattr(req, "insurance_product", None)
    rules_count = len(getattr(req, "coverage_rules", None) or [])
    user_prompt = (
        f"Товар: {getattr(product, 'name', '-')}.\n"
        f"Страховой продукт: {getattr(insurance, 'name', '-')}.\n"
        f"Правил передано в запросе: {rules_count}.\n"
        "Достаточно ли этих правил для полного объяснения покрытия, "
        "или нужно подтянуть дополнительные из базы знаний? "
        "Верни use_retrieval=true, если правил мало или они не покрывают "
        "риски товара."
    )
    messages = [
        SystemMessage(content=_PLANNER_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    return llm.call_structured(model, PlanDecision, messages)


def planner(state: AgentState) -> dict:
    """LLM-планировщик: решает, нужен ли retrieval до explain_coverage."""
    req = state.get("validated")
    rules_count = len(getattr(req, "coverage_rules", None) or [])

    # Эвристика: если правил много, они точно покрывают запрос — LLM не нужна.
    if rules_count >= _ENOUGH_RULES:
        return {
            "plan_use_retrieval": False,
            "plan_reasoning": f"правил достаточно ({rules_count}), retrieval пропущен",
        }

    model = llm.get_chat_model()
    if model is None:
        return {
            "plan_use_retrieval": True,
            "plan_reasoning": "LLM недоступен: retrieval по умолчанию",
        }

    decision = _plan_with_llm(model, req)
    if decision is not None:
        return {
            "plan_use_retrieval": bool(decision.use_retrieval),
            "plan_reasoning": decision.reasoning,
        }
    return {
        "plan_use_retrieval": True,
        "plan_reasoning": "LLM не дал решение: retrieval по умолчанию",
    }


__all__ = ["PlanDecision", "planner"]
