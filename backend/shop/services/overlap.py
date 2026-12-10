# -*- coding: utf-8 -*-
"""Проверка «а не платите ли вы дважды».

Идея «детектора дублей» полезна, но только если предупреждения опираются на
факты, которые у магазина действительно есть. Поэтому источники здесь такие:

* `Product.warranty_months` — гарантия производителя уже в каталоге;
* выпущенные полисы магазина по тому же контакту покупателя (`Order` →
  `Policy`) — видно, что устройство уже застраховано и до какой даты;
* разрыв между ценой товара и страховой суммой продукта (`LIMIT-1`) —
  главный источник разочарования «я думал, мне вернут всю стоимость».

Список рисков «у клиента уже есть покрытие» из внешней системы (банк,
производитель) здесь намеренно не используется: таких данных в контуре нет,
и предупреждение на их основе было бы выдумкой.

Все предупреждения — структурированные (code + поля + message), чтобы
фронтенд мог показывать баннеры, не разбирая текст.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import now_tz
from ..models import CartItem, Order, OrderItem, Policy, Product


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=now_tz().tzinfo)


def _active_policies(session: Session, contact: str) -> list[tuple[Policy, Order]]:
    rows = session.execute(
        select(Policy, Order)
        .join(Order, Order.id == Policy.order_id)
        .where(Order.customer_contact == contact, Policy.status == "issued")
    ).all()
    now = now_tz()
    active: list[tuple[Policy, Order]] = []
    for policy, order in rows:
        ends_at = _parse_dt(policy.ends_at)
        if ends_at is None or ends_at > now:
            active.append((policy, order))
    return active


def _order_product_ids(session: Session, order_id: str) -> set[str]:
    return set(
        session.scalars(
            select(OrderItem.product_id).where(OrderItem.order_id == order_id)
        )
    )


def detect_overlaps(
    session: Session,
    items: list[CartItem],
    products: dict[str, Product],
    contact: str | None = None,
    coverage_amount: int | None = None,
) -> list[dict]:
    """Список предупреждений к страховому офферу (пустой = предупреждать не о чем)."""
    warnings: list[dict] = []
    seen_products: set[str] = set()

    for item in items:
        product = products.get(item.product_id)
        if product is None or product.id in seen_products:
            continue
        seen_products.add(product.id)

        if (product.warranty_months or 0) > 0:
            warnings.append(
                {
                    "code": "MANUFACTURER_WARRANTY",
                    "product_id": product.id,
                    "product_name": product.name,
                    "warranty_months": product.warranty_months,
                    "message": (
                        f"У товара «{product.name}» уже есть гарантия производителя "
                        f"{product.warranty_months} мес. Она покрывает "
                        "заводские дефекты, "
                        "но не падение, жидкость, кражу и другие "
                        "случайные повреждения — "
                        "полис дополняет гарантию, а не дублирует её."
                    ),
                }
            )

        if coverage_amount is not None and item.unit_price > coverage_amount:
            warnings.append(
                {
                    "code": "COVERAGE_BELOW_PRICE",
                    "product_id": product.id,
                    "product_name": product.name,
                    "price": item.unit_price,
                    "coverage_amount": coverage_amount,
                    "message": (
                        f"Цена товара {item.unit_price} ₽ выше страховой суммы "
                        f"{coverage_amount} ₽: при полной гибели выплата ограничена "
                        f"{coverage_amount} ₽ (LIMIT-1)."
                    ),
                }
            )

    if not contact:
        return warnings

    cart_product_ids = {item.product_id for item in items}
    already_reported: set[str] = set()
    for policy, order in _active_policies(session, contact):
        insured = _order_product_ids(session, order.id) & cart_product_ids
        insured -= already_reported
        if not insured:
            continue
        already_reported |= insured
        ends_at = _parse_dt(policy.ends_at)
        warnings.append(
            {
                "code": "ALREADY_INSURED",
                "product_ids": sorted(insured),
                "policy_id": policy.id,
                "policy_number": policy.policy_number,
                "valid_until": policy.ends_at,
                "message": (
                    f"По этому товару уже действует полис "
                    f"{policy.policy_number or policy.id} до "
                    f"{ends_at.date().isoformat() if ends_at else policy.ends_at}. "
                    "Вторая страховка на тот же риск не нужна."
                ),
            }
        )

    return warnings
