# -*- coding: utf-8 -*-
"""Сервис полисов (docs/architecture.md): оффер, объяснение покрытия,
валидация ответов агента.

Премия считается детерминированно на backend (ADR-3):
PERCENT_OF_PRODUCT_PRICE, округление до целых рублей ROUND_HALF_UP.
"""
import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent_client import (
    AgentClient,
    AgentError,
    AgentInvalidResponse,
    AgentTimeout,
    AgentUnavailable,
)
from ..config import Settings, now_tz
from ..errors import (
    agent_timeout,
    agent_unavailable,
    cart_is_empty,
    invalid_agent_response,
    offer_not_found,
    offer_outdated,
    validation_error,
)
from ..models import (
    Cart,
    CartItem,
    CoverageRule,
    InsuranceOffer,
    InsuranceProduct,
    Product,
)
from . import catalog
from .cart import cart_snapshot_hash, get_cart, get_cart_items, items_total, new_id


def calc_premium(items_total_rub: int, percent: int) -> int:
    """3% от суммы корзины, округление до целых рублей (пример контракта: 8999 -> 270)."""
    raw = Decimal(items_total_rub) * Decimal(percent) / Decimal(100)
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def get_offer(session: Session, offer_id: str) -> InsuranceOffer:
    offer = session.scalar(select(InsuranceOffer).where(InsuranceOffer.id == offer_id))
    if offer is None:
        raise offer_not_found()
    return offer


def offer_to_dict(offer: InsuranceOffer) -> dict:
    return {
        "id": offer.id,
        "insurance_product_id": offer.insurance_product_id,
        "premium": offer.premium,
        "coverage_amount": offer.coverage_amount,
        "coverage_period_days": 365,
        "terms_version": offer.terms_version,
        "status": offer.status,
        "expires_at": offer.expires_at,
    }


def validate_recommendation(
    session: Session, recommendation: dict, items: list[CartItem], products: dict[str, Product]
) -> None:
    """Backend не слепо принимает выбор агента (docs/agent-contract.md § 1):
    продукт существует, активен, покрывает категории всех товаров корзины."""
    insurance = catalog.get_insurance_product(session)
    if recommendation.get("insurance_product_id") != insurance.id:
        raise validation_error(
            "Агент рекомендовал неизвестный страховой продукт",
            {"agent_error": "UNKNOWN_INSURANCE_PRODUCT"},
        )
    applicable = set(insurance.applicable_categories or [])
    categories = {products[i.product_id].category for i in items}
    if not categories.issubset(applicable):
        raise validation_error(
            "Рекомендованный продукт не покрывает категории товаров корзины",
            {"agent_error": "INVALID_PRODUCT_CONTEXT"},
        )


