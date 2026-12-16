"""Тесты узла Policy Receipt: LLM-путь, валидация и фолбэк (без сети).

Скриптованная модель берётся из ``test_agent_llm`` — общая инфраструктура
тестов агента.
"""

from __future__ import annotations

from backend.agent import llm as llm_module
from backend.agent.schemas import NarrativePoint, PolicyReceiptDraft
from tests.unit.test_agent_llm import _patch_model, _run, _ScriptedModel

RECEIPT = {
    "request_id": "req-pr",
    "policy": {
        "policy_id": "policy-1",
        "policy_number": "PN-001",
        "status": "issued",
        "premium_rub": 2700,
        "coverage_amount_rub": 50000,
        "starts_at": "2026-01-01T00:00:00+05:00",
        "ends_at": "2027-01-01T00:00:00+05:00",
        "terms_version": "1.0.0",
    },
    "product": {
        "id": "prod-001",
        "name": "Смартфон Aurora X5",
        "category": "smartphones",
        "price": 89990,
        "risk_factors": ["FALL"],
        "warranty_months": 12,
    },
    "coverage_rules": [
        {
            "clause_id": "COVERAGE-1",
            "type": "coverage",
            "risk_code": "FALL",
            "payout_percent": 80,
            "text": "П. 2.1: Падение",
        },
        {
            "clause_id": "COVERAGE-3",
            "type": "coverage",
            "risk_code": "MECHANICAL",
            "payout_percent": 60,
            "text": "П. 2.3: Механическое повреждение",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "П. 3.4: Кража на улице не покрывается",
        },
    ],
    "value_facts": {
        "scenarios": [
            {
                "risk_code": "FALL",
                "risk_name": "Падение устройства",
                "scenario_title": "Уронил телефон",
                "payout_percent": 80,
                "max_payout_rub": 39500,
                "citation": "П. 2.1",
                "clause_id": "COVERAGE-1",
            },
            {
                "risk_code": "MECHANICAL",
                "risk_name": "Механическое повреждение",
                "scenario_title": "Разбил экран",
                "payout_percent": 60,
                "max_payout_rub": 29500,
                "citation": "П. 2.3",
                "clause_id": "COVERAGE-3",
            },
        ],
        "exclusions": [
            {
                "risk_code": "THEFT_STREET",
                "text": "Кража вне места хранения не покрывается",
                "citation": "П. 3.4",
                "clause_id": "EXCLUSION-7",
            }
        ],
        "premium_rub": 2700,
        "coverage_amount_rub": 50000,
        "coverage_period_days": 365,
    },
}


def _valid_draft() -> PolicyReceiptDraft:
    return PolicyReceiptDraft(
        headline="Полис PN-001 активен — смартфон под защитой",
        thanks_line="Вы защитили Смартфон Aurora X5.",
        covered_now=[
            NarrativePoint(
                text="Если уронил телефон — вернём до 39 500 ₽.",
                clause_id="COVERAGE-1",
            ),
            NarrativePoint(
                text="Если разбил экран — вернём до 29 500 ₽ (60%).",
                clause_id="COVERAGE-3",
            ),
        ],
    )


def _receipt(result: dict) -> dict:
    return result["response"]["receipt"]


def _expected_clause_ids() -> set[str]:
    return {s["clause_id"] for s in RECEIPT["value_facts"]["scenarios"]}


def test_llm_valid_receipt(monkeypatch):
    model = _ScriptedModel(structured=[_valid_draft()])
    _patch_model(monkeypatch, model)

    result = _run(RECEIPT, "/v1/policy-receipt")
    assert "error" not in result["response"]
    assert result["llm_used"] is True
    receipt = _receipt(result)
    assert receipt["headline"]
    allowed = {r["clause_id"] for r in RECEIPT["coverage_rules"]}
    assert set(receipt["clause_ids"]).issubset(allowed)


def test_llm_hallucinated_clause_retried_then_ok(monkeypatch):
    bad = PolicyReceiptDraft(
        headline="Полис активен",
        thanks_line="Спасибо",
        covered_now=[
            NarrativePoint(text="Выдуманный пункт.", clause_id="INVALID-999")
        ],
    )
    model = _ScriptedModel(structured=[bad, _valid_draft()])
    _patch_model(monkeypatch, model)

    result = _run(RECEIPT, "/v1/policy-receipt")
    receipt = _receipt(result)
    assert result["llm_used"] is True
    assert "INVALID-999" not in receipt["clause_ids"]
    # повтор получает подсказку самопроверки
    assert "INVALID-999" in model.calls[1][1].content


def test_llm_two_failures_fallback(monkeypatch, caplog):
    bad = PolicyReceiptDraft(
        headline="Выдуманное число 100 000 ₽.",
        thanks_line="",
        covered_now=[],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    with caplog.at_level("WARNING"):
        result = _run(RECEIPT, "/v1/policy-receipt")
    receipt = _receipt(result)
    assert "error" not in result["response"]
    assert result["llm_used"] is False
    assert "LLM failed after 2 attempts" in caplog.text
    assert set(receipt["clause_ids"]) == _expected_clause_ids()


def test_llm_invented_number_falls_back(monkeypatch):
    bad = PolicyReceiptDraft(
        headline="Вернём 100 000 ₽.",
        thanks_line="",
        covered_now=[
            NarrativePoint(text="До 100 000 ₽.", clause_id="COVERAGE-1")
        ],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(RECEIPT, "/v1/policy-receipt")
    assert result["llm_used"] is False
    assert "error" not in result["response"]


def test_fallback_without_llm(monkeypatch):
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: None)

    result = _run(RECEIPT, "/v1/policy-receipt")
    receipt = _receipt(result)
    assert "error" not in result["response"]
    assert result["llm_used"] is False
    assert len(receipt["how_to_claim"]) == 2
    assert receipt["clause_ids"] == [
        s["clause_id"] for s in RECEIPT["value_facts"]["scenarios"]
    ]
