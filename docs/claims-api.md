# Claims API и реестр полисов

**Роль:** Backend‑2 (страховое ядро) · **Статус:** реализовано
**Модули:** `insurance_core/policy_registry.py`, `insurance_core/claims_api.py`, `insurance_core/simulator.py`
**Запуск:** `python claims_service.py` (по умолчанию `claims.sqlite3` в корне; путь переопределяется `CLAIMS_DB_PATH`).

Контур принимает полисы с неизменяемым снимком условий, хранит их в SQLite и рассматривает заявления тем же калькулятором `calculate_payout`, что и harness на 40 событий. LLM в расчёте не участвует.

## Встроенный режим с магазином (Issue #14)

`backend.shop.main.create_app` создаёт `PolicyRegistry` и подключает
`claims_router` через `app.include_router(claims_router, prefix="/api/v1")`.
Claims, условия полиса, список заявлений и simulator доступны через порт
магазина `8000`; отдельный `claims_service.py` запускать не нужно.

При checkout со страховкой выпущенный полис автоматически регистрируется в
claims-контуре с теми же `order_id` и `policy_id`. Ручной вызов
`POST /api/v1/policies` для покупки не требуется. Повтор checkout с тем же
`Idempotency-Key` повторно проверяет синхронизацию без дублей.

Во встроенном режиме `GET /api/v1/health` и `GET /api/v1/policies/{policy_id}`
обрабатывает магазин. Ответ чтения полиса остаётся `{"policy": …}`.
В standalone `claims_service.py` эти endpoints сохраняют прежний claims-контракт
и `PolicyOut`. Интеграционный роутер не содержит дублей этих маршрутов.

Базы `SHOP_DATABASE_URL` и `CLAIMS_DB_PATH` должны быть разными: их таблицы
`policies` имеют разные схемы. Связь выполняется идентификаторами.

## Реестр полисов

### POST `/api/v1/policies`

Создаёт полис и сохраняет **снимок CoverageRule**. Последующие изменения базы правил не меняют условия уже выпущенного полиса (ADR‑4, `terms_version`).

```json
{
  "id": "policy-001",
  "policy_number": "POL-2026-000001",
  "order_id": "order-001",
  "insurance_product_id": "device-protection",
  "status": "issued",
  "premium": 270,
  "coverage_amount": 10000,
  "starts_at": "2026-01-01T00:00:00+05:00",
  "ends_at": "2026-12-31T23:59:59+05:00",
  "terms_version": "1.0.0",
  "insured_item_price": 10000,
  "purchased_at": "2026-01-01",
  "franchise": {"type": "fixed", "value": "0"},
  "wear": {"rate_per_month": "0", "min_residual": "1"},
  "terms": [
    {
      "clause_id": "COVERAGE-1",
      "clause_text": "П. 2.1: Повреждение устройства в результате падения с высоты",
      "rule_type": "coverage",
      "risk_code": "FALL",
      "payout_percent": 80,
      "max_payout": 50000,
      "citation": "П. 2.1",
      "terms_version": "1.0.0"
    },
    {
      "clause_id": "LIMIT-1",
      "clause_text": "Сумма выплаты не превышает страховую сумму",
      "rule_type": "limit",
      "citation": "LIMIT-1",
      "terms_version": "1.0.0"
    }
  ]
}
```

Ответ `201` — `PolicyOut` (метаданные полиса + `terms_count`).

Ошибки: `409 POLICY_ALREADY_EXISTS`, `422 INVALID_TERMS`, `422 VALIDATION_ERROR`.

### GET `/api/v1/policies/{policy_id}`

Метаданные полиса. `404 POLICY_NOT_FOUND`.

### GET `/api/v1/policies/{policy_id}/conditions`

Условия, действующие именно для этого полиса (снимок, не текущая база правил):

```json
{
  "policy_id": "policy-001",
  "terms_version": "1.0.0",
  "terms": [
    {"clause_id": "COVERAGE-1", "rule_type": "coverage", "risk_code": "FALL",
     "payout_percent": 80, "max_payout": 50000, "citation": "П. 2.1", "...": "..."}
  ]
}
```

`404 POLICY_NOT_FOUND`.

## API приёма заявлений

### POST `/api/v1/claims`

```json
{
  "policy_id": "policy-001",
  "risk_code": "FALL",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "damage_amount": "10000.00",
  "description": "Разбит экран"
}
```

Ответ `201` — решение и сохранённое заявление:

```json
{
  "id": "claim-1a2b3c4d5e6f",
  "policy_id": "policy-001",
  "risk_code": "FALL",
  "verdict": "payout",
  "amount": "8000.00",
  "amount_rub": 8000,
  "reason_code": null,
  "clause_id": "COVERAGE-1",
  "citation": "П. 2.1",
  "clause_text": "П. 2.1: Повреждение устройства в результате падения с высоты",
  "terms_version": "1.0.0",
  "breakdown": [{"step": "wear", "formula": "...", "value": "10000.00"}],
  "created_at": "2026-12-02T13:00:00+00:00"
}
```

Правила:
- принимаются только полисы в статусе `issued` (`409 POLICY_NOT_ACTIVE`);
- неизвестный полис — `404 POLICY_NOT_FOUND`;
- событие вне срока полиса — отказ `not_covered` с `clause_id = EXCLUSION-0`;
- отказ по исключению — с `clause_id` конкретного пункта (`EXCLUSION-7` и т. д.);
- ошибки входа/расчёта — `422 INVALID_CLAIM` с `details.error`.

