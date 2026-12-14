"""Тесты узла Claim Assist: извлечение risk_code, ambiguity и расчёт (без сети)."""

from __future__ import annotations

import copy

from backend.agent import llm as llm_module
from backend.agent.schemas import ClaimExtraction
from tests.unit.test_agent_llm import _patch_model, _run, _ScriptedModel

CLAIM_ASSIST = {
    "request_id": "req-ca",
    "policy_context": {
        "policy_id": "policy-1",
        "item_price": 89990,
        "sum_insured": 50000,
        "purchase_date": "2026-01-01",
        "coverage_start": "2026-01-01",
        "coverage_end": "2027-01-01",
        "terms_version": "1.0.0",
        "franchise": {"type": "fixed", "value": "500.00"},
        "wear": {"rate_per_month": "0.015", "min_residual": "0.20"},
    },
    "coverage_rules": [
        {
            "clause_id": "COVERAGE-1",
            "type": "coverage",
            "risk_code": "FALL",
            "payout_percent": 80,
            "max_payout": 50000,
            "text": "П. 2.1: Падение",
        },
        {
            "clause_id": "COVERAGE-2",
            "type": "coverage",
            "risk_code": "LIQUID",
            "payout_percent": 70,
            "max_payout": 50000,
            "text": "П. 2.2: Жидкость",
        },
        {
            "clause_id": "COVERAGE-4",
            "type": "coverage",
            "risk_code": "THEFT_HOME",
            "payout_percent": 100,
            "max_payout": 50000,
            "text": "П. 2.4: Кража из дома",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "П. 3.4: Кража на улице",
        },
    ],
    "user_description": "уронил телефон на плитку",
    "occurred_at": "2026-06-01",
    "damage_amount": "10000",
}


def _payload(**overrides) -> dict:
    data = copy.deepcopy(CLAIM_ASSIST)
    data.update(overrides)
    return data


def _assist(result: dict) -> dict:
    return result["response"]["assist"]


def test_llm_extracts_fall(monkeypatch):
    model = _ScriptedModel(structured=[ClaimExtraction(risk_code="FALL")])
    _patch_model(monkeypatch, model)

    result = _run(_payload(), "/v1/claim-assist")
    assist = _assist(result)
    assert "error" not in result["response"]
    assert assist["verdict"] == "payout"
    assert assist["amount_rub"] > 0
    assert assist["risk_code"] == "FALL"


def test_ambiguous_theft(monkeypatch):
    model = _ScriptedModel(
        structured=[
            ClaimExtraction(
                ambiguous=True,
                candidate_risk_codes=["THEFT_HOME", "THEFT_STREET"],
                clarifying_question="Дома/в офисе или на улице?",
            )
        ]
    )
    _patch_model(monkeypatch, model)

    result = _run(_payload(user_description="украли ноутбук"), "/v1/claim-assist")
    assist = _assist(result)
    assert assist["verdict"] is None
    assert assist["clarifying_question"]
    assert set(assist["candidate_risk_codes"]) == {"THEFT_HOME", "THEFT_STREET"}


def test_hint_skips_llm(monkeypatch):
    model = _ScriptedModel(structured=[])  # пусто: любой вызов LLM упадёт
    _patch_model(monkeypatch, model)

    result = _run(_payload(risk_code_hint="FALL"), "/v1/claim-assist")
    assist = _assist(result)
    assert assist["verdict"] == "payout"
    assert model.calls == []


def test_fallback_keyword_matching(monkeypatch):
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: None)

    liquid = _run(_payload(user_description="залил кофе"), "/v1/claim-assist")
    assert _assist(liquid)["risk_code"] == "LIQUID"

    theft = _run(_payload(user_description="украли сумку"), "/v1/claim-assist")
    assert _assist(theft)["verdict"] is None
    assert _assist(theft)["clarifying_question"]
