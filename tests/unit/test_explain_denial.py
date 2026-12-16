"""Тесты узла Explain Denial: цитата обязательна, иначе фолбэк (без сети)."""

from __future__ import annotations

from backend.agent import llm as llm_module
from backend.agent.schemas import DenialExplanationDraft, NarrativePoint
from tests.unit.test_agent_llm import _patch_model, _run, _ScriptedModel

EXPLAIN_DENIAL = {
    "request_id": "req-ed",
    "claim": {
        "claim_id": "claim-1",
        "policy_id": "policy-1",
        "risk_code": "THEFT_STREET",
        "damage_amount": "10000.00",
        "occurred_at": "2026-06-01T00:00:00+00:00",
    },
    "verdict": "denial",
    "amount_rub": 0,
    "clause_id": "EXCLUSION-7",
    "citation": "П. 3.4",
    "clause_text": "Кража вне места хранения не покрывается",
    "coverage_rules": [
        {
            "clause_id": "COVERAGE-1",
            "type": "coverage",
            "risk_code": "FALL",
            "payout_percent": 80,
            "text": "П. 2.1: Падение",
        },
        {
            "clause_id": "COVERAGE-4",
            "type": "coverage",
            "risk_code": "THEFT_HOME",
            "payout_percent": 100,
            "text": "П. 2.4: Кража из дома",
        },
        {
            "clause_id": "EXCLUSION-7",
            "type": "exclusion",
            "risk_code": "THEFT_STREET",
            "text": "П. 3.4: Кража на улице не покрывается",
        },
    ],
}


def _explanation(result: dict) -> dict:
    return result["response"]["explanation"]


def test_llm_valid_explanation(monkeypatch):
    draft = DenialExplanationDraft(
        summary=[
            NarrativePoint(text="Ваш случай — кража на улице.", clause_id="EXCLUSION-7"),
            NarrativePoint(text="Кража из дома покрывается.", clause_id="COVERAGE-4"),
        ],
        what_could_change=["Если это было дома — оформите как THEFT_HOME."],
    )
    model = _ScriptedModel(structured=[draft])
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN_DENIAL, "/v1/explain-denial")
    explanation = _explanation(result)
    assert "error" not in result["response"]
    assert "EXCLUSION-7" in explanation["clause_ids"]
    assert explanation["possible_appeal"] is bool(explanation["what_could_change"])
    assert explanation["possible_appeal"] is True


def test_llm_hallucinated_clause_falls_back(monkeypatch):
    bad = DenialExplanationDraft(
        summary=[NarrativePoint(text="Выдуманный пункт.", clause_id="INVALID-999")],
        what_could_change=[],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN_DENIAL, "/v1/explain-denial")
    explanation = _explanation(result)
    assert "EXCLUSION-7" in explanation["clause_ids"]
    assert any(
        "кража вне места хранения" in point["text"].lower()
        for point in explanation["summary"]
    )


def test_llm_missing_required_clause_falls_back(monkeypatch):
    bad = DenialExplanationDraft(
        summary=[
            NarrativePoint(text="Покрывается падение.", clause_id="COVERAGE-1")
        ],
        what_could_change=[],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(EXPLAIN_DENIAL, "/v1/explain-denial")
    explanation = _explanation(result)
    assert "EXCLUSION-7" in explanation["clause_ids"]


def test_fallback_without_llm(monkeypatch):
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: None)

    result = _run(EXPLAIN_DENIAL, "/v1/explain-denial")
    explanation = _explanation(result)
    assert "error" not in result["response"]
    assert EXPLAIN_DENIAL["clause_id"] in explanation["clause_ids"]
