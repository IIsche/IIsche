# Контракт с ИИ-агентом

Кейс «Страховка в один клик» · Backend-1 × Разработчик агента · версия Agent API v1

Три операции (recommend-policy, explain-coverage, issue-policy), версия Agent API v1, идемпотентность через operation_id, таймаут 2.5 с (`AGENT_TIMEOUT_SECONDS`, <3 с для `/check-coverage`).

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
      "Не покрывается: П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается",
      "Не покрывается: П. 3.5: Утеря устройства не является страховым случаем",
      "Ограничение: Сумма выплаты не превышает страховую сумму",
      "Покрытие: П. 2.1: Повреждение устройства в результате падения с высоты",
      "Покрытие: П. 2.2: Повреждение в результате попадания жидкости",
      "Покрытие: П. 2.4: Кража устройства из места хранения (дом, офис)"
    ],
    "clause_ids": ["COVERAGE-1", "COVERAGE-2", "COVERAGE-4", "LIMIT-1", "EXCLUSION-7", "EXCLUSION-8"]
  }
}
```

### Структура `summary`

- `summary` — массив строк. **Каждая строка соответствует одному правилу**, правила не склеиваются через запятую.
- Префиксы строк:
  - `Не покрывается: ...` — для `type = "exclusion"`.
  - `Ограничение: ...` — для `type = "limit"`.
  - `Покрытие: ...` — для `type = "coverage"`.
- **Жёсткий лимит `max_items`** (по умолчанию 6): `len(summary) <= max_items` всегда, без исключений.
- **Приоритет при заполнении лимита:**
  1. `exclusion` — заполняют `summary` первыми (safety-critical: пропуск исключения = риск, что клиент купит полис и не узнает, что именно не покрывается).
  2. `limit` — следующими.
  3. `coverage` — последними, на оставшееся место.
- Порядок правил внутри каждой категории — как в запросе.
- Если для какого-то типа правила отсутствуют, соответствующие строки не добавляются.
- Если `coverage_rules` больше `max_items`, часть правил не попадёт в `summary`. Это осознанный компромисс: при жёстком лимите приоритет отдаётся исключениям, затем лимитам, затем покрытиям.
- **Важное следствие (зафиксировать с backend):** на реальных данных из `rule_base.xlsx` (6 исключений + `LIMIT-1` + 6 покрытий) при `max_items = 6` в `summary` попадут только 6 исключений — ни лимит, ни покрытия не будут показаны. Если backend ожидает увидеть в `summary` и покрытия, лимит нужно увеличить (например, до 8–10) или передавать в `explain-coverage` сокращённый набор правил.

### Валидация цитат

- Поле `clause_ids` должно содержать **все** `clause_id`, переданные в `coverage_rules`. Агент не может добавлять собственные идентификаторы.
- Множество возвращённых `clause_id` — подмножество переданных (смысл: «без добавления своих», не математическое строгое `<`).
- `clause_ids` **не** ограничены `max_items`: они возвращаются полностью, даже если часть правил не попала в `summary`. Backend использует их для проверки, что агент не выдумал идентификаторы.
- Если агент вернул хотя бы один `clause_id`, отсутствующий в `coverage_rules`, весь ответ отклоняется с ошибкой `INVALID_RESPONSE_SCHEMA`. Сообщение перечисляет конкретные проблемы: `unknown:<id>`, `duplicate:<id>`, `empty`, `malformed_rule`.
- Пустой `clause_ids` при непустых `coverage_rules` — ошибка (`empty`): контракт запрещает «пустой текст».

Пример ошибки при невалидных цитатах:

```json
{
  "request_id": "req-002",
  "error": {
    "code": "INVALID_RESPONSE_SCHEMA",
    "message": "Валидация цитат не пройдена: unknown:EXCLUSION-99; duplicate:COVERAGE-1"
  }
}
```

### Обязательная валидация на стороне backend

- Все `clause_ids` существуют в переданных условиях.
- `len(summary) <= max_items` (по умолчанию 6) — жёстко, включая исключения.
- Агент не вернул пустой текст.
- Текст не содержит обещаний, отсутствующих в правилах (например, покрытия утери).
- Если backend ожидает, что в `summary` будут представлены все категории правил (`exclusion`, `limit`, `coverage`), лимит `max_items` должен быть достаточным для их совместного размещения — иначе `summary` будет содержать только первые по приоритету правила.

## Операция 2a. Упрощённая проверка покрытия

`POST /check-coverage` — облегчённая операция для демо и фронтенда. Принимает
тот же контекст, что `explain-coverage` (`request_id`, `product`,
`insurance_product`, `coverage_rules`), и возвращает плоский ответ:

```json
{
  "request_id": "req-002a",
  "summary": ["Не покрывается: ...", "Покрытие: ..."],
  "clause_ids": ["COVERAGE-1", "EXCLUSION-7"],
  "source": "agent"
}
```

Правила валидации те же: `clause_ids` — только из переданных
`coverage_rules`, `summary` непустой. Ошибки — `{request_id, error}`.
Backend вызывает операцию с таймаутом <3 с; при таймауте/невалидном ответе
демо-эндпоинт магазина отдаёт template-based fallback.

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
- таймаут backend — 2.5 секунды (`AGENT_TIMEOUT_SECONDS`), для `/check-coverage` жёстко <3 с;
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

## Agent API v1 (расширение)

Помимо базовых операций сервис поддерживает расширение Agent API v1:
`value-narrative`, `policy-receipt`, `claim-assist`, `explain-denial`. Общий
конверт ответа неизменен: всегда HTTP 200 + `request_id` + результат либо
структурированная `error`. Суммы считает backend
(`insurance_core.calculate_payout`), LLM пишет только текст.

### POST /v1/value-narrative

`request_id`, `product`, `insurance_product`, `coverage_rules`, `value_facts`
(готовые факты: `scenarios`, `exclusions`, `premium_rub`, `coverage_amount_rub`,
`coverage_period_days`).

```json
{
  "request_id": "req-vn",
  "product": { "id": "prod-001", "name": "Смартфон Aurora X5", "category": "smartphones", "price": 89990 },
  "insurance_product": { "id": "device-protection", "name": "Защита техники", "terms_version": "1.0.0" },
  "coverage_rules": [ { "clause_id": "COVERAGE-1", "type": "coverage", "risk_code": "FALL", "payout_percent": 80, "text": "П. 2.1: Падение" } ],
  "value_facts": { "scenarios": [], "exclusions": [], "premium_rub": 2700, "coverage_amount_rub": 50000, "coverage_period_days": 365 }
}
```

```json
{
  "request_id": "req-vn",
  "narrative": {
    "headline": "Смартфон Aurora X5 под защитой — 2700 ₽ в год",
    "why_it_matters": [ { "text": "Если уронил телефон — вернём до 39 500 ₽.", "clause_id": "COVERAGE-1" } ],
    "scenarios": [ { "risk_code": "FALL", "title": "Уронил телефон", "max_payout_rub": 39500, "text": "До 39 500 ₽ (80%).", "clause_id": "COVERAGE-1" } ],
    "honest_exclusions": [ { "text": "Кража на улице не покрывается", "clause_id": "EXCLUSION-7" } ],
    "premium_rub": 2700, "coverage_amount_rub": 50000,
    "clause_ids": ["COVERAGE-1", "EXCLUSION-7"]
  }
}
```

### POST /v1/policy-receipt

Квитанция ценности после покупки (снижает buyer's remorse). Запрос:
`request_id`, `policy` (policy_id, policy_number, status, premium_rub,
coverage_amount_rub, starts_at, ends_at, terms_version), `product`,
`coverage_rules`, `value_facts`.

```json
{
  "request_id": "req-pr",
  "policy": { "policy_id": "policy-1", "policy_number": "PN-001", "status": "issued", "premium_rub": 2700, "coverage_amount_rub": 50000, "starts_at": "2026-01-01T00:00:00+05:00", "ends_at": "2027-01-01T00:00:00+05:00", "terms_version": "1.0.0" },
  "product": { "id": "prod-001", "name": "Смартфон Aurora X5", "category": "smartphones", "price": 89990 },
  "coverage_rules": [ { "clause_id": "COVERAGE-1", "type": "coverage", "risk_code": "FALL", "payout_percent": 80, "text": "П. 2.1: Падение" } ],
  "value_facts": { "scenarios": [ { "risk_code": "FALL", "scenario_title": "Уронил телефон", "max_payout_rub": 39500, "clause_id": "COVERAGE-1" } ], "exclusions": [], "premium_rub": 2700, "coverage_amount_rub": 50000, "coverage_period_days": 365 }
}
```

```json
{
  "request_id": "req-pr",
  "receipt": {
    "headline": "Полис PN-001 активен до 2027-01-01",
    "thanks_line": "Вы защитили Смартфон Aurora X5.",
    "covered_now": [ { "text": "Если уронил телефон — до 39 500 ₽.", "clause_id": "COVERAGE-1" } ],
    "how_to_claim": ["Опишите ситуацию в разделе «Подать заявление» — мы поможем выбрать случай."],
    "important_deadline": "Полис действует до 2027-01-01",
    "clause_ids": ["COVERAGE-1"]
  }
}
```

### POST /v1/claim-assist

Помощь описать случай: LLM классифицирует `user_description` в `risk_code`,
расчёт делает ядро. Запрос: `request_id`, `policy_context` (policy_id,
item_price, sum_insured, purchase_date, coverage_start, coverage_end,
terms_version, franchise, wear), `coverage_rules`, `user_description`,
необязательные `occurred_at`, `damage_amount`, `risk_code_hint`.

```json
{
  "request_id": "req-ca",
  "policy_context": { "policy_id": "policy-1", "item_price": 89990, "sum_insured": 50000, "purchase_date": "2026-01-01", "coverage_start": "2026-01-01", "coverage_end": "2027-01-01", "terms_version": "1.0.0", "franchise": { "type": "fixed", "value": "500.00" }, "wear": { "rate_per_month": "0.015", "min_residual": "0.20" } },
  "coverage_rules": [ { "clause_id": "COVERAGE-1", "type": "coverage", "risk_code": "FALL", "payout_percent": 80, "max_payout": 50000, "text": "П. 2.1: Падение" } ],
  "user_description": "уронил телефон на плитку",
  "damage_amount": "10000"
}
```

```json
{
  "request_id": "req-ca",
  "assist": {
    "risk_code": "FALL",
    "risk_name": "Падение устройства",
    "verdict": "payout",
    "amount_rub": 7500,
    "clause_id": "COVERAGE-1",
    "citation": "П. 2.1",
    "clause_text": "Падение",
    "message": "Случай «Падение устройства»: покрыт. Ожидаемая выплата: 7500 ₽.",
    "breakdown": [ { "step": "base", "formula": "10000 × 80%", "value": "8000.00" } ],
    "clarifying_question": null,
    "candidate_risk_codes": []
  }
}
```

Неоднозначное описание («украли») возвращает `verdict: null`,
`clarifying_question` и `candidate_risk_codes: ["THEFT_HOME", "THEFT_STREET"]`.
При недоступности LLM работает keyword-фолбэк (ответ всё равно 200).

### POST /v1/explain-denial

Объяснение отказа простым языком со ссылкой на пункт правил. Запрос:
`request_id`, `claim` (claim_id, policy_id, risk_code, damage_amount,
occurred_at), `verdict`, `amount_rub`, `clause_id`, `citation`, `clause_text`,
`coverage_rules`.

```json
{
  "request_id": "req-ed",
  "claim": { "claim_id": "claim-1", "policy_id": "policy-1", "risk_code": "THEFT_STREET", "damage_amount": "10000.00", "occurred_at": "2026-06-01T00:00:00+00:00" },
  "verdict": "denial",
  "amount_rub": 0,
  "clause_id": "EXCLUSION-7",
  "citation": "П. 3.4",
  "clause_text": "Кража вне места хранения не покрывается",
  "coverage_rules": [ { "clause_id": "EXCLUSION-7", "type": "exclusion", "risk_code": "THEFT_STREET", "text": "П. 3.4: Кража на улице не покрывается" } ]
}
```

```json
{
  "request_id": "req-ed",
  "explanation": {
    "summary": [
      { "text": "Ваш случай — THEFT_STREET.", "clause_id": "EXCLUSION-7" },
      { "text": "По правилам (П. 3.4) кража вне места хранения не покрывается.", "clause_id": "EXCLUSION-7" }
    ],
    "clause_ids": ["EXCLUSION-7"],
    "what_could_change": ["Если кража произошла дома или в офисе — это уже другой случай (THEFT_HOME), он покрывается."],
    "possible_appeal": true
  }
}
```

Во всех операциях расширения при недоступности LLM узел возвращает
детерминированный фолбэк (HTTP 200), а не ошибку; объект `error` появляется
только при нарушении схемы запроса/ответа.
