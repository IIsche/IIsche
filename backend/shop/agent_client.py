# -*- coding: utf-8 -*-
"""Клиент ИИ-агента по docs/agent-contract.md (Agent API v1).

Три операции: recommend-policy, explain-coverage, issue-policy.
Таймаут 10 с (согласован). Идемпотентность выпуска — через operation_id,
сохранённый результат backend хранит у себя, повторный вызов не выполняется.

Специальное значение base_url "asgi://stub" включает встроенную заглушку
агента (agent_stub) без поднятия сетевого сервиса — для демо и тестов.
"""

import uuid
from typing import Any

import httpx


class AgentError(Exception):
    """Агент явно вернул структурированную ошибку."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class AgentUnavailable(Exception):
    """Транспортная ошибка, таймаут или некорректная схема ответа."""


def _validate_envelope(payload: Any, request_id: str, operation: str) -> dict:
    if not isinstance(payload, dict) or payload.get("request_id") != request_id:
        raise AgentUnavailable(f"agent {operation}: нарушена схема ответа (request_id)")
    error = payload.get("error")
    if isinstance(error, dict) and error.get("code"):
        raise AgentError(error["code"], error.get("message", "Ошибка агента"))
    return payload


class AgentClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10.0):
        self.base_url = base_url
        self.timeout = timeout_seconds
        # Режим заглушки: ядро agent_stub вызывается напрямую (без HTTP),
        # сетевой контракт остаётся эталонным — см. agent_stub/app.py.
        self._stub_core = None
        if base_url == "asgi://stub":
            from agent_stub import core as stub_core

            self._stub_core = stub_core
            self._client = None
        else:
            self._client = httpx.Client(base_url=base_url, timeout=timeout_seconds)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def _post(self, operation: str, path: str, payload: dict) -> dict:
        request_id = payload.setdefault("request_id", f"req-{uuid.uuid4().hex[:12]}")
        if self._stub_core is not None:
            handler = {
                "/v1/recommend-policy": self._stub_core.recommend_policy,
                "/v1/explain-coverage": self._stub_core.explain_coverage,
                "/v1/issue-policy": self._stub_core.issue_policy,
            }[path]
            data = handler(payload)
        else:
            try:
                response = self._client.post(path, json=payload)
            except httpx.HTTPError as exc:
                raise AgentUnavailable(
                    f"agent {operation}: {type(exc).__name__}"
                ) from exc
            try:
                data = response.json()
            except ValueError as exc:
                raise AgentUnavailable(f"agent {operation}: некорректный JSON") from exc
        return _validate_envelope(data, request_id, operation)

    # --- Операция 1: подбор страхового продукта ---
    def recommend_policy(self, payload: dict) -> dict:
        data = self._post("recommend-policy", "/v1/recommend-policy", payload)
        rec = data.get("recommendation")
        if not isinstance(rec, dict) or not rec.get("insurance_product_id"):
            raise AgentUnavailable("agent recommend-policy: нарушена схема ответа")
        return rec

    # --- Операция 2: объяснение покрытия ---
    def explain_coverage(self, payload: dict) -> dict:
        data = self._post("explain-coverage", "/v1/explain-coverage", payload)
        explanation = data.get("explanation")
        summary = explanation.get("summary") if isinstance(explanation, dict) else None
        clause_ids = (
            explanation.get("clause_ids") if isinstance(explanation, dict) else None
        )
        if (
            not isinstance(summary, list)
            or not summary
            or not isinstance(clause_ids, list)
        ):
            raise AgentUnavailable("agent explain-coverage: нарушена схема ответа")
        return explanation

    # --- Операция 3: выпуск полиса ---
    def issue_policy(self, payload: dict) -> dict:
        data = self._post("issue-policy", "/v1/issue-policy", payload)
        result = data.get("result")
        if not isinstance(result, dict) or result.get("status") not in (
            "issued",
            "failed",
        ):
            raise AgentUnavailable("agent issue-policy: нарушена схема ответа")
        if data.get("operation_id") != payload.get("operation_id"):
            raise AgentUnavailable(
                "agent issue-policy: нарушена схема ответа (operation_id)"
            )
        return result
