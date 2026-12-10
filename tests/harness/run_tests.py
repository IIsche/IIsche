# -*- coding: utf-8 -*-
"""Интеграционный harness: 40 тестовых событий (ТЗ 7.1/7.3/7.4).

Запуск:
  python tests/harness/run_tests.py --cases tests/harness/test_cases.json \
      --report report.json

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
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from insurance_core.models import PayoutResult  # noqa: E402
from insurance_core.payout_calculator import calculate_payout  # noqa: E402
from insurance_core.rules import load_rules  # noqa: E402
from insurance_core.simulator import SimulationCase, load_cases, run_batch  # noqa: E402


def call_calculator(
    case: SimulationCase, rules, base_url: str | None, endpoint: str
) -> PayoutResult:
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
    parser = argparse.ArgumentParser(
        description="Прогнать 40 тестовых страховых событий"
    )
    parser.add_argument(
        "--cases", type=Path, default=Path(__file__).parent / "test_cases.json"
    )
    parser.add_argument("--report", type=Path, default=Path("report.json"))
    parser.add_argument(
        "--base-url",
        default=None,
        help="смок через HTTP API вместо прямого вызова",
    )
    parser.add_argument("--endpoint", default="/api/insurance/calculate")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    cases = load_cases(args.cases)
    rules = load_rules()
    report = run_batch(
        cases,
        lambda case: call_calculator(case, rules, args.base_url, args.endpoint),
    )
    args.report.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")

    print(
        f"total={report.total} verdict_correct={report.verdict_correct} "
        f"verdict_accuracy={report.verdict_accuracy:.2%}"
    )
    print(
        f"payout_cases={report.payout_cases} amount_exact={report.amount_exact} "
        f"calc_accuracy={report.calc_accuracy:.2%}"
    )
    print(f"denials_without_clause={report.denials_without_clause}")
    for name, passed in report.gates.items():
        print(f"gate {name}: {'PASS' if passed else 'FAIL'}")
    for failure in report.failures:
        print(
            f"FAIL {failure.id} {failure.field}: "
            f"expected {failure.expected}, actual {failure.actual}"
        )
    print(f"report: {args.report}")
    return 0 if all(report.gates.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
