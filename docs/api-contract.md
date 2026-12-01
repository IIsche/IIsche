# OpenAPI с примерами

Кейс «Страховка в один клик» · Backend-1 · версия 1.2

OpenAPI: 13 endpoint'ов с примерами JSON для успеха и ошибок, единый объект ошибки, коды 404/409/422/502, премия считается backend (правило 3% от цены).

Базовые соглашения:
- префикс API: `/api/v1`;
- формат: JSON;
- имена полей: snake_case;
- идентификаторы: строки;
- даты: ISO 8601;
- деньги: рубли, целые числа (int), валюта отдельным полем `currency`;
- ошибки — единым объектом.

## Общая схема ошибки

```json
{
  "code": "CART_NOT_FOUND",
  "message": "Корзина не найдена",
  "details": {}
}
```

Коды ошибок: `VALIDATION_ERROR`, `PRODUCT_NOT_FOUND`, `CART_NOT_FOUND`, `CART_IS_EMPTY`, `CART_ALREADY_CHECKED_OUT`, `OFFER_NOT_FOUND`, `OFFER_OUTDATED`, `OFFER_ALREADY_PROCESSED`, `AGENT_UNAVAILABLE`, `POLICY_ISSUANCE_FAILED`, `INTERNAL_ERROR`. Traceback в ответах не возвращается.

## Минимальный состав API

```
GET  /api/v1/health
GET  /api/v1/products
GET  /api/v1/products/{product_id}
GET  /api/v1/products/{product_id}/coverage
POST /api/v1/carts
GET  /api/v1/carts/{cart_id}
POST /api/v1/carts/{cart_id}/items
PATCH  /api/v1/carts/{cart_id}/items/{item_id}
DELETE /api/v1/carts/{cart_id}/items/{item_id}
POST /api/v1/carts/{cart_id}/insurance-offer
POST /api/v1/checkout
GET  /api/v1/orders/{order_id}
GET  /api/v1/policies/{policy_id}
```

---

## 1. GET /api/v1/health

Ответ 200 OK:

```json
{ "status": "ok" }
```

## 2. GET /api/v1/products

Ответ 200 OK:

```json
{
  "items": [
    {
      "id": "prod-001",
      "name": "Смартфон Aurora X5",
      "category": "smartphones",
      "description": "Смартфон с экраном 6,7 дюйма и влагозащитой IP68",
      "price": 8999,
      "currency": "RUB",
      "manufacturer": "Aurora",
      "model": "X5",
      "warranty_months": 12,
      "image_url": "/static/products/aurora-x5.png",
      "attributes": { "storage_gb": 256, "screen_size_inches": 6.7, "water_resistance": "IP68" },
      "risk_factors": [
        { "code": "FALL", "description": "Падение устройства" },
        { "code": "LIQUID", "description": "Попадание жидкости" },
        { "code": "MECHANICAL", "description": "Механическое повреждение" },
        { "code": "THEFT_HOME", "description": "Кража из места хранения" }
      ]
    }
  ]
}
```

## 3. GET /api/v1/products/{product_id}

Ответ 200 OK — объект товара как выше.
Ошибки: 404 `PRODUCT_NOT_FOUND`.

## 4. GET /api/v1/products/{product_id}/coverage

Первый рабочий ИИ-сценарий: агент объясняет уже заданные правила, backend сохраняет ссылки на пункты условий.

Запрос:

```
GET /api/v1/products/prod-001/coverage
```

Ответ 200 OK:

