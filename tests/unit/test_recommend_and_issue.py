"""Тесты для узлов recommend_policy и issue_policy.

issue_policy использует SQLite через env-переменную AGENT_DB_PATH —
каждый тест изолирован через monkeypatch.setenv + tmp_path.
"""

import pytest

from backend.agent.nodes.handlers import issue_policy, recommend_policy
from backend.agent.schemas import (
    IssuePolicyRequest,
    RecommendPolicyRequest,
)


# ---------------------------------------------------------------------------
# recommend_policy
# ---------------------------------------------------------------------------


def _recommend_request(
    items: list[dict],
    products: list[dict],
    request_id: str = "req-001",
) -> RecommendPolicyRequest:
    return RecommendPolicyRequest(
        request_id=request_id,
        cart_id="cart-001",
        items=items,
        available_insurance_products=products,
    )


def test_recommend_policy_matches_by_category():
    request = _recommend_request(
        items=[
            {
                "product_id": "prod-001",
                "name": "Смартфон Aurora X5",
                "category": "smartphones",
                "price": 8999,
                "risk_factors": ["FALL", "LIQUID", "MECHANICAL"],
            }
        ],
        products=[
            {
                "id": "device-protection",
                "name": "Защита техники",
                "applicable_categories": ["smartphones", "laptops"],
            }
        ],
    )
    result = recommend_policy({"validated": request})

    rec = result["response"]["recommendation"]
    assert rec["insurance_product_id"] == "device-protection"
    assert rec["applicable"] is True
    assert "Смартфон Aurora X5" in rec["reason"]
    assert "FALL" in rec["reason"]
    assert "device-protection" not in rec["reason"]  # id не светим в тексте


def test_recommend_policy_no_match():
    request = _recommend_request(
        items=[
            {
                "product_id": "prod-002",
                "name": "Книга",
                "category": "books",
                "price": 500,
                "risk_factors": [],
            }
        ],
        products=[
            {
                "id": "device-protection",
                "name": "Защита техники",
                "applicable_categories": ["smartphones", "laptops"],
            }
        ],
    )
    result = recommend_policy({"validated": request})

    rec = result["response"]["recommendation"]
    assert rec["applicable"] is False
    assert rec["insurance_product_id"] == ""
    assert "нет подходящего" in rec["reason"].lower()


def test_recommend_policy_empty_products():
    request = _recommend_request(
        items=[
            {
                "product_id": "prod-001",
                "name": "Смартфон",
                "category": "smartphones",
                "price": 8999,
                "risk_factors": ["FALL"],
            }
        ],
        products=[],
    )
    result = recommend_policy({"validated": request})
    assert result["response"]["recommendation"]["applicable"] is False


# ---------------------------------------------------------------------------
# issue_policy
# ---------------------------------------------------------------------------


def _issue_request(
    operation_id: str, request_id: str = "req-002"
) -> IssuePolicyRequest:
    return IssuePolicyRequest(
        request_id=request_id,
        operation_id=operation_id,
        offer={
            "id": "offer-001",
            "insurance_product_id": "device-protection",
            "premium": 270,
            "coverage_amount": 50000,
            "coverage_period_days": 365,
            "terms_version": "1.0.0",
        },
        insured_item={
            "product_id": "prod-001",
            "name": "Смартфон Aurora X5",
            "price": 8999,
        },
        customer={"name": "Иван Петров", "contact": "ivan@example.com"},
    )


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    """Изолированная БД для каждого теста."""
    db_path = tmp_path / "test_agent.sqlite"
    monkeypatch.setenv("AGENT_DB_PATH", str(db_path))
    return db_path


def test_issue_policy_first_call_returns_issued(isolated_db):
    request = _issue_request("op-001")
    result = issue_policy({"validated": request})

    res = result["response"]["result"]
    assert res["status"] == "issued"
    assert res["policy_number"].startswith("POL-")
    assert res["policy_number"].endswith("000001")
    assert res["issued_at"]  # ISO-строка


def test_issue_policy_idempotent_by_operation_id(isolated_db):
    """Повтор с тем же operation_id возвращает ТОТ ЖЕ ответ, без второй записи."""
    request = _issue_request("op-001")

    first = issue_policy({"validated": request})["response"]
    second = issue_policy({"validated": request})["response"]

    assert first == second
    assert first["result"]["policy_number"] == second["result"]["policy_number"]

    # В БД — ровно одна запись
    import sqlite3

    with sqlite3.connect(isolated_db) as conn:
        count = conn.execute("SELECT COUNT(*) FROM issued_policies").fetchone()[0]
    assert count == 1


def test_issue_policy_different_operations_get_new_numbers(isolated_db):
    r1 = issue_policy({"validated": _issue_request("op-001")})["response"]
    r2 = issue_policy({"validated": _issue_request("op-002")})["response"]

    assert r1["result"]["policy_number"] != r2["result"]["policy_number"]
    assert r1["result"]["policy_number"].endswith("000001")
    assert r2["result"]["policy_number"].endswith("000002")


def test_issue_policy_db_error_returns_failed(monkeypatch, tmp_path):
    """Ошибка БД -> честный failed, а не 500/timeout."""
    # Указываем путь в несуществующую директорию -> sqlite3 не сможет открыть
    bad_dir = tmp_path / "does_not_exist" / "nested"
    monkeypatch.setenv("AGENT_DB_PATH", str(bad_dir / "agent.sqlite"))

    request = _issue_request("op-err")
    result = issue_policy({"validated": request})

    res = result["response"]["result"]
    assert res["status"] == "failed"
    assert res["error_code"] == "POLICY_ISSUANCE_FAILED"
