"""Pydantic-схемы для валидации входящих/исходящих JSON по контракту.

Эталон: docs/agent-contract.md (Agent API v1).
Схемы построены строго по примерам запросов/ответов контракта;
неизвестные поля допускаются (extra="ignore"), чтобы не ломать
совместимость при расширении контракта backend'ом.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Общие типы
# ---------------------------------------------------------------------------

class Intent(str, Enum):
    """Маршрут агента — соответствует трём эндпоинтам Agent API v1."""

    RECOMMEND_POLICY = "recommend_policy"
    EXPLAIN_COVERAGE = "explain_coverage"
    ISSUE_POLICY = "issue_policy"


class ErrorBody(BaseModel):
    """Структурированная ошибка (см. раздел «Общие требования к ответам»)."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(description="Код ошибки, напр. INVALID_PRODUCT_CONTEXT")
    message: str


# ---------------------------------------------------------------------------
# Операция 1. POST /v1/recommend-policy
# ---------------------------------------------------------------------------

class CustomerContext(BaseModel):
    model_config = ConfigDict(extra="allow")  # произвольный контекст из бэкенда

    test_scenario: Optional[str] = None


class ProductItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: str
    name: str
    category: str
    price: int = Field(ge=0, description="Цена в рублях, целое число (см. data-model.md)")
    attributes: dict[str, Any] = Field(default_factory=dict)
    risk_factors: list[str] = Field(default_factory=list)


class InsuranceProductBrief(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    applicable_categories: list[str] = Field(default_factory=list)


class RecommendPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    cart_id: Optional[str] = None
    customer_context: CustomerContext = Field(default_factory=CustomerContext)
    items: list[ProductItem] = Field(min_length=1)
    available_insurance_products: list[InsuranceProductBrief] = Field(default_factory=list)


class Recommendation(BaseModel):
    insurance_product_id: str
    reason: str
    applicable: bool


class RecommendPolicyResponse(BaseModel):
    request_id: str
    recommendation: Optional[Recommendation] = None
    error: Optional[ErrorBody] = None


# ---------------------------------------------------------------------------
# Операция 2. POST /v1/explain-coverage
# ---------------------------------------------------------------------------

class ProductRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    category: Optional[str] = None
    price: Optional[int] = Field(default=None, ge=0, description="Цена в рублях, целое число")


class InsuranceProductRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    terms_version: Optional[str] = None


class CoverageRule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    clause_id: str
    type: Literal["coverage", "limit", "exclusion"]
    text: str
    risk_code: Optional[str] = None
    payout_percent: Optional[int] = Field(default=None, ge=0, le=100)


class ExplainCoverageRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    product: ProductRef
    insurance_product: InsuranceProductRef
    coverage_rules: list[CoverageRule] = Field(min_length=1)


class Explanation(BaseModel):
    summary: list[str]
    clause_ids: list[str]


class ExplainCoverageResponse(BaseModel):
    request_id: str
    explanation: Optional[Explanation] = None
    error: Optional[ErrorBody] = None


# ---------------------------------------------------------------------------
# Операция 3. POST /v1/issue-policy
# ---------------------------------------------------------------------------

class Offer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    insurance_product_id: str
    premium: int = Field(ge=0, description="Премия в рублях, целое число")
    coverage_amount: int = Field(ge=0, description="Страховая сумма в рублях, целое число")
    coverage_period_days: int = Field(gt=0)
    terms_version: str


class InsuredItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: str
    name: str
    price: int = Field(ge=0, description="Цена в рублях, целое число")


class Customer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    contact: str


class IssuePolicyRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    operation_id: str = Field(description="Идемпотентность: повтор с тем же id не создаёт второй полис")
    offer: Offer
    insured_item: InsuredItem
    customer: Customer


class IssueResult(BaseModel):
    status: Literal["issued", "failed"]
    policy_number: Optional[str] = None
    issued_at: Optional[str] = None
    error_code: Optional[str] = None
    message: Optional[str] = None


class IssuePolicyResponse(BaseModel):
    request_id: str
    operation_id: str
    result: IssueResult


# ---------------------------------------------------------------------------
# Схемы LLM-слоя (structured output)
# ---------------------------------------------------------------------------


class RouteDecision(BaseModel):
    """Ответ LLM-классификатора намерений."""

    model_config = ConfigDict(extra="ignore")

    intent: Intent
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = ""


class RecommendationDraft(BaseModel):
    """Черновик рекомендации от LLM (до контрактной валидации)."""

    model_config = ConfigDict(extra="ignore")

    insurance_product_id: str
    reason: str
    applicable: bool = True


class ExplanationDraft(BaseModel):
    """Черновик объяснения покрытия от LLM (до проверки цитат)."""

    model_config = ConfigDict(extra="ignore")

    summary: list[str] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Маршрутизация
# ---------------------------------------------------------------------------

#: соответствие эндпоинт -> (намерение, схема запроса)
ENDPOINT_INTENTS: dict[str, tuple["Intent", type[BaseModel]]] = {
    "/v1/recommend-policy": (Intent.RECOMMEND_POLICY, RecommendPolicyRequest),
    "/v1/explain-coverage": (Intent.EXPLAIN_COVERAGE, ExplainCoverageRequest),
    "/v1/issue-policy": (Intent.ISSUE_POLICY, IssuePolicyRequest),
}

#: ключевые слова в endpoint/request_id/payload -> намерение (эвристический фолбэк)
INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    Intent.RECOMMEND_POLICY.value: ("recommend", "cart", "available_insurance_products", "items"),
    Intent.EXPLAIN_COVERAGE.value: ("explain", "coverage_rules", "clause"),
    Intent.ISSUE_POLICY.value: ("issue", "operation_id", "offer", "insured_item"),
}

__all__ = [
    "Intent",
    "ErrorBody",
    "CustomerContext",
    "ProductItem",
    "InsuranceProductBrief",
    "RecommendPolicyRequest",
    "Recommendation",
    "RecommendPolicyResponse",
    "ProductRef",
    "InsuranceProductRef",
    "CoverageRule",
    "ExplainCoverageRequest",
    "Explanation",
    "ExplainCoverageResponse",
    "Offer",
    "InsuredItem",
    "Customer",
    "IssuePolicyRequest",
    "IssueResult",
    "IssuePolicyResponse",
    "ENDPOINT_INTENTS",
    "INTENT_KEYWORDS",
    "RouteDecision",
    "RecommendationDraft",
    "ExplanationDraft",
]
