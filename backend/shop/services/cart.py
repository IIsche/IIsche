# -*- coding: utf-8 -*-
"""Сервис корзины (docs/data-model.md § 4–5).

- один товар не дублируется: повторное добавление увеличивает quantity;
- unit_price фиксируется как снимок при добавлении (ADR-5);
- состав корзины хэшируется для инвалидации офферов.
"""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import now_tz
from ..errors import (
    cart_already_checked_out,
    cart_not_found,
    item_not_found,
)
from ..models import Cart, CartItem, Product


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def create_cart(session: Session) -> Cart:
    now = now_tz().isoformat()
    cart = Cart(id=new_id("cart"), status="active", created_at=now, updated_at=now)
    session.add(cart)
    session.commit()
    return cart


def get_cart(session: Session, cart_id: str) -> Cart:
    cart = session.scalar(select(Cart).where(Cart.id == cart_id))
    if cart is None:
        raise cart_not_found()
    return cart


def get_cart_items(session: Session, cart_id: str) -> list[CartItem]:
    return list(session.scalars(select(CartItem).where(CartItem.cart_id == cart_id)))


def items_total(items: list[CartItem]) -> int:
    return sum(item.unit_price * item.quantity for item in items)


def cart_to_dict(
    cart: Cart, items: list[CartItem], products: dict[str, Product]
) -> dict:
    return {
        "id": cart.id,
        "status": cart.status,
        "items": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "name": products[item.product_id].name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.unit_price * item.quantity,
            }
            for item in items
        ],
        "items_total": items_total(items),
    }


def add_item(
    session: Session, cart_id: str, product_id: str, quantity: int
) -> tuple[Cart, list[CartItem]]:
    cart = get_cart(session, cart_id)
    if cart.status != "active":
        raise cart_already_checked_out()
    product = session.scalar(
        select(Product).where(Product.id == product_id, Product.is_active.is_(True))
    )
    if product is None:
        from ..errors import product_not_found

        raise product_not_found()

    items = get_cart_items(session, cart_id)
    for item in items:
        if item.product_id == product_id:
            item.quantity += quantity
            cart.updated_at = now_tz().isoformat()
            session.commit()
            return cart, get_cart_items(session, cart_id)

    session.add(
        CartItem(
            id=new_id("item"),
            cart_id=cart_id,
            product_id=product_id,
            quantity=quantity,
            unit_price=product.price,
        )
    )
    cart.updated_at = now_tz().isoformat()
    session.commit()
    return cart, get_cart_items(session, cart_id)


def patch_item(session: Session, cart_id: str, item_id: str, quantity: int):
    cart = get_cart(session, cart_id)
    if cart.status != "active":
        raise cart_already_checked_out()
    item = session.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id)
    )
    if item is None:
        raise item_not_found()
    item.quantity = quantity
    cart.updated_at = now_tz().isoformat()
    session.commit()
    return cart, get_cart_items(session, cart_id)


def remove_item(session: Session, cart_id: str, item_id: str):
    cart = get_cart(session, cart_id)
    item = session.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id)
    )
    if item is None:
        raise item_not_found()
    session.delete(item)
    cart.updated_at = now_tz().isoformat()
    session.commit()
    return cart, get_cart_items(session, cart_id)


def cart_snapshot_hash(items: list[CartItem]) -> str:
    """Хэш состава корзины: изменение позиций/количества/цен делает оффер устаревшим."""
    canonical = ";".join(
        sorted(f"{i.product_id}:{i.quantity}:{i.unit_price}" for i in items)
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def require_active_cart_with_items(session: Session, cart_id: str):
    cart = get_cart(session, cart_id)
    if cart.status == "checked_out":
        raise cart_already_checked_out()
    items = get_cart_items(session, cart_id)
    if not items:
        from ..errors import cart_is_empty

        raise cart_is_empty()
    return cart, items


def load_products_map(session: Session, items: list[CartItem]) -> dict[str, Product]:
    ids = {i.product_id for i in items}
    rows = session.scalars(select(Product).where(Product.id.in_(ids))) if ids else []
    return {p.id: p for p in rows}
