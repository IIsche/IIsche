# Контракт с ИИ-агентом

Кейс «Страховка в один клик» · Backend-1 × Разработчик агента · версия Agent API v1

Три операции (recommend-policy, explain-coverage, issue-policy), версия Agent API v1, идемпотентность через operation_id, таймаут 10 с.

Контракт не зависит от внутреннего устройства агента: модель, LangGraph и промпты разработчик может менять, внешний интерфейс — нет. Ломающие изменения требуют новой версии и предупреждения команды.

## Транспорт

Отдельный HTTP API агента:

```
POST /v1/recommend-policy
POST /v1/explain-coverage
POST /v1/issue-policy
```

Если агент пока не запущен как сервис, допускается локальный модуль, но сетевой контракт описан как HTTP и остаётся эталонным.

## Общие требования к ответам

- корректный JSON;
- поле `request_id` — всегда;
- либо результат, либо структурированная ошибка;
- свободный текст вместо обязательных полей — запрещён.

Пример ошибки:

```json
{
  "request_id": "req-123",
  "error": { "code": "INVALID_PRODUCT_CONTEXT", "message": "Для товара отсутствуют обязательные характеристики" }
}
```

## Операция 1. Подбор страхового продукта

Backend передаёт корзину и характеристики товаров; агент выбирает подходящий страховой продукт и объясняет выбор.

Запрос:

```
POST /v1/recommend-policy
```

```json
{
  "request_id": "req-001",
  "cart_id": "cart-001",
  "customer_context": { "test_scenario": "standard" },
  "items": [
    {
      "product_id": "prod-001",
      "name": "Смартфон Aurora X5",
      "category": "smartphones",
      "price": 8999,
      "attributes": { "storage_gb": 256, "water_resistance": "IP68" },
      "risk_factors": ["FALL", "LIQUID", "MECHANICAL"]
    }
  ],
  "available_insurance_products": [
    { "id": "device-protection", "name": "Защита техники", "applicable_categories": ["smartphones", "laptops"] }
  ]
}
```

Ожидаемый ответ:

```json
{
  "request_id": "req-001",
  "recommendation": {
    "insurance_product_id": "device-protection",
    "reason": "Товар относится к категории техники и имеет повышенные риски случайного повреждения.",
    "applicable": true
  }
}
```

Backend не слепо принимает выбор, а проверяет: существует ли продукт; доступен ли он; подходит ли категория товара; совпадает ли terms_version; может ли рассчитать премию детерминированным правилом.

## Операция 2. Объяснение покрытия

Агент превращает условия страхования в понятное объяснение; backend хранит исходные правила и идентификаторы пунктов. Агент обязан опираться только на переданные `coverage_rules` — в том числе на исключения (как минимум П. 3.4–3.9: кража вне места хранения, утеря, износ, программные сбои, небрежность, умысел).

Запрос:

```
POST /v1/explain-coverage
```

```json
{
  "request_id": "req-002",
  "product": { "id": "prod-001", "name": "Смартфон Aurora X5", "category": "smartphones", "price": 8999 },
  "insurance_product": { "id": "device-protection", "name": "Защита техники", "terms_version": "1.0.0" },
  "coverage_rules": [
    { "clause_id": "COVERAGE-1", "type": "coverage", "risk_code": "FALL", "payout_percent": 80, "text": "П. 2.1: Повреждение устройства в результате падения с высоты" },
    { "clause_id": "COVERAGE-2", "type": "coverage", "risk_code": "LIQUID", "payout_percent": 70, "text": "П. 2.2: Повреждение в результате попадания жидкости" },
    { "clause_id": "COVERAGE-4", "type": "coverage", "risk_code": "THEFT_HOME", "payout_percent": 100, "text": "П. 2.4: Кража устройства из места хранения (дом, офис)" },
    { "clause_id": "LIMIT-1", "type": "limit", "text": "Сумма выплаты не превышает страховую сумму" },
    { "clause_id": "EXCLUSION-7", "type": "exclusion", "risk_code": "THEFT_STREET", "text": "П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается" },
    { "clause_id": "EXCLUSION-8", "type": "exclusion", "risk_code": "LOSS", "text": "П. 3.5: Утеря устройства не является страховым случаем" }
  ]
}
```

Ожидаемый ответ:

```json
{
  "request_id": "req-002",
  "explanation": {
    "summary": [
      "Полис покрывает случайное механическое повреждение устройства.",
      "Кража из дома или офиса покрывается полностью; кража на улице — нет.",
      "Утеря устройства не является страховым случаем."
    ],
    "clause_ids": ["COVERAGE-1", "COVERAGE-2", "COVERAGE-4", "LIMIT-1", "EXCLUSION-7", "EXCLUSION-8"]
  }
}
```

Обязательная валидация backend:
- все `clause_ids` существуют в переданных условиях;
- количество пунктов в `summary` не превышает согласованный лимит;
- агент не вернул пустой текст;
- текст не содержит обещаний, отсутствующих в правилах (например, покрытия утери).

Механизм валидации цитат: агент обязан возвращать только `clause_id` из переданных ему условий и не может добавлять собственные пункты. Backend проверяет, что возвращённое множество `clause_ids` — строгое подмножество переданных; любой неизвестный идентификатор отклоняет ответ целиком (`INVALID_RESPONSE_SCHEMA`).

## Операция 3. Выпуск полиса

После явного согласия пользователя backend запрашивает выпуск.

Запрос:

```
POST /v1/issue-policy
```

```json
{
  "request_id": "req-003",
  "operation_id": "issue-order-001-policy-001",
  "offer": {
    "id": "offer-001",
    "insurance_product_id": "device-protection",
    "premium": 270,
    "coverage_amount": 50000,
    "coverage_period_days": 365,
    "terms_version": "1.0.0"
  },
  "insured_item": { "product_id": "prod-001", "name": "Смартфон Aurora X5", "price": 8999 },
  "customer": { "name": "Иван Петров", "contact": "ivan@example.com" }
}
```

Успешный ответ:

```json
{
  "request_id": "req-003",
  "operation_id": "issue-order-001-policy-001",
  "result": { "status": "issued", "policy_number": "POL-2026-000001", "issued_at": "2026-11-30T18:00:00+05:00" }
}
```

Ошибочный ответ:

```json
{
  "request_id": "req-003",
  "operation_id": "issue-order-001-policy-001",
  "result": { "status": "failed", "error_code": "POLICY_TERMS_UNAVAILABLE", "message": "Не удалось подтвердить актуальные условия страхования" }
}
```

## Идемпотентность и таймаут

- `operation_id` уникален для выпуска; повторный запрос с тем же `operation_id` не создаёт второй полис;
- таймаут backend — 10 секунд;
- timeout ≠ автоматический отказ: агент должен явно вернуть `issued` либо `failed`;
- backend сохраняет фактический результат выпуска.

## Ошибки интеграции

`AGENT_UNAVAILABLE`, `AGENT_TIMEOUT`, `INVALID_RESPONSE_SCHEMA`, `UNKNOWN_INSURANCE_PRODUCT`, `UNKNOWN_TERMS_VERSION`, `POLICY_ISSUANCE_FAILED`, `OPERATION_ALREADY_PROCESSED`.

## Критерий готовности

- Разработчик агента подтвердил формат входа и выхода.
- Есть примеры успеха и ошибки по каждой операции.
- Определены таймаут и идемпотентность.
- Согласовано, что премия и суммы заказа считает backend, условия хранит backend.
- Согласовано версионирование условий (`terms_version`).
- Документ в репозитории (`docs/agent-contract.md`); backend может написать тестовую заглушку по этому контракту.
