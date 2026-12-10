# -*- coding: utf-8 -*-
"""Симулятор страховых событий и batch-раннер 40 кейсов.

Модуль не зависит от БД и HTTP: принимает PolicySnapshot/EventClaim или
готовый набор кейсов, вызывает calculate_payout и считает метрики ТЗ:
  * verdict_accuracy — точность вердиктов (>= 90%);
  * calc_accuracy — точность сумм на payout-кейсах (100%);
  * denials_without_clause — отказы без цитаты (0).
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Callable, Mapping

from pydantic import BaseModel, Field

from .models import EventClaim, EventRule, PayoutResult, PolicySnapshot, Step
from .payout_calculator import amount_to_rub, calculate_payout
from .risk_codes import canonical_risk_code

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CASES_PATH = PROJECT_ROOT / "tests" / "harness" / "test_cases.json"


class ExpectedResult(BaseModel):
    verdict: str
    amount: str
    reason_code: str | None = None
    clause_code: str
    clause_id: str | None = None
    citation: str | None = None


class SimulationCase(BaseModel):
    id: str
    kind: str
    policy: PolicySnapshot
    event: EventClaim
    expected: ExpectedResult


class Failure(BaseModel):
    id: str
    field: str
    expected: str
    actual: str


class BatchReport(BaseModel):
    total: int
    verdict_correct: int
    verdict_accuracy: float
    payout_cases: int
    amount_exact: int
    calc_accuracy: float
    denials_without_clause: int
    gates: dict[str, bool]
    failures: list[Failure] = Field(default_factory=list)


class SimulationOut(BaseModel):
    """Результат одиночного события без сохранения в реестре."""

    policy_id: str
    risk_code: str
    occurred_at: datetime
    damage_amount: Decimal
    verdict: str
    amount: Decimal
    amount_rub: int
    reason_code: str | None = None
    clause_code: str = ""
    clause_id: str = ""
    citation: str = ""
    clause_text: str
    terms_version: str
    breakdown: list[Step] = Field(default_factory=list)

    @classmethod
    def from_result(
        cls,
        policy_id: str,
        risk_code: str,
        occurred_at: datetime,
        damage_amount: Decimal,
        result: PayoutResult,
    ) -> "SimulationOut":
        return cls(
            policy_id=policy_id,
            risk_code=canonical_risk_code(risk_code),
            occurred_at=occurred_at,
            damage_amount=damage_amount,
            verdict=result.verdict or "denial",
            amount=result.amount,
            amount_rub=amount_to_rub(result.amount),
            reason_code=result.reason_code,
            clause_code=result.clause_code,
            clause_id=result.clause_id,
            citation=result.citation,
            clause_text=result.clause_text,
            terms_version=result.terms_version,
            breakdown=result.breakdown,
        )


def load_cases(path: str | Path = DEFAULT_CASES_PATH) -> list[SimulationCase]:
    """Загружает и валидирует 40 кейсов из JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = [SimulationCase(**item) for item in raw]
    for case in cases:
        if case.kind not in ("payout", "denial"):
            raise ValueError(f"{case.id}: bad kind {case.kind}")
        if case.kind != case.expected.verdict:
            raise ValueError(f"{case.id}: kind != expected.verdict")
    return cases


def simulate(
    policy: PolicySnapshot,
    event: EventClaim,
    rules: Mapping[str, EventRule],
) -> PayoutResult:
    """Один событийный сценарий (чистый вызов калькулятора)."""
    return calculate_payout(policy, event, rules)


def run_batch(
    cases: list[SimulationCase],
    calculator: Callable[[SimulationCase], PayoutResult],
) -> BatchReport:
    """Прогоняет кейсы и считает метрики; calculator — функция расчёта кейса."""
    failures: list[Failure] = []
    verdict_correct = 0
    amount_exact = 0
    payout_cases = 0
    denials_without_clause = 0

    for case in cases:
        result = calculator(case)
        expected = case.expected

        def fail(field: str, exp, actual) -> None:
            failures.append(
                Failure(
                    id=case.id,
                    field=field,
                    expected=str(exp),
                    actual=str(actual),
                )
            )

        verdict_ok = (
            result.verdict == expected.verdict
            and result.reason_code == expected.reason_code
            and result.clause_code == expected.clause_code
            and (expected.clause_id is None or result.clause_id == expected.clause_id)
            and (expected.citation is None or result.citation == expected.citation)
            and (result.verdict != "denial" or result.amount == Decimal("0"))
        )
        if verdict_ok:
            verdict_correct += 1
        else:
            if result.verdict != expected.verdict:
                fail("verdict", expected.verdict, result.verdict)
            if result.reason_code != expected.reason_code:
                fail("reason_code", expected.reason_code, result.reason_code)
            if result.clause_code != expected.clause_code:
                fail("clause_code", expected.clause_code, result.clause_code)
            if (
                expected.clause_id is not None
                and result.clause_id != expected.clause_id
            ):
                fail("clause_id", expected.clause_id, result.clause_id)
            if expected.citation is not None and result.citation != expected.citation:
                fail("citation", expected.citation, result.citation)

        if result.verdict == "denial" and not result.clause_text.strip():
            denials_without_clause += 1
            fail("clause_text", "non-empty", "")

        if case.kind == "payout":
            payout_cases += 1
            if result.amount == Decimal(expected.amount):
                amount_exact += 1
            else:
                fail("amount", expected.amount, result.amount)

    total = len(cases)
    verdict_accuracy = verdict_correct / total if total else 0.0
    calc_accuracy = amount_exact / payout_cases if payout_cases else 1.0
    gates = {
        "verdict_accuracy_ge_0_9": verdict_accuracy >= 0.9,
        "calc_accuracy_eq_1": calc_accuracy == 1.0,
        "denials_without_clause_eq_0": denials_without_clause == 0,
    }
    return BatchReport(
        total=total,
        verdict_correct=verdict_correct,
        verdict_accuracy=verdict_accuracy,
        payout_cases=payout_cases,
        amount_exact=amount_exact,
        calc_accuracy=calc_accuracy,
        denials_without_clause=denials_without_clause,
        gates=gates,
        failures=failures,
    )


def run_cases_file(
    path: str | Path,
    rules: Mapping[str, EventRule],
) -> BatchReport:
    """Удобный запуск batch по JSON-файлу (используется API)."""
    cases = load_cases(path)
    return run_batch(
        cases, lambda case: calculate_payout(case.policy, case.event, rules)
    )
