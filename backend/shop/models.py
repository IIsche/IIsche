# -*- coding: utf-8 -*-
"""Таблицы SQLite по docs/data-model.md v1.0.

Деньги — целые рубли (int), валюта отдельным полем. Даты — ISO 8601 с tz.
JSON-поля (attributes, risk_factors, applicable_categories) хранятся как текст.
"""

from sqlalchemy import JSON, Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    manufacturer: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    warranty_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    risk_factors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class InsuranceProduct(Base):
    __tablename__ = "insurance_products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_categories: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    premium_rule: Mapped[str] = mapped_column(String(50), nullable=False)
    premium_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_period_days: Mapped[int] = mapped_column(Integer, nullable=False)
    terms_version: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CoverageRule(Base):
    __tablename__ = "coverage_rules"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    insurance_product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    clause_id: Mapped[str] = mapped_column(String(40), nullable=False)
    clause_text: Mapped[str] = mapped_column(Text, nullable=False)
    rule_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # coverage|limit|exclusion
    risk_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payout_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_payout: Mapped[int | None] = mapped_column(Integer, nullable=True)
    citation: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    terms_version: Mapped[str] = mapped_column(String(20), nullable=False)


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)


class InsuranceOffer(Base):
    __tablename__ = "insurance_offers"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    insurance_product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    cart_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    premium: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    terms_version: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="offered")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    expires_at: Mapped[str] = mapped_column(String(40), nullable=False)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    items_total: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grand_total: Mapped[int] = mapped_column(Integer, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    customer_contact: Mapped[str] = mapped_column(String(200), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True
    )
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[int] = mapped_column(Integer, nullable=False)


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    policy_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    order_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    insurance_product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="issuing")
    premium: Mapped[int] = mapped_column(Integer, nullable=False)
    coverage_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at: Mapped[str] = mapped_column(String(40), nullable=False)
    ends_at: Mapped[str] = mapped_column(String(40), nullable=False)
    terms_version: Mapped[str] = mapped_column(String(20), nullable=False)
    external_operation_id: Mapped[str] = mapped_column(String(100), nullable=False)
    document_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    issued_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