```json
{
  "insurance_product_id": "device-protection",
  "insurance_product_name": "Защита техники",
  "premium_rule": "PERCENT_OF_PRODUCT_PRICE",
  "premium_percent": 3,
  "coverage_amount": 50000,
  "coverage_period_days": 365,
  "terms_version": "1.0.0",
  "summary": [
    "Полис покрывает падение устройства (выплата 80%, максимум 50 000 ₽).",
    "Попадание жидкости покрывается на 70%, максимум 50 000 ₽.",
    "Кража из дома или офиса покрывается на 100% до 50 000 ₽.",
    "Кража на улице и в транспорте не покрывается (П. 3.4).",
    "Утеря, износ, программные сбои и небрежное обращение не покрываются."
  ],
  "clauses": [
    { "clause_id": "COVERAGE-1", "type": "coverage", "risk_code": "FALL", "payout_percent": 80, "max_payout": 50000, "citation": "П. 2.1", "text": "Повреждение устройства в результате падения с высоты" },
    { "clause_id": "COVERAGE-2", "type": "coverage", "risk_code": "LIQUID", "payout_percent": 70, "max_payout": 50000, "citation": "П. 2.2", "text": "Повреждение в результате попадания жидкости" },
    { "clause_id": "COVERAGE-3", "type": "coverage", "risk_code": "MECHANICAL", "payout_percent": 60, "max_payout": 30000, "citation": "П. 2.3", "text": "Механическое повреждение корпуса или экрана" },
    { "clause_id": "COVERAGE-4", "type": "coverage", "risk_code": "THEFT_HOME", "payout_percent": 100, "max_payout": 50000, "citation": "П. 2.4", "text": "Кража устройства из места хранения (дом, офис)" },
    { "clause_id": "COVERAGE-5", "type": "coverage", "risk_code": "FIRE", "payout_percent": 100, "max_payout": 50000, "citation": "П. 2.5", "text": "Повреждение в результате пожара" },
    { "clause_id": "COVERAGE-6", "type": "coverage", "risk_code": "POWER_SURGE", "payout_percent": 75, "max_payout": 40000, "citation": "П. 2.6", "text": "Выход из строя из-за скачка напряжения в сети" },
    { "clause_id": "LIMIT-1", "type": "limit", "text": "Сумма выплаты не превышает страховую сумму, указанную в полисе" },
    { "clause_id": "EXCLUSION-7", "type": "exclusion", "risk_code": "THEFT_STREET", "citation": "П. 3.4", "text": "Кража вне места хранения (улица, транспорт) не покрывается" },
    { "clause_id": "EXCLUSION-8", "type": "exclusion", "risk_code": "LOSS", "citation": "П. 3.5", "text": "Утеря устройства не является страховым случаем" },
    { "clause_id": "EXCLUSION-9", "type": "exclusion", "risk_code": "WEAR", "citation": "П. 3.6", "text": "Естественный износ и амортизация не покрываются" },
    { "clause_id": "EXCLUSION-10", "type": "exclusion", "risk_code": "SOFTWARE", "citation": "П. 3.7", "text": "Программные сбои и вирусы не покрываются" },
    { "clause_id": "EXCLUSION-11", "type": "exclusion", "risk_code": "NEGLIGENCE", "citation": "П. 3.8", "text": "Повреждение по причине небрежного обращения не покрывается" },
    { "clause_id": "EXCLUSION-12", "type": "exclusion", "risk_code": "INTENT", "citation": "П. 3.9", "text": "Умышленное повреждение застрахованным лицом не покрывается" }
  ]
}
```

## 5. POST /api/v1/carts

Ответ 201 Created:

```json
{ "cart": { "id": "cart-001", "status": "active", "items": [], "items_total": 0 } }
```

## 6. GET /api/v1/carts/{cart_id}

Ответ 200 OK:

```json
{
  "cart": {
    "id": "cart-001",
    "status": "active",
    "items": [
      { "id": "item-001", "product_id": "prod-001", "name": "Смартфон Aurora X5", "quantity": 1, "unit_price": 8999, "line_total": 8999 }
    ],
    "items_total": 8999
  }
}
```

Ошибки: 404 `CART_NOT_FOUND`.

## 7. POST /api/v1/carts/{cart_id}/items

Запрос:

```json
{ "product_id": "prod-001", "quantity": 1 }
```

Ответ 201 Created — корзина как в п. 6.
Ошибки: 404 `PRODUCT_NOT_FOUND`, 404 `CART_NOT_FOUND`, 422 `VALIDATION_ERROR`.

## 8. PATCH /api/v1/carts/{cart_id}/items/{item_id}

Запрос:

```json
{ "quantity": 2 }
```

