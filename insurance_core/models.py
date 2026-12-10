# -*- coding: utf-8 -*-
"""Контракты данных калькулятора (Спецификация § 3).

Модели фиксируют типы и структуру. Доменные ограничения (знаки сумм, диапазоны
коэффициентов, порядок дат и т.д.) проверяются на ШАГЕ 0 в calculate_payout и
возвращаются как PayoutResult(error=...) — ошибка контракта, а не отказ.
Это позволяет представлять некорректные входы в тестах и маппить error -> 422
на уровне API.
"""

from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from . import config
from .risk_codes import canonical_risk_code


class FranchiseSpec(BaseModel):
    """Безусловная франшиза (Спецификация § 3.3).

    type: "fixed" (рубли) | "percent" (доля признанного убытка loss_base).
    """

    type: str = "fixed"
    value: Decimal = Decimal("0")


class WearSpec(BaseModel):
    """Амортизация стоимости устройства (Спецификация § 3.4)."""

    rate_per_month: Decimal = Decimal("0")
    min_residual: Decimal = Decimal("1")


class PolicySnapshot(BaseModel):
    """Снапшот полиса от сервиса полисов (Спецификация § 3.1)."""

    policy_id: str
    item_price: Decimal
    sum_insured: Decimal
    purchase_date: date
    # Период действия полиса из data-model.md (Policy.starts_at/ends_at).
    # Если coverage_start не задан, для совместимости используется purchase_date;
    # coverage_end = None означает «без верхней границы» (MVP).
    coverage_start: date | None = None
    coverage_end: date | None = None
    terms_version: str = ""
    franchise: FranchiseSpec = Field(
        default_factory=lambda: FranchiseSpec(**config.DEFAULT_FRANCHISE)
    )
    wear: WearSpec = Field(default_factory=lambda: WearSpec(**config.DEFAULT_WEAR))


class EventClaim(BaseModel):
    """Заявление о событии (Спецификация § 3.2).

    damage_amount: оценка ущерба; при краже/полной гибели сервис регистрации
    подставляет item_price. Калькулятор значение не выводит.
    """

    # JSON-контракт harness использует "code" (docs/payout_test_harness.md § 7.1);
    # модель принимает оба имени.
    model_config = ConfigDict(populate_by_name=True)

    event_code: str = Field(validation_alias=AliasChoices("event_code", "code"))
    event_date: date
    damage_amount: Decimal


class EventRule(BaseModel):
    """Правило события из базы правил (Спецификация § 3.5)."""

    code: str
    name: str
    covered: bool
    payout_ratio: Decimal
    max_amount: Decimal
    clause_code: str
    clause_text: str
    # Поля утверждённой CoverageRule (data-model.md § 3).
    clause_id: str = ""
    citation: str = ""
    terms_version: str = config.DEFAULT_TERMS_VERSION

    @field_validator("code")
    @classmethod
    def _canonical_code(cls, value: str) -> str:
        return canonical_risk_code(value)


class Step(BaseModel):
    """Шаг расшифровки расчёта (Спецификация § 6)."""

    step: str
    formula: str
    value: Decimal


class PayoutResult(BaseModel):
    """Результат расчёта (Спецификация § 3.6).

    error != null  -> ошибка валидации, вердикт не формируется (вердикт None).
    verdict=denial -> clause_text обязан быть непустым (ТЗ 7.3).
    """

    verdict: Optional[Literal["payout", "denial"]] = None
    amount: Decimal = Decimal("0.00")
    reason_code: Optional[Literal["not_covered", "below_franchise", "zero_loss"]] = None
    # clause_code — номер пункта ("2.1"), clause_id — идентификатор
    # утверждённой CoverageRule ("COVERAGE-1"), citation — "П. 2.1".
    clause_code: str = ""
    clause_id: str = ""
    citation: str = ""
    clause_text: str = ""
    terms_version: str = ""
    breakdown: list[Step] = Field(default_factory=list)
    error: Optional[str] = None
