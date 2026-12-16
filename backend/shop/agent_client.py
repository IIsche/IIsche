# -*- coding: utf-8 -*-
"""Клиент ИИ-агента по docs/agent-contract.md (Agent API v1).

Три операции Agent API v1: recommend-policy, explain-coverage, issue-policy,
плюс упрощённая /check-coverage для демо покрытия.
Таймаут по умолчанию 2.5 с (<3 с); при таймауте вызывающий слой может
вернуть template-based fallback. Идемпотентность выпуска — через operation_id.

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
    """Транспортная ошибка: агент недоступен."""


class AgentTimeout(AgentUnavailable):
    """Агент не ответил за отведённый таймаут."""


class AgentInvalidResponse(AgentUnavailable):
    """Агент ответил, но нарушил схему / вернул недопустимые clause_id."""


def _validate_envelope(payload: Any, request_id: str, operation: str) -> dict:
    if not isinstance(payload, dict) or payload.get("request_id") != request_id:
        raise AgentInvalidResponse(
            f"agent {operation}: нарушена схема ответа (request_id)"
        )
    error = payload.get("error")
    if isinstance(error, dict) and error.get("code"):
        raise AgentError(error["code"], error.get("message", "Ошибка агента"))
    return payload


class AgentClient:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 2.5,
        *,
        transport: httpx.BaseTransport | None = None,
    ):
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
            self._client = httpx.Client(
                base_url=base_url,
                timeout=timeout_seconds,
                transport=transport,
            )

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
                "/check-coverage": self._stub_core.check_coverage,
            }.get(path)
            if handler is None:
                # Заглушка не реализует операцию — это недоступность, а не 500.
                raise AgentUnavailable(
                    f"agent {operation}: заглушка не поддерживает {path}"
                )
            data = handler(payload)
        else:
            try:
                response = self._client.post(path, json=payload)
            except httpx.ConnectTimeout as exc:
                # Не достучались до агента: это недоступность, а не медленный ответ.
                raise AgentUnavailable(
                    f"agent {operation}: {type(exc).__name__}"
                ) from exc
            except httpx.TimeoutException as exc:
                raise AgentTimeout(f"agent {operation}: таймаут") from exc
            except httpx.HTTPError as exc:
                raise AgentUnavailable(
                    f"agent {operation}: {type(exc).__name__}"
                ) from exc
            try:
                data = response.json()
            except ValueError as exc:
                raise AgentInvalidResponse(
                    f"agent {operation}: некорректный JSON"
                ) from exc
        return _validate_envelope(data, request_id, operation)

    # --- Операция 1: подбор страхового продукта ---
    def recommend_policy(self, payload: dict) -> dict:
        data = self._post("recommend-policy", "/v1/recommend-policy", payload)
        rec = data.get("recommendation")
        if not isinstance(rec, dict) or not rec.get("insurance_product_id"):
            raise AgentInvalidResponse(
                "agent recommend-policy: нарушена схема ответа"
            )
        return rec

    # --- Операция 2: объяснение покрытия ---
    def explain_coverage(self, payload: dict) -> dict:
        data = self._post("explain-coverage", "/v1/explain-coverage", payload)
        explanation = data.get("explanation")
        summary = explanation.get("summary") if isinstance(explanation, dict) else None
        clause_ids = explanation.get("clause_ids") if isinstance(explanation, dict) else None
        if not isinstance(summary, list) or not summary or not isinstance(clause_ids, list):
            raise AgentInvalidResponse(
                "agent explain-coverage: нарушена схема ответа"
            )
        return explanation

    # --- Операция 3: выпуск полиса ---
    def issue_policy(self, payload: dict) -> dict:
        data = self._post("issue-policy", "/v1/issue-policy", payload)
        result = data.get("result")
        if not isinstance(result, dict) or result.get("status") not in ("issued", "failed"):
            raise AgentInvalidResponse(
                "agent issue-policy: нарушена схема ответа"
            )
        if data.get("operation_id") != payload.get("operation_id"):
            raise AgentInvalidResponse(
                "agent issue-policy: нарушена схема ответа (operation_id)"
            )
        return result

    # --- Операция 4: ценность страховки (value narrative) ---
    def value_narrative(self, payload: dict) -> dict:
        data = self._post("value-narrative", "/v1/value-narrative", payload)
        narrative = data.get("narrative")
        if not isinstance(narrative, dict) or not narrative.get("headline"):
            raise AgentInvalidResponse(
                "agent value-narrative: нарушена схема ответа"
            )
        return narrative

    # --- Операция 5: квитанция ценности полиса (policy receipt) ---
    def policy_receipt(self, payload: dict) -> dict:
        data = self._post("policy-receipt", "/v1/policy-receipt", payload)
        receipt = data.get("receipt")
        if not isinstance(receipt, dict) or not receipt.get("headline"):
            raise AgentInvalidResponse(
                "agent policy-receipt: нарушена схема ответа"
            )
        return receipt

    # --- Операция 6: помощь по страховому случаю (claim assist) ---
    def claim_assist(self, payload: dict) -> dict:
        data = self._post("claim-assist", "/v1/claim-assist", payload)
        assist = data.get("assist")
        if not isinstance(assist, dict):
            raise AgentInvalidResponse("agent claim-assist: нарушена схема ответа")
        return assist

    # --- Операция 7: объяснение отказа в выплате (explain denial) ---
    def explain_denial(self, payload: dict) -> dict:
        data = self._post("explain-denial", "/v1/explain-denial", payload)
        explanation = data.get("explanation")
        if not isinstance(explanation, dict) or not explanation.get("summary"):
            raise AgentInvalidResponse(
                "agent explain-denial: нарушена схема ответа"
            )
        return explanation

    # --- Упрощённая проверка покрытия (новый контракт /check-coverage) ---
    def check_coverage(self, payload: dict) -> dict:
        """Возвращает summary/clause_ids по правилам; проверяет цитаты."""
        data = self._post("check-coverage", "/check-coverage", payload)
        summary = data.get("summary")
        clause_ids = data.get("clause_ids")
        if summary is None and isinstance(data.get("explanation"), dict):
            summary = data["explanation"].get("summary")
            clause_ids = data["explanation"].get("clause_ids")
        if (
            not isinstance(summary, list)
            or not summary
            or any(not isinstance(item, str) or not item.strip() for item in summary)
            or not isinstance(clause_ids, list)
        ):
            raise AgentInvalidResponse(
                "agent check-coverage: нарушена схема ответа"
            )
        allowed = {
            rule.get("clause_id")
            for rule in payload.get("coverage_rules", [])
            if isinstance(rule, dict)
        }
        unknown = [cid for cid in clause_ids if cid not in allowed]
        if unknown:
            raise AgentInvalidResponse(
                f"agent check-coverage: неизвестные clause_id {unknown}"
            )
        return {
            "summary": summary,
            "clause_ids": clause_ids,
            "source": data.get("source", "agent"),
        }
