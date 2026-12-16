# -*- coding: utf-8 -*-
"""FastAPI-приложение магазина: маршруты /api/v1 по docs/api-contract.md v1.2.

Запуск:
    uvicorn backend.shop.main:create_app --factory --reload --port 8000

Переменные окружения: SHOP_DATABASE_URL, CLAIMS_DB_PATH, AGENT_BASE_URL
(по умолчанию http://localhost:8001; asgi://stub — встроенная заглушка агента),
AGENT_TIMEOUT_SECONDS, PREMIUM_PERCENT, OFFER_TTL_MINUTES, CORS_ORIGINS.
"""
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from insurance_core.claims_api import (
    ClaimsApiError,
    claims_router,
    install_claims_error_handlers,
    submit_claim,
)
from insurance_core.policy_registry import ClaimCreate, PolicyRegistry

from .agent_client import AgentClient
from .config import Settings, now_tz
from .db import Base, make_engine, make_session_factory
from .errors import install_error_handlers, policy_not_found, validation_error
from .schemas import (
    AddCartItemRequest,
    CheckoutRequest,
    ClaimAppealRequest,
    ClaimAssistRequest,
    CoverageCheckRequest,
    DemoClaimRequest,
    PatchCartItemRequest,
)
from .seed import seed
from .services import cart as cart_service
from .services import catalog as catalog_service
from .services import claim_coaching
from .services import insurance as insurance_service
from .services import orders as orders_service
from .services import value_narrative as value_narrative_service
from .services.claims_integration import ensure_policy_registered