def create_offer(
    session: Session, settings: Settings, agent: AgentClient, cart_id: str
) -> tuple[InsuranceOffer, int]:
    cart = get_cart(session, cart_id)
    items = get_cart_items(session, cart_id)
    if not items:
        raise cart_is_empty()
    insurance = catalog.get_insurance_product(session)
    products = {p.id: p for p in session.scalars(select(Product).where(Product.id.in_({i.product_id for i in items})))}

    # Операция 1 контракта: агент подбирает продукт, backend проверяет выбор.
    payload = {
        "cart_id": cart_id,
        "customer_context": {"test_scenario": "standard"},
        "items": [
            {
                "product_id": i.product_id,
                "name": products[i.product_id].name,
                "category": products[i.product_id].category,
                "price": i.unit_price,
                "attributes": products[i.product_id].attributes or {},
                "risk_factors": [r["code"] for r in (products[i.product_id].risk_factors or [])],
            }
            for i in items
        ],
        "available_insurance_products": [
            {
                "id": insurance.id,
                "name": insurance.name,
                "applicable_categories": insurance.applicable_categories,
            }
        ],
    }
    try:
        recommendation = agent.recommend_policy(payload)
    except AgentTimeout as exc:
        raise agent_timeout({"agent_error": "AGENT_TIMEOUT"}) from exc
    except AgentInvalidResponse as exc:
        raise invalid_agent_response(
            {"agent_error": "INVALID_RESPONSE_SCHEMA"}
        ) from exc
    except AgentUnavailable as exc:
        raise agent_unavailable({"agent_error": str(exc)}) from exc
    except AgentError as exc:
        if exc.code == "INVALID_RESPONSE_SCHEMA":
            raise invalid_agent_response(
                {"agent_error": exc.code, "message": exc.message}
            ) from exc
        raise agent_unavailable(
            {"agent_error": exc.code, "message": exc.message}
        ) from exc
    validate_recommendation(session, recommendation, items, products)

    total = items_total(items)
    premium = calc_premium(total, insurance.premium_percent)

    now = now_tz()
    offer = InsuranceOffer(
        id=new_id("offer"),
        cart_id=cart_id,
        insurance_product_id=insurance.id,
        cart_snapshot_hash=cart_snapshot_hash(items),
        premium=premium,
        coverage_amount=insurance.coverage_amount,
        terms_version=insurance.terms_version,
        status="offered",
        created_at=now.isoformat(),
        expires_at=(now + timedelta(minutes=settings.offer_ttl_minutes)).isoformat(),
    )
    session.add(offer)
    session.commit()
    return offer, total + premium


def validate_offer_for_checkout(
    session: Session, cart_id: str, items: list[CartItem], offer_id: str
) -> InsuranceOffer:
    offer = get_offer(session, offer_id)
    if offer.cart_id != cart_id:
        raise offer_not_found()
    if offer.status != "offered":
        from ..errors import offer_already_processed

        raise offer_already_processed()
    current_hash = cart_snapshot_hash(items)
    if offer.cart_snapshot_hash != current_hash:
        raise offer_outdated()
    if now_tz().isoformat() > offer.expires_at:
        offer.status = "expired"
        session.commit()
        raise offer_outdated()
    return offer


def validate_explanation(explanation: dict, rules: list[CoverageRule], settings: Settings) -> None:
    """Обязательная валидация backend (docs/agent-contract.md § операция 2):
    clause_ids — строгое подмножество переданных пунктов; непустой текст;
    лимит длины summary; запрет пунктов вне переданных условий."""
    allowed = {r.clause_id for r in rules}
    clause_ids = explanation.get("clause_ids", [])
    unknown = [c for c in clause_ids if c not in allowed]
    if unknown:
        raise validation_error(
            f"Агент вернул неизвестные пункты условий: {unknown}",
            {"agent_error": "INVALID_RESPONSE_SCHEMA", "unknown_clause_ids": unknown},
        )
    summary = explanation.get("summary", [])
    if not all(isinstance(s, str) and s.strip() for s in summary):
        raise validation_error("Агент вернул пустое объяснение", {"agent_error": "INVALID_RESPONSE_SCHEMA"})
    if len(summary) > settings.explanation_summary_limit:
        raise validation_error(
            f"Объяснение агента превышает лимит {settings.explanation_summary_limit} пунктов",
            {"agent_error": "INVALID_RESPONSE_SCHEMA"},
        )


