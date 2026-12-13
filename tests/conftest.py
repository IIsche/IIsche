# -*- coding: utf-8 -*-
"""Общие фикстуры тестов страхового ядра."""
import pytest

from insurance_core.rules import load_rules


@pytest.fixture(scope="session")
def rules():
    """База правил из коммитимого экспорта (воспроизводимость)."""
    return load_rules()


@pytest.fixture(autouse=True)
def _deterministic_llm(request, monkeypatch):
    """По умолчанию тесты идут в детерминированном режиме агента.

    Локальный ``.env`` может содержать ``GIGACHAT_CREDENTIALS`` и ``AGENT_LLM=on``:
    тогда агент пошёл бы в реальную сеть GigaChat, а unit-тесты рассчитаны на
    детерминированное поведение (как в CI без ключей). Поэтому для всех тестов
    принудительно выключаем LLM и убираем креды из окружения.

    Живой GigaChat нужен только интеграционному тесту, помеченному ``llm_live``
    (запускается отдельно с ``AGENT_LLM_TEST_LIVE=1``) — для него фолбэк не
    применяется.
    """
    if request.node.get_closest_marker("llm_live"):
        return
    monkeypatch.setenv("AGENT_LLM", "off")
    monkeypatch.delenv("GIGACHAT_CREDENTIALS", raising=False)
    monkeypatch.delenv("GIGACHAT_ACCESS_TOKEN", raising=False)


@pytest.fixture(autouse=True)
def _reset_retrieval_index():
    """Изоляция глобального RAG-индекса между тестами."""
    from backend.agent import retrieval

    retrieval.reset_index()
    yield
    retrieval.reset_index()
