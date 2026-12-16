# -*- coding: utf-8 -*-
"""Единый формат ошибки по docs/api-contract.md § «Общая схема ошибки».

{ "code": "...", "message": "...", "details": {} }
"""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Прикладная ошибка API: HTTP-статус + код + сообщение + details."""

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

    def payload(self) -> dict:
        return {"code": self.code, "message": self.message, "details": self.details}


# --- Готовые фабрики по утверждённым кодам ошибок ---

def product_not_found() -> ApiError:
    return ApiError(404, "PRODUCT_NOT_FOUND", "Товар не найден")


def cart_not_found() -> ApiError:
    return ApiError(404, "CART_NOT_FOUND", "Корзина не найдена")


def item_not_found() -> ApiError:
    return ApiError(404, "CART_ITEM_NOT_FOUND", "Позиция корзины не найдена")


def order_not_found() -> ApiError:
    return ApiError(404, "ORDER_NOT_FOUND", "Заказ не найден")


def policy_not_found() -> ApiError:
    return ApiError(404, "POLICY_NOT_FOUND", "Полис не найден")


def offer_not_found() -> ApiError:
    return ApiError(404, "OFFER_NOT_FOUND", "Страховое предложение не найдено")


def claim_not_found() -> ApiError:
    return ApiError(404, "CLAIM_NOT_FOUND", "Заявление не найдено")


def cart_is_empty() -> ApiError:
    return ApiError(422, "CART_IS_EMPTY", "Корзина пуста")


def cart_already_checked_out() -> ApiError:
    return ApiError(409, "CART_ALREADY_CHECKED_OUT", "Корзина уже оформлена")


def offer_outdated() -> ApiError:
    return ApiError(
        409,
        "OFFER_OUTDATED",
        "Состав корзины изменился. Получите новое страховое предложение.",
    )


def offer_already_processed() -> ApiError:
    return ApiError(409, "OFFER_ALREADY_PROCESSED", "Оффер уже обработан")


def validation_error(message: str, details: dict | None = None) -> ApiError:
    return ApiError(422, "VALIDATION_ERROR", message, details)


def agent_unavailable(details: dict | None = None) -> ApiError:
    return ApiError(502, "AGENT_UNAVAILABLE", "ИИ-агент временно недоступен", details)


def agent_timeout(details: dict | None = None) -> ApiError:
    return ApiError(
        408,
        "AGENT_TIMEOUT",
        "ИИ-агент не ответил за отведённый таймаут",
        details,
    )


def invalid_agent_response(details: dict | None = None) -> ApiError:
    return ApiError(
        422,
        "INVALID_RESPONSE_SCHEMA",
        "ИИ-агент вернул некорректный ответ",
        details,
    )


def policy_issuance_failed(details: dict | None = None) -> ApiError:
    return ApiError(502, "POLICY_ISSUANCE_FAILED", "Не удалось выпустить полис", details)


def claims_sync_failed(details: dict | None = None) -> ApiError:
    return ApiError(
        500,
        "CLAIMS_SYNC_FAILED",
        "Полис выпущен, но не зарегистрирован в контуре страховых событий",
        details,
    )


def internal_error() -> ApiError:
    return ApiError(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера")


# --- Обработчики исключений ---

def install_error_handlers(app) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.payload())

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = {}
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query"))
            details[loc or "request"] = err.get("msg", "invalid")
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Некорректные входные данные",
                "details": details,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Traceback в ответах не возвращается (api-contract.md).
        return JSONResponse(status_code=500, content=internal_error().payload())
