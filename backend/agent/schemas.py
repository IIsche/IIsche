"""Pydantic-схемы для валидации входящих/исходящих JSON по контракту.

Эталон: docs/agent-contract.md (Agent API v1).
Схемы построены строго по примерам запросов/ответов контракта;
неизвестные поля допускаются (extra="ignore"), чтобы не ломать
совместимость при расширении контракта backend'ом.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Общие типы
# ---------------------------------------------------------------------------

class Intent(str, Enum):
    """Маршрут агента — соответствует эндпоинтам Agent API v1."""

    RECOMMEND_POLICY = "recommend_policy"
    EXPLAIN_COVERAGE = "explain_coverage"
    ISSUE_POLICY = "issue_policy"
    VALUE_NARRATIVE = "value_narrative"
    POLICY_RECEIPT = "policy_receipt"
    CLAIM_ASSIST = "claim_assist"
    EXPLAIN_DENIAL = "explain_denial"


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

    test_scenario: str | None = None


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
    cart_id: str | None = None
    customer_context: CustomerContext = Field(default_factory=CustomerContext)
    items: list[ProductItem] = Field(min_length=1)
    available_insurance_products: list[InsuranceProductBrief] = Field(default_factory=list)


class Recommendation(BaseModel):
    insurance_product_id: str
    reason: str
    applicable: bool


class RecommendPolicyResponse(BaseModel):
    request_id: str
    recommendation: Recommendation | None = None
    error: ErrorBody | None = None


# ---------------------------------------------------------------------------
# Операция 2. POST /v1/explain-coverage
# ---------------------------------------------------------------------------

class ProductRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    category: str | None = None
    price: int | None = Field(default=None, ge=0, description="Цена в рублях, целое число")
    risk_factors: list[str] = Field(default_factory=list)
    warranty_months: int | None = None


class InsuranceProductRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    terms_version: str | None = None


class CoverageRule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    clause_id: str
    type: Literal["coverage", "limit", "exclusion"]
    text: str
    risk_code: str | None = None
    payout_percent: int | None = Field(default=None, ge=0, le=100)
    max_payout: int | None = Field(default=None, ge=0)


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
    explanation: Explanation | None = None
    error: ErrorBody | None = None


# ---------------------------------------------------------------------------
# Операция 4. POST /v1/value-narrative
# ---------------------------------------------------------------------------


class ValueFactScenario(BaseModel):
    """Готовый расчёт сценария от backend (деньги считает калькулятор)."""

    model_config = ConfigDict(extra="ignore")

    risk_code: str
    risk_name: str | None = None
    scenario_title: str
    payout_percent: int | None = Field(default=None, ge=0, le=100)
    max_payout_rub: int = Field(ge=0)
    citation: str = ""
    clause_id: str


class ValueFactExclusion(BaseModel):
    """Исключение из покрытия (для honest_exclusions)."""

    model_config = ConfigDict(extra="ignore")

    risk_code: str | None = None
    text: str
    citation: str = ""
    clause_id: str


class ValueFacts(BaseModel):
    """Детерминированные факты ценности, посчитанные backend (ADR-3)."""

    model_config = ConfigDict(extra="ignore")

    scenarios: list[ValueFactScenario] = Field(default_factory=list)
    exclusions: list[ValueFactExclusion] = Field(default_factory=list)
    premium_rub: int = Field(ge=0)
    coverage_amount_rub: int = Field(ge=0)
    coverage_period_days: int = Field(gt=0)


class ValueNarrativeRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    product: ProductRef
    insurance_product: InsuranceProductRef
    coverage_rules: list[CoverageRule] = Field(min_length=1)
    value_facts: ValueFacts


class NarrativePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str
    clause_id: str


class NarrativeScenario(BaseModel):
    model_config = ConfigDict(extra="ignore")

    risk_code: str
    title: str
    max_payout_rub: int
    text: str
    clause_id: str


class NarrativeExclusion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str
    clause_id: str


class ValueNarrative(BaseModel):
    model_config = ConfigDict(extra="ignore")

    headline: str
    why_it_matters: list[NarrativePoint] = Field(default_factory=list)
    scenarios: list[NarrativeScenario] = Field(default_factory=list)
    honest_exclusions: list[NarrativeExclusion] = Field(default_factory=list)
    premium_rub: int
    coverage_amount_rub: int
    clause_ids: list[str] = Field(default_factory=list)


class ValueNarrativeResponse(BaseModel):
    request_id: str
    narrative: ValueNarrative | None = None
    error: ErrorBody | None = None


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
    policy_number: str | None = None
    issued_at: str | None = None
    error_code: str | None = None
    message: str | None = None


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


class NarrativeScenarioDraft(BaseModel):
    """Черновик сценария ценности от LLM (суммы берёт backend)."""

    model_config = ConfigDict(extra="ignore")

    title: str
    text: str
    clause_id: str


class NarrativeExclusionDraft(BaseModel):
    """Черновик исключения от LLM (текст + цитата)."""

    model_config = ConfigDict(extra="ignore")

    text: str
    clause_id: str


class ValueNarrativeDraft(BaseModel):
    """Черновик Value Narrative от LLM (деньги подставляет агент)."""

    model_config = ConfigDict(extra="ignore")

    headline: str = ""
    why_it_matters: list[NarrativePoint] = Field(default_factory=list)
    scenarios: list[NarrativeScenarioDraft] = Field(default_factory=list)
    honest_exclusions: list[NarrativeExclusionDraft] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Операция 5. POST /v1/policy-receipt
# ---------------------------------------------------------------------------


class PolicyBrief(BaseModel):
    """Краткая карточка выпущенного полиса для квитанции ценности."""

    model_config = ConfigDict(extra="ignore")

    policy_id: str
    policy_number: str | None = None
    status: str
    premium_rub: int = Field(ge=0)
    coverage_amount_rub: int = Field(ge=0)
    starts_at: str
    ends_at: str
    terms_version: str


class PolicyReceiptRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    policy: PolicyBrief
    product: ProductRef
    coverage_rules: list[CoverageRule] = Field(min_length=1)
    value_facts: ValueFacts


class PolicyReceipt(BaseModel):
    model_config = ConfigDict(extra="ignore")

    headline: str
    thanks_line: str
    covered_now: list[NarrativePoint] = Field(default_factory=list)
    how_to_claim: list[str] = Field(default_factory=list)
    important_deadline: str = ""
    clause_ids: list[str] = Field(default_factory=list)


class PolicyReceiptResponse(BaseModel):
    request_id: str
    receipt: PolicyReceipt | None = None
    error: ErrorBody | None = None


class PolicyReceiptDraft(BaseModel):
    """Черновик квитанции от LLM (суммы берутся из value_facts)."""

    model_config = ConfigDict(extra="ignore")

    headline: str = ""
    thanks_line: str = ""
    covered_now: list[NarrativePoint] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Операция 6. POST /v1/claim-assist
# ---------------------------------------------------------------------------


class PolicyContext(BaseModel):
    """Снимок полиса для расчёта события детерминированным ядром."""

    model_config = ConfigDict(extra="ignore")

    policy_id: str
    item_price: int = Field(ge=0)
    sum_insured: int = Field(ge=0)
    purchase_date: str
    coverage_start: str
    coverage_end: str
    terms_version: str
    franchise: dict[str, Any] = Field(default_factory=dict)
    wear: dict[str, Any] = Field(default_factory=dict)


class ClaimAssistRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    policy_context: PolicyContext
    coverage_rules: list[CoverageRule] = Field(default_factory=list)
    user_description: str
    occurred_at: str | None = None
    damage_amount: str | None = None
    risk_code_hint: str | None = None


class ClaimAssist(BaseModel):
    model_config = ConfigDict(extra="ignore")

    risk_code: str | None = None
    risk_name: str | None = None
    verdict: str | None = None
    amount_rub: int | None = None
    clause_id: str | None = None
    citation: str | None = None
    clause_text: str | None = None
    message: str = ""
    breakdown: list[dict[str, Any]] = Field(default_factory=list)
    clarifying_question: str | None = None
    candidate_risk_codes: list[str] = Field(default_factory=list)


class ClaimAssistResponse(BaseModel):
    request_id: str
    assist: ClaimAssist | None = None
    error: ErrorBody | None = None


class ClaimExtraction(BaseModel):
    """Результат извлечения risk_code из свободного описания (LLM/эвристика)."""

    model_config = ConfigDict(extra="ignore")

    risk_code: str | None = None
    ambiguous: bool = False
    clarifying_question: str | None = None
    candidate_risk_codes: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# Операция 7. POST /v1/explain-denial
# ---------------------------------------------------------------------------


class ClaimBrief(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    policy_id: str
    risk_code: str
    damage_amount: str
    occurred_at: str


class ExplainDenialRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: str
    claim: ClaimBrief
    verdict: str
    amount_rub: int = Field(ge=0)
    clause_id: str
    citation: str = ""
    clause_text: str = ""
    coverage_rules: list[CoverageRule] = Field(default_factory=list)


class ExplainDenial(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: list[NarrativePoint] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)
    what_could_change: list[str] = Field(default_factory=list)
    possible_appeal: bool = False


class ExplainDenialResponse(BaseModel):
    request_id: str
    explanation: ExplainDenial | None = None
    error: ErrorBody | None = None


class DenialExplanationDraft(BaseModel):
    """Черновик объяснения отказа от LLM (цитаты проверяет узел)."""

    model_config = ConfigDict(extra="ignore")

    summary: list[NarrativePoint] = Field(default_factory=list)
    what_could_change: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Маршрутизация
# ---------------------------------------------------------------------------

#: соответствие эндпоинт -> (намерение, схема запроса)
ENDPOINT_INTENTS: dict[str, tuple[Intent, type[BaseModel]]] = {
    "/v1/recommend-policy": (Intent.RECOMMEND_POLICY, RecommendPolicyRequest),
    "/v1/explain-coverage": (Intent.EXPLAIN_COVERAGE, ExplainCoverageRequest),
    "/v1/issue-policy": (Intent.ISSUE_POLICY, IssuePolicyRequest),
    "/v1/value-narrative": (Intent.VALUE_NARRATIVE, ValueNarrativeRequest),
    "/v1/policy-receipt": (Intent.POLICY_RECEIPT, PolicyReceiptRequest),
    "/v1/claim-assist": (Intent.CLAIM_ASSIST, ClaimAssistRequest),
    "/v1/explain-denial": (Intent.EXPLAIN_DENIAL, ExplainDenialRequest),
}

#: ключевые слова в endpoint/request_id/payload -> намерение (эвристический фолбэк)
INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    Intent.RECOMMEND_POLICY.value: ("recommend", "cart", "available_insurance_products", "items"),
    Intent.EXPLAIN_COVERAGE.value: ("explain", "coverage_rules", "clause"),
    Intent.ISSUE_POLICY.value: ("issue", "operation_id", "offer", "insured_item"),
    Intent.VALUE_NARRATIVE.value: ("value", "narrative", "value_facts"),
    Intent.POLICY_RECEIPT.value: ("receipt", "policy", "value_facts"),
    Intent.CLAIM_ASSIST.value: ("claim", "assist", "user_description"),
    Intent.EXPLAIN_DENIAL.value: ("denial", "explain", "clause_id"),
}

__all__ = [
    "ENDPOINT_INTENTS",
    "INTENT_KEYWORDS",
    "ClaimAssist",
    "ClaimAssistRequest",
    "ClaimAssistResponse",
    "ClaimBrief",
    "ClaimExtraction",
    "CoverageRule",
    "Customer",
    "CustomerContext",
    "DenialExplanationDraft",
    "ErrorBody",
    "ExplainCoverageRequest",
    "ExplainCoverageResponse",
    "ExplainDenial",
    "ExplainDenialRequest",
    "ExplainDenialResponse",
    "Explanation",
    "ExplanationDraft",
    "InsuranceProductBrief",
    "InsuranceProductRef",
    "InsuredItem",
    "Intent",
    "IssuePolicyRequest",
    "IssuePolicyResponse",
    "IssueResult",
    "NarrativeExclusion",
    "NarrativeExclusionDraft",
    "NarrativePoint",
    "NarrativeScenario",
    "NarrativeScenarioDraft",
    "Offer",
    "PolicyBrief",
    "PolicyContext",
    "PolicyReceipt",
    "PolicyReceiptDraft",
    "PolicyReceiptRequest",
    "PolicyReceiptResponse",
    "ProductItem",
    "ProductRef",
    "RecommendPolicyRequest",
    "RecommendPolicyResponse",
    "Recommendation",
    "RecommendationDraft",
    "RouteDecision",
    "ValueFactExclusion",
    "ValueFactScenario",
    "ValueFacts",
    "ValueNarrative",
    "ValueNarrativeDraft",
    "ValueNarrativeRequest",
    "ValueNarrativeResponse",
]
