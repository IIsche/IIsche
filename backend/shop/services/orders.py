# -*- coding: utf-8 -*-
"""Сервис заказов: checkout (B1-12) и выпуск полиса через агента (B1-13/14).

Транзакционно: Order + OrderItem (снимок), перевод корзины в checked_out,
смена статуса оффера. Выпуск полиса — после фиксации заказа: backend сохраняет
фактический результат (issued/failed) и не теряет заказ при сбое агента.
"""
from datetime import timedelta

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
    invalid_agent_response,
    policy_issuance_failed,
    validation_error,
)
from ..models import InsuranceOffer, Order, OrderItem, Policy
from ..schemas import CheckoutRequest
from insurance_core.policy_registry import PolicyRegistry
from . import catalog
from .claims_integration import ensure_policy_registered
from .cart import (
    get_cart_items,
    items_total,
    load_products_map,
    new_id,
)
from .insurance import validate_offer_for_checkout


def get_order(session: Session, order_id: str) -> Order:
    from ..errors import order_not_found

    order = session.scalar(select(Order).where(Order.id == order_id))
    if order is None:
        raise order_not_found()
    return order


def get_policy_by_order(session: Session, order_id: str) -> Policy | None:
    return session.scalar(select(Policy).where(Policy.order_id == order_id))


def get_policy(session: Session, policy_id: str) -> Policy:
    from ..errors import policy_not_found

    policy = session.scalar(select(Policy).where(Policy.id == policy_id))
    if policy is None:
        raise policy_not_found()
    return policy