Ответ 200 OK — обновлённая корзина.
Ошибки: 404 `CART_NOT_FOUND`, 409 `CART_ALREADY_CHECKED_OUT`, 422 `VALIDATION_ERROR`.

## 9. DELETE /api/v1/carts/{cart_id}/items/{item_id}

Ответ 200 OK — обновлённая корзина.
Ошибки: 404 `CART_NOT_FOUND`.

## 10. POST /api/v1/carts/{cart_id}/insurance-offer

Ответ 201 Created:

```json
{
  "offer": {
    "id": "offer-001",
    "insurance_product_id": "device-protection",
    "premium": 270,
    "coverage_amount": 50000,
    "coverage_period_days": 365,
    "terms_version": "1.0.0",
    "status": "offered",
    "expires_at": "2026-12-01T12:00:00+05:00",
    "summary": [
      "Полис защищает устройство от падения, жидкости, механических повреждений, кражи из дома, пожара и скачков напряжения.",
      "Премия — 3% от стоимости товара.",
      "Максимальная компенсация — 50 000 ₽.",
      "Кража вне места хранения, утеря и программные сбои не покрываются."
    ]
  },
  "cart_total_with_insurance": 9269
}
```

Премия 270 ₽ — пример (3% от 8 999 ₽, округление до целых рублей). Реальное значение считает backend по согласованному правилу.
Ошибки: 404 `CART_NOT_FOUND`, 422 `CART_IS_EMPTY`, 502 `AGENT_UNAVAILABLE`.

## 11. POST /api/v1/checkout

Запрос:

```
Idempotency-Key: checkout-550e8400-e29b-41d4-a716-446655440000
```

```json
{
  "cart_id": "cart-001",
  "offer_id": "offer-001",
  "insurance_decision": "accepted",
  "customer": { "name": "Иван Петров", "contact": "ivan@example.com" }
}
```

Ответ 201 Created:

```json
{
  "order": {
    "id": "order-001",
    "status": "created",
    "items_total": 8999,
    "policy_total": 270,
    "grand_total": 9269,
    "items": [
      { "product_id": "prod-001", "name": "Смартфон Aurora X5", "quantity": 1, "unit_price": 8999, "line_total": 8999 }
    ]
  },
  "policy": { "id": "policy-001", "status": "issuing" }
}
```

Ответ при устаревшем оффере, 409 Conflict:

```json
{ "code": "OFFER_OUTDATED", "message": "Состав корзины изменился. Получите новое страховое предложение.", "details": {} }
```

Ошибки: 404 `CART_NOT_FOUND` / `OFFER_NOT_FOUND`, 409 `CART_ALREADY_CHECKED_OUT` / `OFFER_OUTDATED` / `OFFER_ALREADY_PROCESSED`, 422 `CART_IS_EMPTY`, 502 `POLICY_ISSUANCE_FAILED`.

Повторный запрос с тем же `Idempotency-Key` не создаёт второй заказ: backend возвращает 200 OK с данными уже существующего заказа (не 409).

## 12. GET /api/v1/orders/{order_id}

Ответ 200 OK — объект заказа со статусом и позициями.
Ошибки: 404 (заказ не найден).

## 13. GET /api/v1/policies/{policy_id}

Ответ 200 OK:

```json
{
  "policy": {
    "id": "policy-001",
    "policy_number": "POL-2026-000001",
    "status": "issued",
    "premium": 270,
    "coverage_amount": 50000,
    "starts_at": "2026-11-30T18:00:00+05:00",
    "ends_at": "2027-11-30T18:00:00+05:00",
    "terms_version": "1.0.0",
    "issued_at": "2026-11-30T18:00:05+05:00"
  }
}
```

Ошибки: 404 (полис не найден).

## Критерий готовности

- Фронтенд подтвердил, что может сверстать все экраны по данным.
- Описаны успешные и ошибочные ответы; есть примеры наполненных данных.
- Зафиксированы статусы 200, 201, 400, 404, 409, 422, 502 и единый формат ошибки.
- Документ в репозитории (`docs/api-contract.md`); любое изменение после утверждения — отдельная задача.
