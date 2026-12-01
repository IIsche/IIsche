# -*- coding: utf-8 -*-
"""Golden-таблица G1–G12 из Спецификации § 9 (независимый оракул).

Ожидания — константы, посчитанные вручную по формулам Спецификации и
проверенные независимым Decimal-расчётом. Не генерируются реализацией.
Используется test_golden.py и mutation_check.py.
"""
from datetime import date

GOLDEN = [
    {
        "id": "G1",
        "policy": {},
        "event": {"code": "Падение", "damage_amount": "20000.00"},
        "verdict": "payout", "amount": "15500.00", "reason": None, "clause": "2.1",
        "steps": {"wear": "54600.00", "loss_base": "20000.00", "proportional": "16000.00",
                  "franchise": "15500.00", "limit": "15500.00"},
    },
    {
        "id": "G2",
        "policy": {},
        "event": {"code": "Кража_дом", "damage_amount": "60000.00"},
        "verdict": "payout", "amount": "50000.00", "reason": None, "clause": "2.4",
        "steps": {"wear": "54600.00", "loss_base": "54600.00", "proportional": "54600.00",
                  "franchise": "54100.00", "limit": "50000.00"},
    },
    {
        "id": "G3",
        "policy": {"item_price": "8000.00", "sum_insured": "8000.00",
                   "purchase_date": date(2026, 3, 1)},
        "event": {"code": "Жидкость", "event_date": date(2026, 3, 10), "damage_amount": "3000.00"},
        "verdict": "payout", "amount": "1600.00", "reason": None, "clause": "2.2",
        "steps": {"wear": "8000.00", "loss_base": "3000.00", "proportional": "2100.00",
                  "franchise": "1600.00", "limit": "1600.00"},
    },
    {
        "id": "G4",
        "policy": {"item_price": "3000.00", "sum_insured": "3000.00",
                   "purchase_date": date(2026, 6, 1)},
        "event": {"code": "Механика", "event_date": date(2026, 6, 1), "damage_amount": "600.00"},
        "verdict": "denial", "amount": "0.00", "reason": "below_franchise", "clause": "4.1",
        "steps": {"wear": "3000.00", "loss_base": "600.00", "proportional": "360.00",
                  "franchise": "0.00", "limit": "0.00"},
    },
    {
        "id": "G5",
        "policy": {"item_price": "50000.00", "sum_insured": "50000.00",
                   "purchase_date": date(2021, 1, 1)},
        "event": {"code": "Пожар", "event_date": date(2026, 1, 1), "damage_amount": "50000.00"},
        "verdict": "payout", "amount": "9500.00", "reason": None, "clause": "2.5",
        "steps": {"wear": "10000.00", "loss_base": "10000.00", "proportional": "10000.00",
                  "franchise": "9500.00", "limit": "9500.00"},
    },
    {
        "id": "G6",
        "policy": {},
        "event": {"code": "Кража_улица", "damage_amount": "60000.00"},
        "verdict": "denial", "amount": "0.00", "reason": "not_covered", "clause": "3.4",
        "steps": {"coverage": "0.00"},
    },
    {
        "id": "G7",
        "policy": {},
        "event": {"code": "Механика", "damage_amount": "60000.00"},
        "verdict": "payout", "amount": "30000.00", "reason": None, "clause": "2.3",
        "steps": {"wear": "54600.00", "loss_base": "54600.00", "proportional": "32760.00",
                  "franchise": "32260.00", "limit": "30000.00"},
    },
    {
        "id": "G8",
        "policy": {"item_price": "45000.00", "sum_insured": "45000.00",
                   "purchase_date": date(2026, 1, 1)},
        "event": {"code": "Скачок", "event_date": date(2026, 11, 1), "damage_amount": "45000.00"},
        "verdict": "payout", "amount": "28187.50", "reason": None, "clause": "2.6",
        "steps": {"wear": "38250.00", "loss_base": "38250.00", "proportional": "28687.50",
                  "franchise": "28187.50", "limit": "28187.50"},
    },
    {
        "id": "G9",
        "policy": {"item_price": "20000.00", "sum_insured": "20000.00",
                   "purchase_date": date(2026, 1, 1),
                   "franchise": {"type": "percent", "value": "0.10"}},
        "event": {"code": "Падение", "event_date": date(2026, 1, 1), "damage_amount": "20000.00"},
        "verdict": "payout", "amount": "14000.00", "reason": None, "clause": "2.1",
        "steps": {"wear": "20000.00", "loss_base": "20000.00", "proportional": "16000.00",
                  "franchise": "14000.00", "limit": "14000.00"},
    },
    {
        "id": "G10",
        "policy": {"item_price": "10000.00", "sum_insured": "10000.00",
                   "purchase_date": date(2026, 1, 1),
                   "franchise": {"type": "fixed", "value": "0.00"}},
        "event": {"code": "Скачок", "event_date": date(2026, 1, 1), "damage_amount": "10.10"},
        "verdict": "payout", "amount": "7.58", "reason": None, "clause": "2.6",
        "steps": {"wear": "10000.00", "loss_base": "10.10", "proportional": "7.58",
                  "franchise": "7.58", "limit": "7.58"},
    },
    {
        "id": "G11",
        "policy": {},
        "event": {"code": "Падение", "damage_amount": "0.00"},
        "verdict": "denial", "amount": "0.00", "reason": "zero_loss", "clause": "4.2",
        "steps": {"wear": "54600.00", "loss_base": "0.00", "proportional": "0.00",
                  "franchise": "0.00", "limit": "0.00"},
    },
    {
        "id": "G12",
        "policy": {"sum_insured": "30000.00", "purchase_date": date(2026, 1, 1)},
        "event": {"code": "Кража_дом", "event_date": date(2026, 1, 1), "damage_amount": "60000.00"},
        "verdict": "payout", "amount": "29500.00", "reason": None, "clause": "2.4",
        "steps": {"wear": "60000.00", "loss_base": "30000.00", "proportional": "30000.00",
                  "franchise": "29500.00", "limit": "29500.00"},
    },
]