def create_app(
    settings: Optional[Settings] = None,
    agent_client: Optional[AgentClient] = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    agent = agent_client or AgentClient(
        settings.agent_base_url, settings.agent_timeout_seconds
    )
    registry = PolicyRegistry(settings.claims_db_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(engine)
        with session_factory() as session:
            seed(session, settings)
        yield
        agent.close()

    app = FastAPI(
        title="Магазин: Страховка в один клик (Backend-1)",
        version="1.2",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.agent = agent
    app.state.registry = registry

    cors_origins = [
        origin.strip()
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    ] or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    install_claims_error_handlers(app)
    app.include_router(claims_router, prefix="/api/v1")

    def get_session():
        with session_factory() as session:
            yield session

    def get_agent() -> AgentClient:
        return agent

    # ---------- 1. health ----------
    @app.get("/api/v1/health", tags=["system"])
    def health():
        return {"status": "ok"}

    # ---------- 2–3. каталог ----------
    @app.get("/api/v1/products", tags=["catalog"])
    def list_products(session=Depends(get_session)):
        return {"items": catalog_service.list_products(session)}

    @app.get("/api/v1/products/{product_id}", tags=["catalog"])
    def get_product(product_id: str, session=Depends(get_session)):
        return catalog_service.product_to_dict(catalog_service.get_product(session, product_id))

    # ---------- 4. объяснение покрытия (ИИ-сценарий) ----------
    @app.get("/api/v1/products/{product_id}/coverage", tags=["catalog", "insurance"])
    def get_coverage(
        product_id: str,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return insurance_service.build_coverage_explanation(session, app.state.settings, agent, product_id)

    # ---------- 4a. проверка покрытия через агент (strict proxy) ----------
    @app.post("/api/v1/agent/check-coverage", tags=["agent", "insurance"])
    def agent_check_coverage(
        body: CoverageCheckRequest,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return insurance_service.check_coverage(
            session,
            app.state.settings,
            agent,
            body.product_id,
            allow_fallback=body.allow_fallback,
            request_id=body.request_id,
        )

    # ---------- 4b. упрощённая демонстрация покрытия (fallback разрешён) ----------
    @app.post("/api/v1/demo/coverage-check", tags=["demo", "insurance"])
    def demo_coverage_check(
        body: CoverageCheckRequest,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return insurance_service.check_coverage(
            session,
            app.state.settings,
            agent,
            body.product_id,
            allow_fallback=True,
            request_id=body.request_id,
        )

    # ---------- 5–9. корзина ----------
    @app.post("/api/v1/carts", status_code=201, tags=["cart"])
    def create_cart(session=Depends(get_session)):
        cart = cart_service.create_cart(session)
        return {"cart": cart_service.cart_to_dict(cart, [], {})}

    @app.get("/api/v1/carts/{cart_id}", tags=["cart"])
    def get_cart(cart_id: str, session=Depends(get_session)):
        cart = cart_service.get_cart(session, cart_id)
        items = cart_service.get_cart_items(session, cart_id)
        products = cart_service.load_products_map(session, items)
        return {"cart": cart_service.cart_to_dict(cart, items, products)}

    @app.post("/api/v1/carts/{cart_id}/items", status_code=201, tags=["cart"])
    def add_item(cart_id: str, body: AddCartItemRequest, session=Depends(get_session)):
        cart, items = cart_service.add_item(session, cart_id, body.product_id, body.quantity)
        products = cart_service.load_products_map(session, items)
        return {"cart": cart_service.cart_to_dict(cart, items, products)}

    @app.patch("/api/v1/carts/{cart_id}/items/{item_id}", tags=["cart"])
    def patch_item(cart_id: str, item_id: str, body: PatchCartItemRequest, session=Depends(get_session)):
        cart, items = cart_service.patch_item(session, cart_id, item_id, body.quantity)
        products = cart_service.load_products_map(session, items)
        return {"cart": cart_service.cart_to_dict(cart, items, products)}

    @app.delete("/api/v1/carts/{cart_id}/items/{item_id}", tags=["cart"])
    def delete_item(cart_id: str, item_id: str, session=Depends(get_session)):
        cart, items = cart_service.remove_item(session, cart_id, item_id)
        products = cart_service.load_products_map(session, items)
        return {"cart": cart_service.cart_to_dict(cart, items, products)}

    # ---------- 10. страховой оффер ----------
    @app.post("/api/v1/carts/{cart_id}/insurance-offer", status_code=201, tags=["insurance"])
    def create_insurance_offer(cart_id: str, session=Depends(get_session), agent=Depends(get_agent)):
        offer, total_with_insurance = insurance_service.create_offer(
            session, app.state.settings, agent, cart_id
        )
        return {
            "offer": insurance_service.offer_to_dict(offer),
            "cart_total_with_insurance": total_with_insurance,
        }

    # ---------- 10a. ценность страховки (Value Narrative) ----------
    @app.post("/api/v1/carts/{cart_id}/value-narrative", tags=["insurance"])
    def cart_value_narrative(
        cart_id: str,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return value_narrative_service.value_narrative(
            session, app.state.settings, agent, cart_id
        )

    # ---------- 11. checkout ----------
    @app.post("/api/v1/checkout", tags=["orders"])
    def checkout(
        body: CheckoutRequest,
        request: Request,
        idempotency_key: Optional[str] = Header(default=None),
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        if not idempotency_key:
            raise validation_error("Отсутствует заголовок Idempotency-Key")
        payload, status = orders_service.checkout(
            session,
            request.app.state.settings,
            agent,
            request.app.state.registry,
            body,
            idempotency_key,
        )
        return JSONResponse(status_code=status, content=payload)

    # ---------- 12–13. заказ и полис ----------
    @app.get("/api/v1/orders/{order_id}", tags=["orders"])
    def get_order(order_id: str, session=Depends(get_session)):
        order = orders_service.get_order(session, order_id)
        return {"order": orders_service.order_to_dict(session, order)}

    @app.get("/api/v1/policies/{policy_id}", tags=["insurance"])
    def get_policy(policy_id: str, session=Depends(get_session)):
        policy = orders_service.get_policy(session, policy_id)
        return {"policy": orders_service.policy_to_dict(policy)}

    # ---------- 13a. квитанция ценности полиса (Policy Receipt) ----------
    @app.get("/api/v1/policies/{policy_id}/receipt", tags=["insurance"])
    def get_policy_receipt(
        policy_id: str,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return value_narrative_service.policy_receipt(
            session, app.state.settings, agent, policy_id
        )

    # ---------- 14. упрощённая демонстрация страхового события ----------
    @app.post("/api/v1/demo/claim", status_code=201, tags=["demo", "claims"])
    def demo_claim(
        body: DemoClaimRequest,
        request: Request,
        session=Depends(get_session),
    ):
        order = orders_service.get_order(session, body.order_id)
        policy = orders_service.get_policy_by_order(session, order.id)
        if policy is None:
            raise policy_not_found()
        if policy.status != "issued":
            raise ClaimsApiError(
                409,
                "POLICY_NOT_ACTIVE",
                f"Полис {policy.id} в статусе {policy.status}, заявление не принимается",
                {"order_id": order.id, "policy_id": policy.id},
            )

        registry = request.app.state.registry
        # Повторная проверка также восстанавливает связь после прошлого сбоя sync.
        ensure_policy_registered(session, registry, order, policy)
        claim = submit_claim(
            ClaimCreate(
                policy_id=policy.id,
                risk_code=body.risk_code,
                occurred_at=body.occurred_at or now_tz(),
                damage_amount=body.damage_amount,
                description=body.description,
            ),
            registry,
        )
        claim_data = claim.model_dump(mode="json")
        return {
            "order_id": order.id,
            "policy_id": policy.id,
            "claim_id": claim.id,
            "verdict": claim.verdict,
            "amount": claim_data["amount"],
            "amount_rub": claim.amount_rub,
            "clause_id": claim.clause_id,
            "citation": claim.citation,
            "claim": claim_data,
        }

    # ---------- 15. Claim Coaching: помощь описать случай ----------
    @app.post("/api/v1/claim-assist", tags=["claims"])
    def post_claim_assist(
        body: ClaimAssistRequest,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return claim_coaching.claim_assist(
            session, app.state.settings, agent, body
        )

    # ---------- 16. Claim Coaching: объяснение отказа ----------
    @app.post("/api/v1/claims/{claim_id}/explain", tags=["claims"])
    def post_claim_explain(
        claim_id: str,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return claim_coaching.explain_denial(
            session, app.state.settings, agent, claim_id
        )

    # ---------- 17. Claim Coaching: оспаривание отказа ----------
    @app.post("/api/v1/claims/{claim_id}/appeal", tags=["claims"])
    def post_claim_appeal(
        claim_id: str,
        body: ClaimAppealRequest,
        session=Depends(get_session),
        agent=Depends(get_agent),
    ):
        return claim_coaching.appeal(
            session, app.state.settings, agent, claim_id, body
        )

    return app
