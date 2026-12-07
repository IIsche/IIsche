# Архитектурная схема

Кейс «Страховка в один клик» · объединённый Backend-1 + Backend-2.

## Компоненты

- **Пользовательский интерфейс** — каталог, корзина, checkout, полис и событие.
- **FastAPI магазина** — единый HTTP API `/api/v1` на порту 8000.
- **Сервисный слой магазина** — корзина, заказы, офферы и выпуск полисов.
- **Claims adapter** — регистрация issued-полиса с `order_id`, `policy_id` и снимком условий.
- **Claims router + PolicyRegistry** — заявления, условия и сохранённые вердикты.
- **Калькулятор выплат** — детерминированный вердикт, сумма, clause_id и breakdown.
- **Клиент агента / Agent API** — подбор продукта, объяснение покрытия и выпуск.
- **SQLite** — отдельные базы магазина и claims; файлы не смешиваются.

## Схема (Mermaid)

```mermaid
flowchart LR
    U[Пользователь] --> FE[Frontend]
    FE --> API[FastAPI Магазин :8000]
    API --> CAT[Сервис каталога]
    API --> CART[Сервис корзины]
    API --> ORD[Сервис заказов]
    API --> POL[Сервис полисов]
    CAT --> SHOPDB[(shop.db)]
    CART --> SHOPDB
    ORD --> SHOPDB
    POL --> SHOPDB
    POL --> ACL[Клиент ИИ-агента]
    ACL --> AG[Agent API]
    ORD --> SYNC[Claims adapter]
    SYNC --> REG[PolicyRegistry]
    API --> CLAIMS[claims_router]
    CLAIMS --> REG
    REG --> CLAIMSDB[(claims.sqlite3)]
    CLAIMS --> CALC[Калькулятор выплат]
    REG --> CALC
```

## Сквозной сценарий

1. Пользователь добавляет товар → `POST /api/v1/carts/{id}/items`.
2. Frontend запрашивает покрытие → backend передаёт агенту только известные CoverageRule.
3. Backend создаёт оффер и детерминированно рассчитывает премию.
4. Checkout транзакционно создаёт Order + OrderItem, закрывает корзину, создаёт Policy `issuing` и вызывает агента.
5. После `issued` магазин фиксирует полис и через Claims adapter идемпотентно создаёт запись PolicyRegistry с теми же `order_id`/`policy_id` и снимком условий.
6. `POST /api/v1/claims` принимает событие по `policy_id`; `POST /api/v1/demo/claim` находит полис по `order_id`.
7. Калькулятор возвращает verdict/amount/clause/citation; реестр сохраняет claim и breakdown.
8. Если синхронизация claims не удалась, заказ и issued-полис остаются в магазине; повтор checkout с тем же Idempotency-Key повторяет регистрацию.

## Обязанности компонентов

**Frontend** использует только API магазина и не обращается к агенту или claims на другом порту.

**FastAPI** валидирует вход, подключает `claims_router`, возвращает единый `{code, message, details}` и не переносит бизнес-логику в обработчики.

**Магазин** владеет каталогом, корзиной, заказом и фактическим результатом выпуска. Его `GET /policies/{id}` сохраняет ответ `{"policy": …}`.

**Claims adapter** преобразует Order/Policy/CoverageRule в `PolicyCreate`, добавляет цену товара и дату покупки, повторно проверяет синхронизацию при идемпотентном replay.

**PolicyRegistry** владеет claims-представлением полиса, неизменяемыми `policy_terms` и заявлениями. Standalone `claims_service.py` сохраняется для независимых тестов, но для единого продукта не нужен.

**Агент** не определяет цену, премию или выплату и не придумывает пункты условий.

**SQLite** в MVP однопоточна. Для production-масштабирования обе базы переносятся на PostgreSQL, а идемпотентность агента — в общее хранилище.

## Архитектурные решения (ADR)

- **ADR-1. FastAPI и SQLite.** Быстрый запуск и демонстрация MVP; один Uvicorn-процесс/worker.
- **ADR-2. Агент вызывается backend.** Backend фиксирует контекст, версию условий, идемпотентность и результат выпуска.
- **ADR-3. Денежные расчёты детерминированы.** Премия и выплата не зависят от LLM.
- **ADR-4. Неизменяемый снимок условий.** Claims сохраняет CoverageRule и terms_version конкретного полиса.
- **ADR-5. Снимок заказа.** OrderItem сохраняет цену и название на момент покупки.
- **ADR-6. Разные SQLite-файлы.** Схемы policies магазина и claims несовместимы; связь по order_id/policy_id, а не общая таблица.
- **ADR-7. Без дублей маршрутов.** Магазин сохраняет health и чтение полиса; claims_router содержит только интеграционные endpoints, standalone-роутер сохраняет автономный API.

## Критерий готовности

Видны единая точка входа, направление вызовов, обе БД и их связь; сценарий purchase → policy → claim → verdict покрыт `tests/shop/test_claims_integration.py`, а запуск и развёртывание описаны в `README-shop.md`.
