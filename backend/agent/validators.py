"""Валидатор чисел в LLM-текстах (ADR-3: LLM не считает деньги).

Модуль не зависит от узлов графа: узлы передают текстовые поля ответа LLM и
список допустимых значений. Если LLM упомянула крупную сумму или процент,
которых нет в переданных фактах, это галлюцинация числа — узел уходит в
детерминированный фолбэк.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

#: число (в т.ч. с пробельными разделителями тысяч) + необязательная единица
_NUMBER_RE = re.compile(r"(?<!\d)(\d+(?:[ \u00a0]\d{3})*)(?:\s*(%|₽))?(?!\d)")
#: ссылки на пункты правил вида "П. 3.4" — это не суммы, их убираем до разбора
_LAW_REF_RE = re.compile(r"П\.\s*\d+(?:\.\d+)*")
#: диапазон «годов»: числа без единицы в нём не считаем суммами
_YEAR_MIN = 1900
_YEAR_MAX = 2100
#: минимальное «крупное» число, которое валидируем как сумму в рублях (ADR-3)
_RUB_MIN = 1000


def _cleaned(text: str) -> str:
    """Текст без ссылок на пункты правил (иначе "3.4" станет числом)."""
    return _LAW_REF_RE.sub(" ", text or "")


def _to_int(raw: str) -> int:
    return int(re.sub(r"\s+", "", raw))


def extract_numbers(text: str) -> list[tuple[int | None, str | None]]:
    """Возвращает (число, единица: '%' | '₽' | None).

    Игнорирует ссылки вида "П. X.Y" и годы 19xx/20xx без единицы. Пробельные
    разделители тысяч (в т.ч. неразрывный пробел) удаляются при разборе int.
    """
    numbers: list[tuple[int | None, str | None]] = []
    for raw, unit in _NUMBER_RE.findall(_cleaned(text)):
        try:
            value = _to_int(raw)
        except ValueError:
            continue
        if unit == "" and _YEAR_MIN <= value <= _YEAR_MAX:
            continue
        numbers.append((value, unit or None))
    return numbers


def validate_numbers(
    texts: Iterable[str],
    allowed_rub: Iterable[int],
    allowed_pct: Iterable[int],
) -> list[str]:
    """Список проблем (пустой = ок). Сообщения вида 'unexpected_number:80000'.

    Проценты проверяются всегда; суммы в рублях — только если число >= 1000
    (счётчики вроде "2 минуты" и франшиза 500 ₽ не считаются суммами).
    """
    rub = {int(value) for value in allowed_rub}
    pct = {int(value) for value in allowed_pct}
    problems: list[str] = []
    for text in texts:
        for value, unit in extract_numbers(text):
            if value is None:
                continue
            if unit == "%":
                if value not in pct:
                    problems.append(f"unexpected_percent:{value}")
            elif value >= _RUB_MIN and value not in rub:
                problems.append(f"unexpected_number:{value}")
    return problems


__all__ = ["extract_numbers", "validate_numbers"]