def build_coverage_explanation(
    session: Session, settings: Settings, agent: AgentClient, product_id: str
) -> dict:
    """Карточка покрытия: backend передаёт агенту только утверждённые
    CoverageRule и валидирует ответ; хранит исходные правила сам."""
    product = catalog.get_product(session, product_id)
    insurance = catalog.get_insurance_product(session)
    rules = catalog.get_coverage_rules(session, insurance.terms_version)

    payload = {
        "product": {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "price": product.price,
        },
        "insurance_product": {
            "id": insurance.id,
            "name": insurance.name,
            "terms_version": insurance.terms_version,
        },
        "coverage_rules": [
            {
                "clause_id": r.clause_id,
                "type": r.rule_type,
                **({"risk_code": r.risk_code} if r.risk_code else {}),
                **({"payout_percent": r.payout_percent} if r.payout_percent is not None else {}),
                "text": f"{r.citation}: {r.clause_text}" if r.citation else r.clause_text,
            }
            for r in rules
        ],
    }
    try:
        explanation = agent.explain_coverage(payload)
    except AgentTimeout as exc:
        raise agent_timeout(
            {"agent_error": "AGENT_TIMEOUT", "product_id": product.id}
        ) from exc
    except AgentInvalidResponse as exc:
        raise invalid_agent_response(
            {"agent_error": "INVALID_RESPONSE_SCHEMA", "product_id": product.id}
        ) from exc
    except AgentUnavailable as exc:
        raise agent_unavailable(
            {"agent_error": str(exc), "product_id": product.id}
        ) from exc
    except AgentError as exc:
        if exc.code == "INVALID_RESPONSE_SCHEMA":
            raise invalid_agent_response(
                {"agent_error": exc.code, "product_id": product.id}
            ) from exc
        raise agent_unavailable(
            {"agent_error": exc.code, "message": exc.message, "product_id": product.id}
        ) from exc

    validate_explanation(explanation, rules, settings)

    covered = [r for r in rules if r.rule_type == "coverage"]
    excluded = [r for r in rules if r.rule_type == "exclusion" and r.risk_code]
    return {
        "insurance_product_id": insurance.id,
        "insurance_product_name": insurance.name,
        "premium_rule": insurance.premium_rule,
        "premium_percent": insurance.premium_percent,
        "coverage_amount": insurance.coverage_amount,
        "coverage_period_days": insurance.coverage_period_days,
        "terms_version": insurance.terms_version,
        "agent_summary": explanation["summary"],
        "agent_clause_ids": explanation["clause_ids"],
        "summary": [
            f"{r.clause_text} (выплата {r.payout_percent}%, максимум {r.max_payout} ₽, {r.citation})."
            for r in covered
        ]
        + [
            f"{r.clause_text} ({r.citation})." if r.citation else f"{r.clause_text}."
            for r in excluded
        ],
        "clauses": [catalog.rule_to_dict(r) for r in rules],
    }


# ---------------------------------------------------------------------------
# /check-coverage: агент + template fallback (<3 с)
# ---------------------------------------------------------------------------


def _rule_payload(rule: CoverageRule) -> dict:
    text = f"{rule.citation}: {rule.clause_text}" if rule.citation else rule.clause_text
    data = {
        "clause_id": rule.clause_id,
        "type": rule.rule_type,
        "text": text,
    }
    if rule.risk_code:
        data["risk_code"] = rule.risk_code
    if rule.payout_percent is not None:
        data["payout_percent"] = rule.payout_percent
    if rule.max_payout is not None:
        data["max_payout"] = rule.max_payout
    return data