### GET `/api/v1/claims/{claim_id}`

Сохранённое заявление и решение. `404 CLAIM_NOT_FOUND`.

### GET `/api/v1/policies/{policy_id}/claims`

Список заявлений полиса: `{policy_id, items, total}`. `404 POLICY_NOT_FOUND`.

### GET `/api/v1/health`

`{"status": "ok"}`.

## Демонстрация по заказу (только встроенный режим)

### POST `/api/v1/demo/claim`

Находит выпущенный полис по `order_id`, при необходимости повторяет его
регистрацию в claims и вызывает ту же логику, что `POST /api/v1/claims`.

```json
{
  "order_id": "order-001",
  "risk_code": "FALL",
  "damage_amount": "10000.00",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "description": "Разбит экран"
}
```

`occurred_at` и `description` необязательны; без даты используется текущее время.
Ответ `201`:

```json
{
  "order_id": "order-001",
  "policy_id": "policy-001",
  "claim_id": "claim-1a2b3c4d5e6f",
  "verdict": "payout",
  "amount": "7500.00",
  "amount_rub": 7500,
  "clause_id": "COVERAGE-1",
  "citation": "П. 2.1",
  "claim": {"id": "claim-1a2b3c4d5e6f", "policy_id": "policy-001"}
}
```

В примере учтена фиксированная франшиза 500 ₽ из действующих настроек ядра.
Ошибки: `404 ORDER_NOT_FOUND`, `404 POLICY_NOT_FOUND`,
`409 POLICY_NOT_ACTIVE`, `422 VALIDATION_ERROR`/`INVALID_CLAIM`.

## Симулятор событий

### POST `/api/v1/simulator/events`

Просчитывает событие по полису **без сохранения заявления** — для админки/демо и проверки «что будет, если».

```json
{
  "policy_id": "policy-001",
  "risk_code": "FALL",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "damage_amount": "10000.00"
}
```

Ответ `200`:

```json
{
  "policy_id": "policy-001",
  "risk_code": "FALL",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "damage_amount": "10000.00",
  "verdict": "payout",
  "amount": "8000.00",
  "amount_rub": 8000,
  "reason_code": null,
  "clause_id": "COVERAGE-1",
  "clause_code": "2.1",
  "citation": "П. 2.1",
  "clause_text": "П. 2.1: Повреждение устройства в результате падения с высоты",
  "terms_version": "1.0.0",
  "breakdown": [{"step": "wear", "formula": "...", "value": "10000.00"}]
}
```

Ошибки те же, что у `POST /claims`: `404 POLICY_NOT_FOUND`, `409 POLICY_NOT_ACTIVE`, `422 INVALID_CLAIM`.

### POST `/api/v1/simulator/batch`

Прогоняет 40 утверждённых кейсов (`tests/harness/test_cases.json`) и возвращает метрики ТЗ 7.1/7.3/7.4:

```json
{
  "total": 40,
  "verdict_correct": 40,
  "verdict_accuracy": 1.0,
  "payout_cases": 20,
  "amount_exact": 20,
  "calc_accuracy": 1.0,
  "denials_without_clause": 0,
  "gates": {
    "verdict_accuracy_ge_0_9": true,
    "calc_accuracy_eq_1": true,
    "denials_without_clause_eq_0": true
  },
  "failures": []
}
```

Путь к набору переопределяется `SIMULATION_CASES_PATH`; битый файл → `500 SIMULATION_CASES_INVALID`, отсутствие → `500 SIMULATION_CASES_NOT_FOUND`.

## Ошибки

Единый объект:

```json
{"code": "POLICY_NOT_FOUND", "message": "Полис policy-001 не найден", "details": {}}
```

Коды: `VALIDATION_ERROR`, `POLICY_NOT_FOUND`, `POLICY_ALREADY_EXISTS`, `POLICY_NOT_ACTIVE`, `INVALID_TERMS`, `INVALID_CLAIM`, `CLAIM_NOT_FOUND`, `SIMULATION_CASES_NOT_FOUND`, `SIMULATION_CASES_INVALID`. Во встроенном режиме также используются коды магазина и `CLAIMS_SYNC_FAILED` — полис выпущен, но claims-запись не создана; заказ сохранён, повтор checkout с тем же ключом повторит синхронизацию.

## Хранение

`policies` — метаданные полиса и снимок параметров расчёта (`coverage_amount`, `insured_item_price`, `purchased_at`, франшиза, износ, период).
`policy_terms` — снимок CoverageRule на момент выпуска, PK `(policy_id, clause_id)`.
`claims` — заявление, вердикт, сумма, `clause_id`/`citation`, breakdown.

## Проверка

```powershell
python -m pytest tests/unit/test_policy_registry.py tests/unit/test_claims_api.py
python -m pytest tests/shop/test_claims_integration.py
python -m pytest
python tests/harness/run_tests.py --report report.json
```

`tests/unit/test_policy_registry.py` — создание/чтение/иммутабельность снимка, ошибки реестра.
`tests/unit/test_claims_api.py` — полный цикл выплаты, отказ по исключению, `EXCLUSION-0`, 404/409/422.
`tests/unit/test_simulator_api.py` — симулятор без сохранения, batch 40 кейсов и gates.
`tests/shop/test_claims_integration.py` — purchase → policy → claim → verdict, demo, идемпотентность, восстановление sync и единый формат ошибок.
`tests/harness/run_tests.py` — CLI-обёртка над `insurance_core.simulator.run_batch` с записью `report.json`.
