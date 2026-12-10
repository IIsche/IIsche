# -*- coding: utf-8 -*-
"""Общие фикстуры тестов страхового ядра."""

import pytest

from insurance_core.rules import load_rules


@pytest.fixture(scope="session")
def rules():
    """База правил из коммитимого экспорта (воспроизводимость)."""
    return load_rules()
