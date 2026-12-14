"""Тесты узла Value Narrative: LLM-путь, валидация и фолбэк (без сети).

Скриптованная модель берётся из ``test_agent_llm`` — общая инфраструктура
тестов агента.
"""

from __future__ import annotations

from backend.agent import llm as llm_module
from backend.agent.schemas import (
    NarrativeExclusionDraft,
    NarrativePoint,
    NarrativeScenarioDraft,
    ValueNarrativeDraft,
)
from backend.agent.validators import extract_numbers, validate_numbers
from tests.unit.test_agent_llm import _patch_model, _run, _ScriptedModel

VALUE_NARRATIVE = {
    "request_id": "req-vn",
    "product": {
        "id": "prod-001",
        "name": "Смартфон Aurora X5",
        "category": "smartphones",
        "price": 89990,
        "risk_factors": ["FALL"],
        "warranty_months": 12,
    },
    "insurance_product": {
        "id": "device-protection",
        "name": "Защита техники",
        "terms_version": "1.0.0",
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
        {
            "clause_id": "EXCLUSION-8",
            "type": "exclusion",
            "risk_code": "LOSS",
            "text": "П. 3.5: Утеря не является страховым случаем",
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
            },
            {
                "risk_code": "LOSS",
                "text": "Утеря устройства не является страховым случаем",
                "citation": "П. 3.5",
                "clause_id": "EXCLUSION-8",
            },
        ],
        "premium_rub": 270,
        "coverage_amount_rub": 50000,
        "coverage_period_days": 365,
    },
}


def _valid_draft() -> ValueNarrativeDraft:
    return ValueNarrativeDraft(
        headline="Смартфон Aurora X5 за 89 990 ₽ под защитой — 270 ₽ в год",
        why_it_matters=[
            NarrativePoint(
                text="Если уроните телефон — вернём до 39 500 ₽.",
                clause_id="COVERAGE-1",
            ),
            NarrativePoint(
                text="Если разобьёте экран — вернём до 29 500 ₽ (60%).",
                clause_id="COVERAGE-3",
            ),
        ],
        scenarios=[
            NarrativeScenarioDraft(
                title="Уронил телефон",
                text="До 39 500 ₽ (80%).",
                clause_id="COVERAGE-1",
            ),
            NarrativeScenarioDraft(
                title="Разбил экран",
                text="До 29 500 ₽ (60%).",
                clause_id="COVERAGE-3",
            ),
        ],
        honest_exclusions=[
            NarrativeExclusionDraft(
                text="Кража на улице не покрывается.",
                clause_id="EXCLUSION-7",
            ),
            NarrativeExclusionDraft(
                text="Утеря не является страховым случаем.",
                clause_id="EXCLUSION-8",
            ),
        ],
    )


def _narrative(result: dict) -> dict:
    return result["response"]["narrative"]


def _expected_exclusions() -> set[str]:
    return {e["clause_id"] for e in VALUE_NARRATIVE["value_facts"]["exclusions"]}


def _expected_scenarios() -> set[str]:
    return {s["clause_id"] for s in VALUE_NARRATIVE["value_facts"]["scenarios"]}


def test_llm_returns_valid_narrative(monkeypatch):
    model = _ScriptedModel(structured=[_valid_draft()])
    _patch_model(monkeypatch, model)

    result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    assert "error" not in result["response"]
    assert result["llm_used"] is True
    narrative = _narrative(result)
    allowed = _expected_scenarios() | _expected_exclusions()
    assert set(narrative["clause_ids"]).issubset(allowed)
    assert narrative["premium_rub"] == 270
    assert {s["clause_id"] for s in narrative["scenarios"]} == _expected_scenarios()
    # суммы берутся из value_facts, а не из текста LLM
    fall = next(
        s for s in narrative["scenarios"] if s["clause_id"] == "COVERAGE-1"
    )
    assert fall["max_payout_rub"] == 39500


