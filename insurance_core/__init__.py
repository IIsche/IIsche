# -*- coding: utf-8 -*-
"""Страховое ядро (Backend-2): программный расчёт выплаты, без LLM."""

from .coverage_rules import CoverageRule, event_rules_from_coverage_rules
from .models import (
    EventClaim,
    EventRule,
    FranchiseSpec,
    PayoutResult,
    PolicySnapshot,
    Step,
    WearSpec,
)
from .payout_calculator import (
    amount_to_rub,
    calculate_payout,
    full_months,
    round2,
)
from .policy_registry import (
    ClaimCreate,
    ClaimList,
    ClaimOut,
    PolicyConditions,
    PolicyCreate,
    PolicyOut,
    PolicyRegistry,
    RegistryError,
)
from .risk_codes import canonical_risk_code, clause_for
from .simulator import BatchReport, SimulationOut, load_cases, run_batch

__all__ = [
    "BatchReport",
    "ClaimCreate",
    "ClaimList",
    "ClaimOut",
    "CoverageRule",
    "EventClaim",
    "EventRule",
    "FranchiseSpec",
    "PayoutResult",
    "PolicyConditions",
    "PolicyCreate",
    "PolicyOut",
    "PolicyRegistry",
    "PolicySnapshot",
    "RegistryError",
    "SimulationOut",
    "Step",
    "WearSpec",
    "amount_to_rub",
    "calculate_payout",
    "canonical_risk_code",
    "clause_for",
    "event_rules_from_coverage_rules",
    "full_months",
    "load_cases",
    "round2",
    "run_batch",
]
