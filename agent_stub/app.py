# -*- coding: utf-8 -*-
"""HTTP-заглушка ИИ-агента (Agent API v1): POST /v1/recommend-policy,
/v1/explain-coverage, /v1/issue-policy и упрощённый /check-coverage.
Контракт — docs/agent-contract.md.

Запуск отдельным сервисом:
    uvicorn agent_stub.app:app --port 8100
Бизнес-логика — в core.py (там же тестовые хуки).
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import core

app = FastAPI(title="Agent Stub (Agent API v1)", docs_url=None)


@app.post("/v1/recommend-policy")
async def recommend_policy(request: Request):
    return JSONResponse(content=core.recommend_policy(await request.json()))


@app.post("/v1/explain-coverage")
async def explain_coverage(request: Request):
    return JSONResponse(content=core.explain_coverage(await request.json()))


@app.post("/v1/issue-policy")
async def issue_policy(request: Request):
    return JSONResponse(content=core.issue_policy(await request.json()))


@app.post("/check-coverage")
async def check_coverage(request: Request):
    return JSONResponse(content=core.check_coverage(await request.json()))
