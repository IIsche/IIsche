# -*- coding: utf-8 -*-
"""Данные полиса для тестов реестра и claims API."""

from copy import deepcopy

TERMS = [
    {
        "clause_id": "COVERAGE-1",
        "clause_text": "П. 2.1: Повреждение устройства в результате падения с высоты",
        "rule_type": "coverage",
        "risk_code": "FALL",
        "payout_percent": 80,
        "max_payout": 50000,
        "citation": "П. 2.1",
        "terms_version": "1.0.0",
    },
    {
        "clause_id": "COVERAGE-2",
        "clause_text": "П. 2.2: Повреждение в результате попадания жидкости",
        "rule_type": "coverage",
        "risk_code": "LIQUID",
        "payout_percent": 70,
        "max_payout": 50000,
        "citation": "П. 2.2",
        "terms_version": "1.0.0",
    },
    {
        "clause_id": "EXCLUSION-7",
        "clause_text": "П. 3.4: Кража вне места хранения не покрывается",
        "rule_type": "exclusion",
        "risk_code": "THEFT_STREET",
        "citation": "П. 3.4",
        "terms_version": "1.0.0",
    },
    {
        "clause_id": "LIMIT-1",
        "clause_text": "Сумма выплаты не превышает страховую сумму",
        "rule_type": "limit",
        "citation": "LIMIT-1",
        "terms_version": "1.0.0",
    },
    {
        "clause_id": "EXCLUSION-0",
        "clause_text": "События вне срока страхования не покрываются",
        "rule_type": "exclusion",
        "citation": "EXCLUSION-0",
        "terms_version": "1.0.0",
    },
]


def policy_payload(**overrides) -> dict:
    payload = {
        "id": "policy-001",
        "policy_number": "POL-2026-000001",
        "order_id": "order-001",
        "insurance_product_id": "device-protection",
        "status": "issued",
        "premium": 270,
        "coverage_amount": 10000,
        "starts_at": "2026-01-01T00:00:00+05:00",
        "ends_at": "2026-12-31T23:59:59+05:00",
        "terms_version": "1.0.0",
        "insured_item_price": 10000,
        "purchased_at": "2026-01-01",
        "franchise": {"type": "fixed", "value": "0"},
        "wear": {"rate_per_month": "0", "min_residual": "1"},
        "terms": deepcopy(TERMS),
    }
    payload.update(overrides)
    return payload


def claim_payload(**overrides) -> dict:
    payload = {
        "policy_id": "policy-001",
        "risk_code": "FALL",
        "occurred_at": "2026-06-01T12:00:00+05:00",
        "damage_amount": "10000.00",
        "description": "Разбит экран",
    }
    payload.update(overrides)
    return payload