def _template_coverage(rules: list[CoverageRule], max_items: int) -> tuple[list[str], list[str]]:
    """Детерминированный fallback: те же правила, без вызова агента."""
    groups = {"exclusion": [], "limit": [], "coverage": []}
    for rule in rules:
        groups.setdefault(rule.rule_type, []).append(rule)

    summary: list[str] = []
    for rule in groups["exclusion"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Не покрывается: {rule.clause_text}")
    for rule in groups["limit"]:
        if len(summary) >= max_items:
            break
        summary.append(f"Ограничение: {rule.clause_text}")
    for rule in groups["coverage"]:
        if len(summary) >= max_items:
            break
        payout = f", выплата {rule.payout_percent}%" if rule.payout_percent is not None else ""
        summary.append(f"Покрытие: {rule.clause_text}{payout}.")
    return summary, [rule.clause_id for rule in rules]


def _validate_coverage_result(result: dict, rules: list[CoverageRule]) -> None:
    summary = result.get("summary")
    clause_ids = result.get("clause_ids")
    if (
        not isinstance(summary, list)
        or not summary
        or any(not isinstance(s, str) or not s.strip() for s in summary)
        or not isinstance(clause_ids, list)
    ):
        raise AgentInvalidResponse("check-coverage: пустой или некорректный ответ")
    allowed = {rule.clause_id for rule in rules}
    unknown = [cid for cid in clause_ids if cid not in allowed]
    if unknown:
        raise AgentInvalidResponse(
            f"check-coverage: неизвестные clause_id {unknown}"
        )


def _coverage_response(
    *,
    request_id: str,
    product: Product,
    insurance: InsuranceProduct,
    rules: list[CoverageRule],
    summary: list[str],
    clause_ids: list[str],
    source: str,
    fallback: bool,
    fallback_reason: str | None = None,
) -> dict:
    response = {
        "request_id": request_id,
        "product_id": product.id,
        "insurance_product_id": insurance.id,
        "terms_version": insurance.terms_version,
        "summary": summary,
        "clause_ids": clause_ids,
        "source": source,
        "fallback": fallback,
        "rules_count": len(rules),
    }
    if fallback_reason:
        response["fallback_reason"] = fallback_reason
    return response


def check_coverage(
    session: Session,
    settings: Settings,
    agent: AgentClient,
    product_id: str,
    *,
    allow_fallback: bool = False,
    request_id: str | None = None,
) -> dict:
    """Проверка покрытия через агент; при таймауте/невалидном ответе — шаблон.

    ``allow_fallback=False`` (strict proxy) возвращает 408/422; ``True``
    (demo) всегда отдаёт template-based ответ с ``fallback=true``.
    """
    product = catalog.get_product(session, product_id)
    insurance = catalog.get_insurance_product(session)
    rules = catalog.get_coverage_rules(session, insurance.terms_version)
    rid = request_id or f"req-{uuid.uuid4().hex[:12]}"
    payload = {
        "request_id": rid,
        "product": {
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "price": product.price,
        },
        "insurance_product": {
            "id": insurance.id,
            "name": insurance.name,
            "terms_version": insurance.terms_version,
        },
        "coverage_rules": [_rule_payload(rule) for rule in rules],
        "max_items": settings.explanation_summary_limit,
    }

    def fallback(reason: str) -> dict:
        summary, clause_ids = _template_coverage(
            rules, settings.explanation_summary_limit
        )
        return _coverage_response(
            request_id=rid,
            product=product,
            insurance=insurance,
            rules=rules,
            summary=summary,
            clause_ids=clause_ids,
            source="template",
            fallback=True,
            fallback_reason=reason,
        )

    try:
        result = agent.check_coverage(payload)
        _validate_coverage_result(result, rules)
    except AgentTimeout as exc:
        if allow_fallback:
            return fallback("agent_timeout")
        raise agent_timeout(
            {"agent_error": "AGENT_TIMEOUT", "product_id": product.id}
        ) from exc
    except AgentInvalidResponse as exc:
        if allow_fallback:
            return fallback("invalid_response")
        raise invalid_agent_response(
            {"agent_error": "INVALID_RESPONSE_SCHEMA", "product_id": product.id}
        ) from exc
    except AgentError as exc:
        if exc.code == "INVALID_RESPONSE_SCHEMA":
            if allow_fallback:
                return fallback("invalid_response")
            raise invalid_agent_response(
                {"agent_error": "INVALID_RESPONSE_SCHEMA", "product_id": product.id}
            ) from exc
        raise agent_unavailable(
            {"agent_error": exc.code, "message": exc.message}
        ) from exc
    except AgentUnavailable as exc:
        raise agent_unavailable(
            {"agent_error": str(exc), "product_id": product.id}
        ) from exc

    return _coverage_response(
        request_id=rid,
        product=product,
        insurance=insurance,
        rules=rules,
        summary=result["summary"],
        clause_ids=result["clause_ids"],
        source=result.get("source", "agent"),
        fallback=False,
    )