def order_to_dict(session: Session, order: Order) -> dict:
    items = list(
        session.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
    )
    policy = get_policy_by_order(session, order.id)
    return {
        "id": order.id,
        "status": order.status,
        "cart_id": order.cart_id,
        "items_total": order.items_total,
        "policy_total": order.policy_total,
        "grand_total": order.grand_total,
        "customer": {"name": order.customer_name, "contact": order.customer_contact},
        "items": [
            {
                "product_id": item.product_id,
                "name": item.product_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in items
        ],
        "created_at": order.created_at,
        "policy": policy_to_dict(policy) if policy else None,
    }


def policy_to_dict(policy: Policy) -> dict:
    return {
        "id": policy.id,
        "policy_number": policy.policy_number,
        "status": policy.status,
        "premium": policy.premium,
        "coverage_amount": policy.coverage_amount,
        "starts_at": policy.starts_at,
        "ends_at": policy.ends_at,
        "terms_version": policy.terms_version,
        "issued_at": policy.issued_at,
        **({"error_code": policy.error_code, "error_message": policy.error_message}
           if policy.error_code else {}),
    }


def checkout(
    session: Session,
    settings: Settings,
    agent: AgentClient,
    registry: PolicyRegistry,
    body: CheckoutRequest,
    idempotency_key: str,
) -> tuple[dict, int]:
    """Возвращает (response_body, http_status). 200 — повтор с тем же ключом."""
    existing = session.scalar(select(Order).where(Order.idempotency_key == idempotency_key))
    if existing is not None:
        existing_policy = get_policy_by_order(session, existing.id)
        if existing_policy is not None:
            ensure_policy_registered(session, registry, existing, existing_policy)
        return {"order": order_to_dict(session, existing)}, 200

    from .cart import get_cart, get_cart_items

    cart = get_cart(session, body.cart_id)  # 404 CART_NOT_FOUND
    items = get_cart_items(session, body.cart_id)

    offer: InsuranceOffer | None = None
    policy_total = 0
    if body.offer_id:
        # Проверка оффера до блокировки корзины: повторное использование
        # оффера сообщается как OFFER_ALREADY_PROCESSED, а не CART_ALREADY_CHECKED_OUT.
        offer = validate_offer_for_checkout(session, body.cart_id, items, body.offer_id)
        if body.insurance_decision == "accepted":
            policy_total = offer.premium

    if cart.status == "checked_out":
        from ..errors import cart_already_checked_out

        raise cart_already_checked_out()
    if not items:
        from ..errors import cart_is_empty

        raise cart_is_empty()
    products = load_products_map(session, items)

    items_sum = items_total(items)
    now = now_tz().isoformat()

    order = Order(
        id=new_id("order"),
        cart_id=cart.id,
        status="created",
        items_total=items_sum,
        policy_total=policy_total,
        grand_total=items_sum + policy_total,
        customer_name=body.customer.name,
        customer_contact=body.customer.contact,
        idempotency_key=idempotency_key,
        created_at=now,
    )
    session.add(order)
    for item in items:
        session.add(
            OrderItem(
                id=new_id("oitem"),
                order_id=order.id,
                product_id=item.product_id,
                product_name=products[item.product_id].name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=item.unit_price * item.quantity,
            )
        )
    cart.status = "checked_out"
    if offer is not None:
        offer.status = "accepted" if body.insurance_decision == "accepted" else "declined"

    policy: Policy | None = None
    if offer is not None and body.insurance_decision == "accepted":
        insurance = catalog.get_insurance_product(session)
        starts_at = now_tz()
        policy = Policy(
            id=new_id("policy"),
            policy_number=None,
            order_id=order.id,
            insurance_product_id=insurance.id,
            status="issuing",
            premium=offer.premium,
            coverage_amount=offer.coverage_amount,
            starts_at=starts_at.isoformat(),
            ends_at=(starts_at + timedelta(days=insurance.coverage_period_days)).isoformat(),
            terms_version=offer.terms_version,
            external_operation_id=f"issue-{order.id}",
            created_at=now,
        )
        session.add(policy)

    session.commit()  # транзакция: заказ + позиции + корзина + оффер (+полис)

    if policy is None:
        order.status = "completed"
        session.commit()
        return {"order": order_to_dict(session, order)}, 201

    # --- Выпуск полиса через агента (синхронно, timeout 2.5 с) ---
    insured_item = items[0]
    payload = {
        "operation_id": policy.external_operation_id,
        "offer": {
            "id": offer.id,
            "insurance_product_id": offer.insurance_product_id,
            "premium": offer.premium,
            "coverage_amount": offer.coverage_amount,
            "coverage_period_days": insurance.coverage_period_days,
            "terms_version": offer.terms_version,
        },
        "insured_item": {
            "product_id": insured_item.product_id,
            "name": products[insured_item.product_id].name,
            "price": insured_item.unit_price,
        },
        "customer": {"name": order.customer_name, "contact": order.customer_contact},
    }
    try:
        result = agent.issue_policy(payload)
    except AgentTimeout as exc:
        policy.status = "failed"
        policy.error_code = "AGENT_TIMEOUT"
        policy.error_message = str(exc)
        order.status = "completed"
        session.commit()
        raise agent_timeout(
            {"order_id": order.id, "policy_id": policy.id, "agent_error": "AGENT_TIMEOUT"}
        ) from exc
    except AgentInvalidResponse as exc:
        policy.status = "failed"
        policy.error_code = "INVALID_RESPONSE_SCHEMA"
        policy.error_message = str(exc)
        order.status = "completed"
        session.commit()
        raise invalid_agent_response(
            {
                "order_id": order.id,
                "policy_id": policy.id,
                "agent_error": "INVALID_RESPONSE_SCHEMA",
            }
        ) from exc
    except AgentUnavailable as exc:
        policy.status = "failed"
        policy.error_code = "AGENT_UNAVAILABLE"
        policy.error_message = str(exc)
        order.status = "completed"
        session.commit()
        raise agent_unavailable(
            {"order_id": order.id, "policy_id": policy.id, "agent_error": str(exc)}
        )
    except AgentError as exc:
        policy.status = "failed"
        policy.error_code = exc.code
        policy.error_message = exc.message
        order.status = "completed"
        session.commit()
        if exc.code == "INVALID_RESPONSE_SCHEMA":
            raise invalid_agent_response(
                {
                    "order_id": order.id,
                    "policy_id": policy.id,
                    "agent_error": exc.code,
                }
            ) from exc
        raise policy_issuance_failed(
            {"order_id": order.id, "policy_id": policy.id, "agent_error": exc.code}
        )

    if result["status"] == "issued":
        policy.status = "issued"
        policy.policy_number = result.get("policy_number")
        policy.issued_at = result.get("issued_at") or now_tz().isoformat()
        order.status = "completed"
        session.commit()
        ensure_policy_registered(session, registry, order, policy)
        return {"order": order_to_dict(session, order), "policy": policy_to_dict(policy)}, 201

    # Явный отказ агента (status == "failed")
    policy.status = "failed"
    policy.error_code = result.get("error_code", "POLICY_ISSUANCE_FAILED")
    policy.error_message = result.get("message", "Агент отклонил выпуск полиса")
    order.status = "completed"
    session.commit()
    raise policy_issuance_failed(
        {
            "order_id": order.id,
            "policy_id": policy.id,
            "agent_error": policy.error_code,
        }
    )
