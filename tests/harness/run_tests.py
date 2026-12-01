# -*- coding: utf-8 -*-
"""Интеграционный harness: 40 тестовых событий (ТЗ 7.1/7.3/7.4).

Запуск:
  python tests/harness/run_tests.py --cases tests/harness/test_cases.json --report report.json

Режимы:
  по умолчанию — прямой вызов calculate_payout (детерминированно, без сети);
  --base-url   — смок через HTTP API контура событий (POST {base}{endpoint},
                 тело {"policy": ..., "event": ...}, ответ — PayoutResult JSON).

Gates (exit 0 только если все прошли):
  verdict_accuracy_ge_0_9      — точность вердиктов >= 90% (ТЗ 7.1);
  calc_accuracy_eq_1           — 100% точных сумм на payout-кейсах (ТЗ 7.4);
  denials_without_clause_eq_0  — 0 отказов без цитаты (ТЗ 7.3).

Вердикт считается корректным, если совпали verdict, reason_code, clause_code
и (для отказов) amount == 0. Суммы сравниваются точным Decimal-равенством.
"""
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pydantic import BaseModel  # noqa: E402

from backend.insurance_core.models import EventClaim, PayoutResult, PolicySnapshot  # noqa: E402
from backend.insurance_core.payout_calculator import calculate_payout  # noqa: E402
from backend.insurance_core.rules import load_rules  # noqa: E402


class Expected(BaseModel):
    verdict: str
    amount: str
    reason_code: str | None = None
    clause_code: str
    clause_id: str | None = None
    citation: str | None = None


class TestCase(BaseModel):
    id: str
    kind: str
    policy: PolicySnapshot
    event: EventClaim
    expected: Expected


def load_cases(path: Path) -> list[TestCase]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    cases = [TestCase(**item) for item in raw]
    for case in cases:
        if case.kind not in ("payout", "denial"):
            raise ValueError(f"{case.id}: bad kind {case.kind}")
        if case.kind != case.expected.verdict:
            raise ValueError(f"{case.id}: kind != expected.verdict")
    return cases


def call_calculator(case: TestCase, rules, base_url: str | None, endpoint: str) -> PayoutResult:
    if base_url is None:
        return calculate_payout(case.policy, case.event, rules)
    import httpx

    resp = httpx.post(
        base_url.rstrip("/") + endpoint,
        json={
            "policy": case.policy.model_dump(mode="json"),
            "event": case.event.model_dump(mode="json"),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return PayoutResult.model_validate(resp.json())


def main() -> int:
    parser = argparse.ArgumentParser(description="Прогнать 40 тестовых страховых событий")
    parser.add_argument("--cases", type=Path, default=Path(__file__).parent / "test_cases.json")
    parser.add_argument("--report", type=Path, default=Path("report.json"))
    parser.add_argument("--base-url", default=None, help="смок через HTTP API вместо прямого вызова")
    parser.add_argument("--endpoint", default="/api/insurance/calculate")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    cases = load_cases(args.cases)
    rules = load_rules()

    failures = []
    verdict_correct = 0
    amount_exact = 0
    payout_cases = 0
    denials_without_clause = 0

    for case in cases:
        res = call_calculator(case, rules, args.base_url, args.endpoint)
        exp = case.expected

        def fail(field, expected, actual):
            failures.append({"id": case.id, "field": field,
                             "expected": str(expected), "actual": str(actual)})

        verdict_ok = (
            res.verdict == exp.verdict
            and res.reason_code == exp.reason_code
            and res.clause_code == exp.clause_code
            and (exp.clause_id is None or res.clause_id == exp.clause_id)
            and (exp.citation is None or res.citation == exp.citation)
            and (res.verdict != "denial" or res.amount == Decimal("0"))
        )
        if verdict_ok:
            verdict_correct += 1
        else:
            if res.verdict != exp.verdict:
                fail("verdict", exp.verdict, res.verdict)
            if res.reason_code != exp.reason_code:
                fail("reason_code", exp.reason_code, res.reason_code)
            if res.clause_code != exp.clause_code:
                fail("clause_code", exp.clause_code, res.clause_code)
            if exp.clause_id is not None and res.clause_id != exp.clause_id:
                fail("clause_id", exp.clause_id, res.clause_id)
            if exp.citation is not None and res.citation != exp.citation:
                fail("citation", exp.citation, res.citation)

        if res.verdict == "denial" and not res.clause_text.strip():
            denials_without_clause += 1
            fail("clause_text", "non-empty", "")

        if case.kind == "payout":
            payout_cases += 1
            if res.amount == Decimal(exp.amount):
                amount_exact += 1
            else:
                fail("amount", exp.amount, res.amount)

    total = len(cases)
    verdict_accuracy = verdict_correct / total if total else 0.0
    calc_accuracy = amount_exact / payout_cases if payout_cases else 1.0
    gates = {
        "verdict_accuracy_ge_0_9": verdict_accuracy >= 0.9,
        "calc_accuracy_eq_1": calc_accuracy == 1.0,
        "denials_without_clause_eq_0": denials_without_clause == 0,
    }
    report = {
        "total": total,
        "verdict_correct": verdict_correct,
        "verdict_accuracy": verdict_accuracy,
        "payout_cases": payout_cases,
        "amount_exact": amount_exact,
        "calc_accuracy": calc_accuracy,
        "denials_without_clause": denials_without_clause,
        "gates": gates,
        "failures": failures,
    }
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"total={total} verdict_correct={verdict_correct} verdict_accuracy={verdict_accuracy:.2%}")
    print(f"payout_cases={payout_cases} amount_exact={amount_exact} calc_accuracy={calc_accuracy:.2%}")
    print(f"denials_without_clause={denials_without_clause}")
    for name, passed in gates.items():
        print(f"gate {name}: {'PASS' if passed else 'FAIL'}")
    for f in failures:
        print(f"FAIL {f['id']} {f['field']}: expected {f['expected']}, actual {f['actual']}")
    print(f"report: {args.report}")
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
