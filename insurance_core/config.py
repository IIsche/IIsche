# -*- coding: utf-8 -*-
"""Дефолты параметров полиса (Спецификация § 8). Переопределяются per-policy.

Тестовый harness пинит параметры явно в фикстурах и не зависит от этих значений.
"""

from decimal import Decimal

# Безусловная франшиза: fixed 500.00 RUB (Спецификация § 8).
DEFAULT_FRANCHISE = {"type": "fixed", "value": Decimal("500.00")}

# Амортизация: 1.5% за полный месяц, пол остаточной стоимости 20%.
DEFAULT_WEAR = {
    "rate_per_month": Decimal("0.015"),
    "min_residual": Decimal("0.20"),
}

# Округление: 2 знака, ROUND_HALF_UP, пошагово (Спецификация § 5).
MONEY_QUANTUM = Decimal("0.01")

# Версия утверждённых условий (data-model.md: стартовое наполнение 1.0.0).
DEFAULT_TERMS_VERSION = "1.0.0"

# Цитаты для причин отказа, отсутствующих в xlsx (Спецификация § 8.1).
FRANCHISE_CLAUSE_CODE = "4.1"
FRANCHISE_CLAUSE_ID = "FRANCHISE-1"
FRANCHISE_CLAUSE_TEMPLATE = (
    "П. 4.1: Безусловная франшиза {value}. "
    "Убыток, не превышающий франшизу, не возмещается."
)
ZERO_LOSS_CLAUSE_CODE = "4.2"
ZERO_LOSS_CLAUSE_ID = "ZERO-LOSS-1"
ZERO_LOSS_CLAUSE_TEXT = (
    "П. 4.2: При отсутствии подтверждённого ущерба выплата не производится."
)

# EXCLUSION-0 из data-model.md: событие вне срока страхования не покрывается.
COVERAGE_PERIOD_CLAUSE_ID = "EXCLUSION-0"
COVERAGE_PERIOD_CITATION = "EXCLUSION-0"
COVERAGE_PERIOD_CLAUSE_TEXT = (
    "Событие вне срока действия полиса не покрывается (EXCLUSION-0)."
)
