# -*- coding: utf-8 -*-
"""Утверждённый справочник рисков (docs/data-model.md) и совместимость.

Канонические коды — латиница из data-model.md: FALL, LIQUID, ...
Кириллические коды из «База правил.xlsx» остаются алиасами для обратной
совместимости (исторические тесты, ручные сценарии).
"""

from typing import Final

# Утверждённые risk_code (docs/data-model.md, таблица правил).
RISK_CODES: Final[tuple[str, ...]] = (
    "FALL",
    "LIQUID",
    "MECHANICAL",
    "THEFT_HOME",
    "FIRE",
    "POWER_SURGE",
    "THEFT_STREET",
    "LOSS",
    "WEAR",
    "SOFTWARE",
    "NEGLIGENCE",
    "INTENT",
)

# Кириллический код из xlsx -> утверждённый risk_code.
ALIASES: Final[dict[str, str]] = {
    "Падение": "FALL",
    "Жидкость": "LIQUID",
    "Механика": "MECHANICAL",
    "Кража_дом": "THEFT_HOME",
    "Пожар": "FIRE",
    "Скачок": "POWER_SURGE",
    "Кража_улица": "THEFT_STREET",
    "Утеря": "LOSS",
    "Износ": "WEAR",
    "Софт": "SOFTWARE",
    "Небрежность": "NEGLIGENCE",
    "Умысел": "INTENT",
}

# risk_code -> (clause_id, citation) по docs/data-model.md / api-contract.md.
CLAUSE_BY_RISK: Final[dict[str, tuple[str, str]]] = {
    "FALL": ("COVERAGE-1", "П. 2.1"),
    "LIQUID": ("COVERAGE-2", "П. 2.2"),
    "MECHANICAL": ("COVERAGE-3", "П. 2.3"),
    "THEFT_HOME": ("COVERAGE-4", "П. 2.4"),
    "FIRE": ("COVERAGE-5", "П. 2.5"),
    "POWER_SURGE": ("COVERAGE-6", "П. 2.6"),
    "THEFT_STREET": ("EXCLUSION-7", "П. 3.4"),
    "LOSS": ("EXCLUSION-8", "П. 3.5"),
    "WEAR": ("EXCLUSION-9", "П. 3.6"),
    "SOFTWARE": ("EXCLUSION-10", "П. 3.7"),
    "NEGLIGENCE": ("EXCLUSION-11", "П. 3.8"),
    "INTENT": ("EXCLUSION-12", "П. 3.9"),
}


def canonical_risk_code(code: str) -> str:
    """Приводит код события к утверждённому risk_code.

    Принимает канонический код в любом регистре и кириллический алиас.
    Неизвестные значения возвращает как есть (валидация — в калькуляторе).
    """
    value = (code or "").strip()
    if value in ALIASES:
        return ALIASES[value]
    upper = value.upper().replace(" ", "_").replace("-", "_")
    if upper in RISK_CODES:
        return upper
    return value


def clause_for(risk_code: str) -> tuple[str, str]:
    """(clause_id, citation) для risk_code; пустые строки для неизвестного."""
    return CLAUSE_BY_RISK.get(canonical_risk_code(risk_code), ("", ""))