def test_llm_hallucinated_clause_retried_then_ok(monkeypatch):
    bad = ValueNarrativeDraft(
        headline="Смартфон под защитой.",
        why_it_matters=[
            NarrativePoint(text="Выдуманный пункт.", clause_id="INVALID-999")
        ],
        scenarios=[],
        honest_exclusions=[
            NarrativeExclusionDraft(
                text="Кража на улице не покрывается.", clause_id="EXCLUSION-7"
            ),
            NarrativeExclusionDraft(
                text="Утеря не покрывается.", clause_id="EXCLUSION-8"
            ),
        ],
    )
    model = _ScriptedModel(structured=[bad, _valid_draft()])
    _patch_model(monkeypatch, model)

    result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    narrative = _narrative(result)
    assert result["llm_used"] is True
    assert "INVALID-999" not in narrative["clause_ids"]
    # повтор получает подсказку самопроверки
    assert "INVALID-999" in model.calls[1][1].content


def test_llm_two_bad_answers_fall_back(monkeypatch, caplog):
    bad = ValueNarrativeDraft(
        headline="Выдуманное число 80 000 ₽.",
        why_it_matters=[],
        scenarios=[],
        honest_exclusions=[],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    with caplog.at_level("WARNING"):
        result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    narrative = _narrative(result)
    assert "error" not in result["response"]
    assert result["llm_used"] is False
    assert "LLM failed after 2 attempts" in caplog.text
    assert {e["clause_id"] for e in narrative["honest_exclusions"]} == (
        _expected_exclusions()
    )
    assert (_expected_scenarios() | _expected_exclusions()).issubset(
        set(narrative["clause_ids"])
    )


def test_llm_missing_exclusion_falls_back(monkeypatch):
    bad = ValueNarrativeDraft(
        headline="Смартфон под защитой.",
        why_it_matters=[
            NarrativePoint(
                text="Кража на улице не покрывается.", clause_id="EXCLUSION-7"
            )
        ],
        scenarios=[],
        honest_exclusions=[
            NarrativeExclusionDraft(
                text="Кража на улице не покрывается.", clause_id="EXCLUSION-7"
            )
        ],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    assert result["llm_used"] is False
    assert {e["clause_id"] for e in _narrative(result)["honest_exclusions"]} == (
        _expected_exclusions()
    )


def test_llm_invented_number_falls_back(monkeypatch):
    bad = ValueNarrativeDraft(
        headline="Вернём 80 000 ₽ за падение.",
        why_it_matters=[NarrativePoint(text="До 80 000 ₽.", clause_id="COVERAGE-1")],
        scenarios=[
            NarrativeScenarioDraft(
                title="Падение", text="До 80 000 ₽.", clause_id="COVERAGE-1"
            )
        ],
        honest_exclusions=[
            NarrativeExclusionDraft(
                text="Кража на улице не покрывается.", clause_id="EXCLUSION-7"
            ),
            NarrativeExclusionDraft(
                text="Утеря не покрывается.", clause_id="EXCLUSION-8"
            ),
        ],
    )
    model = _ScriptedModel(structured=[bad, bad])
    _patch_model(monkeypatch, model)

    result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    assert result["llm_used"] is False
    assert "error" not in result["response"]


def test_fallback_without_llm(monkeypatch):
    monkeypatch.setattr(llm_module, "get_chat_model", lambda: None)

    result = _run(VALUE_NARRATIVE, "/v1/value-narrative")
    narrative = _narrative(result)
    assert "error" not in result["response"]
    assert result["llm_used"] is False
    assert narrative["headline"]
    assert {e["clause_id"] for e in narrative["honest_exclusions"]} == (
        _expected_exclusions()
    )
    assert (_expected_scenarios() | _expected_exclusions()).issubset(
        set(narrative["clause_ids"])
    )


def test_validator_numbers_ignores_law_refs():
    assert validate_numbers(["См. П. 3.4, вернём 39 500 ₽"], [39500], [80]) == []


def test_validator_numbers_catches_large_invented():
    assert validate_numbers(["Вернём 80000 ₽"], [39500], [80]) != []


def test_validator_extracts_percent_and_ignores_years():
    assert extract_numbers("80%") == [(80, "%")]
    assert extract_numbers("в 2026 году") == []

