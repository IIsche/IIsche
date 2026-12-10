# -*- coding: utf-8 -*-
"""Адаптер утверждённой CoverageRule (docs/data-model.md § 3) -> EventRule.

Claims-контур читает из БД CoverageRule с целочисленным payout_percent и
clause_id/citation; калькулятор работает с долей payout_ratio (0..1).
Этот модуль — единственное место преобразования контрактов.

LIMIT-1 (выплата не превышает страховую сумму) не превращается в риск-правило:
калькулятор уже ограничивает loss_base полисной суммой sum_insured.
EXCLUSION-0 (событие вне срока страхования) проверяется калькулятором
по coverage_start/coverage_end и не привязан к risk_code.
"""

import json
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Literal

from pydantic import BaseModel, Field

from . import config
from .models import EventRule
from .risk_codes import canonical_risk_code, clause_for


class CoverageRule(BaseModel):
    """Подмножество утверждённой CoverageRule, нужное расчёту."""

    clause_id: str = Field(min_length=1)
    clause_text: str = Field(min_length=1)
    rule_type: Literal["coverage", "limit", "exclusion"]
    risk_code: str | None = None
    payout_percent: int | None = Field(default=None, ge=0, le=100)
    max_payout: int | None = Field(default=None, ge=0)
    citation: str = ""
    terms_version: str = config.DEFAULT_TERMS_VERSION


def _clause_code(citation: str) -> str:
    """«П. 2.1» -> «2.1» (для обратной совместимости с clause_code)."""
    text = (citation or "").strip()
    if text.startswith("П."):
        return text[2:].strip()
    return text


def event_rules_from_coverage_rules(
    items: Iterable[CoverageRule],
) -> dict[str, EventRule]:
    """Собирает словарь risk_code -> EventRule из утверждённых CoverageRule."""
    rules: dict[str, EventRule] = {}
    for item in items:
        if item.rule_type == "limit" or not item.risk_code:
            continue
        code = canonical_risk_code(item.risk_code)
        if code in rules:
            raise ValueError(f"duplicate CoverageRule for risk_code {code}")
        if item.rule_type == "coverage":
            if item.payout_percent is None or item.max_payout is None:
                raise ValueError(
                    f"{item.clause_id}: coverage rule requires percentages"
                )
            covered = True
            ratio = Decimal(item.payout_percent) / Decimal(100)
            max_amount = Decimal(item.max_payout)
        else:
            covered = False
            ratio = Decimal("0")
            max_amount = Decimal("0")
        clause_id = item.clause_id or clause_for(code)[0]
        citation = (
            item.citation or clause_for(code)[1] or f"П. {_clause_code(item.citation)}"
        )
        rules[code] = EventRule(
            code=code,
            name=code,
            covered=covered,
            payout_ratio=ratio,
            max_amount=max_amount,
            clause_code=_clause_code(citation),
            clause_id=clause_id,
            citation=citation,
            clause_text=item.clause_text,
            terms_version=item.terms_version,
        )
    return rules


def load_coverage_rules(path: str | Path) -> list[CoverageRule]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [CoverageRule(**item) for item in payload]


def load_event_rules(path: str | Path) -> dict[str, EventRule]:
    return event_rules_from_coverage_rules(load_coverage_rules(path))
