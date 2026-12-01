# -*- coding: utf-8 -*-
"""Pydantic-схемы запросов по docs/api-contract.md (деньги — целые рубли,
идентификаторы — строки, даты — ISO 8601)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    product_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=99)


class PatchCartItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=99)


class Customer(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact: str = Field(min_length=1, max_length=200)


class CheckoutRequest(BaseModel):
    cart_id: str = Field(min_length=1)
    offer_id: Optional[str] = None
    insurance_decision: Literal["accepted", "declined"] = "declined"
    customer: Customer
