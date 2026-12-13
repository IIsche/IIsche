# -*- coding: utf-8 -*-
"""Ядро заглушки ИИ-агента: чистые детерминированные функции трёх операций
Agent API v1 (docs/agent-contract.md). HTTP-обёртка — в app.py.

Тестовые хуки:
- customer.name, начинающееся с "FAIL", — операция issue-policy явно возвращает
  failed (проверка ветки POLICY_ISSUANCE_FAILED без изменения контракта).
"""
import hashlib
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=5))  # Екатеринбург, UTC+5


def _now_iso() -> str:
    return datetime.now(TZ).isoformat()


def _error(request_id: str, code: str, message: str) -> dict:
    return {"request_id": request_id, "error": {"code": code, "message": message}}


def recommend_policy(payload: dict) -> dict:
    request_id = payload.get("request_id")
    if not request_id:
        return _error("unknown", "INVALID_PRODUCT_CONTEXT", "Отсутствует request_id")

    items = payload.get("items") or []
    available = payload.get("available_insurance_products") or []
    categories = {i.get("category") for i in items if isinstance(i, dict)}

    chosen = None
    for product in available:
        applicable = set(product.get("applicable_categories") or [])
        if categories and categories.issubset(applicable):
            chosen = product
            break
    if chosen is None and available:
        chosen = available[0]
    if chosen is None:
        return _error(request_id, "UNKNOWN_INSURANCE_PRODUCT", "Нет доступных страховых продуктов")

    names = ", ".join(i.get("name", "товар") for i in items[:3])
    return {
        "request_id": request_id,
        "recommendation": {
            "insurance_product_id": chosen["id"],
            "reason": f"Товары ({names}) относятся к категориям с повышенным риском случайного повреждения; подходит продукт «{chosen['name']}».",
            "applicable": True,
        },
    }


def explain_coverage(payload: dict) -> dict:
    request_id = payload.get("request_id")
    if not request_id:
        return _error("unknown", "INVALID_PRODUCT_CONTEXT", "Отсутствует request_id")

    rules = payload.get("coverage_rules") or []
    covered = [r for r in rules if r.get("type") == "coverage"]

    covered_bits = "; ".join(
        f"{(r.get('text') or '').split(': ', 1)[-1]} — выплата {r.get('payout_percent')}%"
        for r in covered[:6]
    )
    summary = [
        f"Полис покрывает: {covered_bits}.",
        "Кража из дома или офиса покрывается полностью; кража на улице и в транспорте — нет (П. 3.4).",
        "Утеря устройства не является страховым случаем (П. 3.5).",
        "Износ, программные сбои и небрежное обращение не покрываются (П. 3.6–3.8).",
        "Сумма выплаты не превышает страховую сумму, указанную в полисе.",
    ]
    return {
        "request_id": request_id,
        "explanation": {
            "summary": summary,
            "clause_ids": [r["clause_id"] for r in rules if r.get("clause_id")],
        },
    }


def check_coverage(payload: dict) -> dict:
    """Упрощённая проверка покрытия: summary/clause_ids без вложенности."""
    data = explain_coverage(payload)
    if "error" in data:
        return data
    explanation = data.get("explanation") or {}
    return {
        "request_id": data.get("request_id"),
        "summary": explanation.get("summary", []),
        "clause_ids": explanation.get("clause_ids", []),
        "source": "stub",
    }


def issue_policy(payload: dict) -> dict:
    request_id = payload.get("request_id")
    operation_id = payload.get("operation_id")
    if not request_id or not operation_id:
        return _error(request_id or "unknown", "INVALID_PRODUCT_CONTEXT", "Отсутствует request_id или operation_id")

    offer = payload.get("offer") or {}
    customer = payload.get("customer") or {}
    if not offer.get("insurance_product_id") or offer.get("premium") is None:
        return _error(request_id, "INVALID_PRODUCT_CONTEXT", "Неполный оффер в запросе на выпуск")

    # Тестовый хук: явный отказ при имени, начинающемся с FAIL.
    if str(customer.get("name", "")).upper().startswith("FAIL"):
        return {
            "request_id": request_id,
            "operation_id": operation_id,
            "result": {
                "status": "failed",
                "error_code": "POLICY_TERMS_UNAVAILABLE",
                "message": "Не удалось подтвердить актуальные условия страхования",
            },
        }

    digest = hashlib.sha256(operation_id.encode("utf-8")).hexdigest()
    number = f"POL-2026-{int(digest[:8], 16) % 900000 + 100000:06d}"
    return {
        "request_id": request_id,
        "operation_id": operation_id,
        "result": {
            "status": "issued",
            "policy_number": number,
            "issued_at": _now_iso(),
        },
    }
