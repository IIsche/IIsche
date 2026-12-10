# -*- coding: utf-8 -*-
"""FastAPI-контур страховых событий: реестр полисов + приём заявлений.

Запуск: `python claims_service.py` (см. корневой claims_service.py) или
`uvicorn claims_service:app`. Роутер можно встроить в приложение Backend-1:

    from insurance_core.claims_api import router
    app.include_router(router, prefix="/api/v1")

Ошибки — единым объектом {code, message, details}; коды 404/409/422.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .models import EventClaim
from .payout_calculator import calculate_payout
from .policy_registry import (
    ClaimCreate,
    ClaimList,
    ClaimOut,
    PolicyConditions,
    PolicyCreate,
    PolicyOut,
    PolicyRegistry,
    RegistryError,
)
from .rules import load_rules
from .simulator import (
    DEFAULT_CASES_PATH,
    BatchReport,
    SimulationOut,
    load_cases,
    run_batch,
)

# Интеграционный роутер не содержит GET /health и GET /policies/{id}:
# эти маршруты уже принадлежат магазину. Полный standalone API собирается ниже.
claims_router = APIRouter(tags=["claims"])
router = claims_router  # Обратная совместимость с документацией PR #7.
standalone_router = APIRouter(tags=["claims"])

_REGISTRY_STATUS = {
    "POLICY_ALREADY_EXISTS": 409,
    "INVALID_TERMS": 422,
    "INVALID_CLAIM": 422,
}


class ClaimsApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def get_registry(request: Request) -> PolicyRegistry:
    return request.app.state.registry


def _not_found(policy_id: str) -> ClaimsApiError:
    return ClaimsApiError(404, "POLICY_NOT_FOUND", f"Полис {policy_id} не найден")


def _claim_error(result) -> ClaimsApiError:
    return ClaimsApiError(
        422,
        "INVALID_CLAIM",
        f"Расчёт невозможен: {result.error}",
        {"error": result.error},
    )


@standalone_router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/policies", response_model=PolicyOut, status_code=201)
def create_policy(
    payload: PolicyCreate,
    registry: PolicyRegistry = Depends(get_registry),
) -> PolicyOut:
    """Создать полис и сохранить неизменяемый снимок условий."""
    return registry.create_policy(payload)


@standalone_router.get("/policies/{policy_id}", response_model=PolicyOut)
def get_policy(
    policy_id: str,
    registry: PolicyRegistry = Depends(get_registry),
) -> PolicyOut:
    policy = registry.get_policy(policy_id)
    if policy is None:
        raise _not_found(policy_id)
    return policy


@router.get("/policies/{policy_id}/conditions", response_model=PolicyConditions)
def get_conditions(
    policy_id: str,
    registry: PolicyRegistry = Depends(get_registry),
) -> PolicyConditions:
    """Прочитать условия, действующие для конкретного полиса."""
    conditions = registry.get_conditions(policy_id)
    if conditions is None:
        raise _not_found(policy_id)
    return conditions


@router.post("/claims", response_model=ClaimOut, status_code=201)
def submit_claim(
    payload: ClaimCreate,
    registry: PolicyRegistry = Depends(get_registry),
) -> ClaimOut:
    """Принять заявление, рассчитать выплату и сохранить решение."""
    policy = registry.get_policy(payload.policy_id)
    if policy is None:
        raise _not_found(payload.policy_id)
    if policy.status != "issued":
        raise ClaimsApiError(
            409,
            "POLICY_NOT_ACTIVE",
            f"Полис {payload.policy_id} в статусе {policy.status}, "
            "заявление не принимается",
        )

    snapshot = registry.get_policy_snapshot(payload.policy_id)
    rules = registry.get_event_rules(payload.policy_id)
    if snapshot is None or rules is None:
        raise _not_found(payload.policy_id)

    event = EventClaim(
        event_code=payload.risk_code,
        event_date=payload.occurred_at.date(),
        damage_amount=payload.damage_amount,
    )
    result = calculate_payout(snapshot, event, rules)
    if result.error is not None:
        raise _claim_error(result)

    return registry.save_claim(
        payload.policy_id,
        event,
        result,
        occurred_at=payload.occurred_at,
        description=payload.description,
    )


@router.get("/claims/{claim_id}", response_model=ClaimOut)
def get_claim(
    claim_id: str,
    registry: PolicyRegistry = Depends(get_registry),
) -> ClaimOut:
    claim = registry.get_claim(claim_id)
    if claim is None:
        raise ClaimsApiError(404, "CLAIM_NOT_FOUND", f"Заявление {claim_id} не найдено")
    return claim


@router.get("/policies/{policy_id}/claims", response_model=ClaimList)
def list_claims(
    policy_id: str,
    registry: PolicyRegistry = Depends(get_registry),
) -> ClaimList:
    if registry.get_policy(policy_id) is None:
        raise _not_found(policy_id)
    items = registry.list_claims(policy_id)
    return ClaimList(policy_id=policy_id, items=items, total=len(items))


@router.post("/simulator/events", response_model=SimulationOut)
def simulate_event(
    payload: ClaimCreate,
    registry: PolicyRegistry = Depends(get_registry),
) -> SimulationOut:
    """Просчитать событие по полису без сохранения заявления."""
    policy = registry.get_policy(payload.policy_id)
    if policy is None:
        raise _not_found(payload.policy_id)
    if policy.status != "issued":
        raise ClaimsApiError(
            409,
            "POLICY_NOT_ACTIVE",
            f"Полис {payload.policy_id} в статусе {policy.status}, "
            "симуляция невозможна",
        )

    snapshot = registry.get_policy_snapshot(payload.policy_id)
    rules = registry.get_event_rules(payload.policy_id)
    if snapshot is None or rules is None:
        raise _not_found(payload.policy_id)

    event = EventClaim(
        event_code=payload.risk_code,
        event_date=payload.occurred_at.date(),
        damage_amount=payload.damage_amount,
    )
    result = calculate_payout(snapshot, event, rules)
    if result.error is not None:
        raise _claim_error(result)
    return SimulationOut.from_result(
        payload.policy_id,
        payload.risk_code,
        payload.occurred_at,
        payload.damage_amount,
        result,
    )


@router.post("/simulator/batch", response_model=BatchReport)
def run_simulation_batch() -> BatchReport:
    """Прогнать 40 утверждённых кейсов и вернуть метрики/gates."""
    cases_path = Path(os.environ.get("SIMULATION_CASES_PATH", str(DEFAULT_CASES_PATH)))
    if not cases_path.exists():
        raise ClaimsApiError(
            500,
            "SIMULATION_CASES_NOT_FOUND",
            f"Набор кейсов не найден: {cases_path}",
        )
    try:
        cases = load_cases(cases_path)
    except Exception as exc:  # битый JSON/схема — ошибка конфигурации, не вердикт
        raise ClaimsApiError(
            500,
            "SIMULATION_CASES_INVALID",
            f"Не удалось загрузить кейсы: {exc}",
        ) from exc
    rules = load_rules()
    return run_batch(
        cases,
        lambda case: calculate_payout(case.policy, case.event, rules),
    )


def install_claims_error_handlers(app: FastAPI) -> None:
    """Доменные ошибки claims; RequestValidationError обрабатывает host-приложение."""

    @app.exception_handler(ClaimsApiError)
    async def _claims_error(_request: Request, exc: ClaimsApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(RegistryError)
    async def _registry_error(_request: Request, exc: RegistryError) -> JSONResponse:
        return JSONResponse(
            status_code=_REGISTRY_STATUS.get(exc.code, 422),
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )


def install_error_handlers(app: FastAPI) -> None:
    """Полный набор обработчиков для отдельного claims-приложения."""
    install_claims_error_handlers(app)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "loc": list(item.get("loc", [])),
                "msg": item.get("msg"),
                "type": item.get("type"),
            }
            for item in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Ошибка валидации запроса",
                "details": {"errors": errors},
            },
        )


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Фабрика приложения; db_path позволяет подменить SQLite в тестах."""
    app = FastAPI(title="Insurance claims API", version="1.0.0")
    resolved = db_path or os.environ.get("CLAIMS_DB_PATH")
    app.state.registry = PolicyRegistry(resolved) if resolved else PolicyRegistry()
    app.include_router(claims_router, prefix="/api/v1")
    app.include_router(standalone_router, prefix="/api/v1")
    install_error_handlers(app)
    return app


__all__ = [
    "claims_router",
    "router",
    "create_app",
    "install_claims_error_handlers",
    "install_error_handlers",
    "ClaimsApiError",
]
