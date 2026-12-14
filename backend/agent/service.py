"""HTTP-обёртка агента (Agent API v1) на FastAPI.

Три POST-эндпоинта + /health. Любое исключение внутри run_agent
ловится и превращается в контрактный JSON с INTERNAL_ERROR:
по контракту ответ всегда 200 + request_id + (error | result).

Запуск:
    uvicorn backend.agent.service:app --host 0.0.0.0 --port 8001
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.agent import retrieval
from backend.agent.graph import run_agent

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Старт сервиса: строим RAG-индекс базовых правил из базы знаний."""
    rules = retrieval.load_default_rules()
    retrieval.build_index(rules)
    if rules:
        logger.info("retrieval index built with %d rules", len(rules))
    else:
        logger.warning("retrieval index is empty: базовые правила не найдены")
    yield


app = FastAPI(title="Insurance Agent API", version="1.0.0", lifespan=lifespan)

# Для хакатона: фронтенд на другом origin. В проде — сузить allow_origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


async def _handle(request: Request, endpoint: str) -> dict[str, Any]:
    """Общий путь: распарсить JSON, вызвать граф, поймать всё, что вылетело.

    Возвращаем dict (FastAPI сериализует в JSON). Всегда 200 — контракт
    требует «либо результат, либо структурированная ошибка», без 4xx/5xx
    на уровне тела ответа.
    """
    request_id: str | None = None
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise TypeError("Payload должен быть JSON-объектом")
        request_id = payload.get("request_id")
        return run_agent(payload, endpoint=endpoint)
    except Exception as exc:
        logger.exception("agent error on %s", endpoint)
        return {
            "request_id": request_id,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": f"Внутренняя ошибка агента: {exc}",
            },
        }


@app.post("/v1/recommend-policy")
async def recommend_policy(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/recommend-policy")


@app.post("/v1/explain-coverage")
async def explain_coverage(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/explain-coverage")


@app.post("/v1/issue-policy")
async def issue_policy(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/issue-policy")


@app.post("/v1/value-narrative")
async def value_narrative(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/value-narrative")


@app.post("/v1/policy-receipt")
async def policy_receipt(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/policy-receipt")


@app.post("/v1/claim-assist")
async def claim_assist(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/claim-assist")


@app.post("/v1/explain-denial")
async def explain_denial(request: Request) -> dict[str, Any]:
    return await _handle(request, endpoint="/v1/explain-denial")


@app.post("/check-coverage")
async def check_coverage(request: Request) -> dict[str, Any]:
    """Упрощённая операция для демо: summary + clause_ids без вложенности.

    Использует тот же граф/валидацию, что и /v1/explain-coverage. Ошибки
    возвращаются контрактным объектом {request_id, error}; HTTP-код 200.
    """
    request_id: str | None = None
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError("Payload должен быть JSON-объектом")
        request_id = payload.get("request_id")
        result = run_agent(payload, endpoint="/v1/explain-coverage")
        if "error" in result:
            return result
        explanation = result.get("explanation") or {}
        summary = explanation.get("summary")
        clause_ids = explanation.get("clause_ids")
        if (
            not isinstance(summary, list)
            or not summary
            or not isinstance(clause_ids, list)
        ):
            return {
                "request_id": request_id,
                "error": {
                    "code": "INVALID_RESPONSE_SCHEMA",
                    "message": "check-coverage: пустой или некорректный ответ",
                },
            }
        return {
            "request_id": result.get("request_id") or request_id,
            "summary": summary,
            "clause_ids": clause_ids,
            "source": "agent",
        }
    except Exception as exc:
        logger.exception("agent error on /check-coverage")
        return {
            "request_id": request_id,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": f"Внутренняя ошибка агента: {exc}",
            },
        }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
