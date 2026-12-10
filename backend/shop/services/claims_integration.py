# -*- coding: utf-8 -*-
"""Связь выпущенных полисов магазина с claims-контуром.

Магазин и PolicyRegistry используют разные SQLite-схемы. Здесь создаётся
запись claims с теми же order_id/policy_id и неизменяемым снимком условий.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from insurance_core.coverage_rules import CoverageRule as ClaimsCoverageRule
from insurance_core.policy_registry import (
    PolicyCreate,
    PolicyOut,
    PolicyRegistry,
    RegistryError,
)

from ..errors import claims_sync_failed
from ..models import Order, OrderItem, Policy
from . import catalog


def _insured_item_price(session: Session, order_id: str) -> int:
    item = session.scalars(
        select(OrderItem).where(OrderItem.order_id == order_id)
    ).first()
    if item is None:
        raise ValueError(f"В заказе {order_id} нет позиций")
    return item.unit_price


def ensure_policy_registered(
    session: Session,
    registry: PolicyRegistry,
    order: Order,
    policy: Policy,
) -> PolicyOut | None:
    """Идемпотентно регистрирует issued-полис в claims-контуре.

    Повторный checkout может безопасно вызвать функцию повторно. Если первая
    попытка не удалась, заказ и полис остаются в магазине, а повтор с тем же
    Idempotency-Key повторяет синхронизацию.
    """
    if policy.status != "issued":
        return None

    try:
        existing = registry.get_policy(policy.id)
        if existing is not None:
            if existing.order_id != order.id:
                raise RegistryError(
                    "POLICY_ALREADY_EXISTS",
                    f"Полис {policy.id} уже связан с другим заказом",
                    {
                        "order_id": order.id,
                        "registry_order_id": existing.order_id,
                    },
                )
            return existing

        terms = [
            ClaimsCoverageRule(
                clause_id=rule.clause_id,
                clause_text=rule.clause_text,
                rule_type=rule.rule_type,
                risk_code=rule.risk_code,
                payout_percent=rule.payout_percent,
                max_payout=rule.max_payout,
                citation=rule.citation,
                terms_version=rule.terms_version,
            )
            for rule in catalog.get_coverage_rules(session, policy.terms_version)
        ]
        payload = PolicyCreate(
            id=policy.id,
            policy_number=policy.policy_number,
            order_id=order.id,
            insurance_product_id=policy.insurance_product_id,
            status="issued",
            premium=policy.premium,
            coverage_amount=policy.coverage_amount,
            starts_at=datetime.fromisoformat(policy.starts_at),
            ends_at=datetime.fromisoformat(policy.ends_at),
            terms_version=policy.terms_version,
            insured_item_price=_insured_item_price(session, order.id),
            purchased_at=datetime.fromisoformat(order.created_at).date(),
            terms=terms,
            external_operation_id=policy.external_operation_id,
            document_path=policy.document_path,
            error_code=policy.error_code,
            error_message=policy.error_message,
        )
        try:
            return registry.create_policy(payload)
        except RegistryError as exc:
            # При гонке допускаем только уже созданную запись для этого заказа.
            if exc.code != "POLICY_ALREADY_EXISTS":
                raise
            existing = registry.get_policy(policy.id)
            if existing is not None and existing.order_id == order.id:
                return existing
            raise
    except Exception as exc:
        raise claims_sync_failed(
            {"order_id": order.id, "policy_id": policy.id, "reason": str(exc)}
        ) from exc


__all__ = ["ensure_policy_registered"]
