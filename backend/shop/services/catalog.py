# -*- coding: utf-8 -*-
"""Сервис каталога: список/карточка товара, представление покрытия."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import product_not_found
from ..models import CoverageRule, InsuranceProduct, Product
from ..seed import INSURANCE_PRODUCT_ID, RISK_CATALOG


def product_to_dict(product: Product) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "description": product.description,
        "price": product.price,
        "currency": product.currency,
        "manufacturer": product.manufacturer,
        "model": product.model,
        "warranty_months": product.warranty_months,
        "image_url": product.image_url,
        "attributes": product.attributes or {},
        "risk_factors": product.risk_factors or [],
    }


def list_products(session: Session) -> list[dict]:
    rows = session.scalars(
        select(Product).where(Product.is_active.is_(True)).order_by(Product.id)
    )
    return [product_to_dict(p) for p in rows]


def get_product(session: Session, product_id: str) -> Product:
    product = session.scalar(select(Product).where(Product.id == product_id))
    if product is None or not product.is_active:
        raise product_not_found()
    return product


def get_insurance_product(session: Session) -> InsuranceProduct:
    product = session.scalar(
        select(InsuranceProduct).where(
            InsuranceProduct.id == INSURANCE_PRODUCT_ID,
            InsuranceProduct.is_active.is_(True),
        )
    )
    if product is None:
        raise product_not_found()
    return product


def get_coverage_rules(session: Session, terms_version: str) -> list[CoverageRule]:
    return list(
        session.scalars(
            select(CoverageRule)
            .where(
                CoverageRule.insurance_product_id == INSURANCE_PRODUCT_ID,
                CoverageRule.terms_version == terms_version,
            )
            .order_by(CoverageRule.clause_id)
        )
    )


def rule_to_dict(rule: CoverageRule) -> dict:
    data = {
        "clause_id": rule.clause_id,
        "type": rule.rule_type,
        "text": rule.clause_text,
    }
    if rule.risk_code:
        data["risk_code"] = rule.risk_code
        data["risk_name"] = RISK_CATALOG.get(rule.risk_code, rule.risk_code)
    if rule.payout_percent is not None:
        data["payout_percent"] = rule.payout_percent
    if rule.max_payout is not None:
        data["max_payout"] = rule.max_payout
    if rule.citation:
        data["citation"] = rule.citation
    return data
