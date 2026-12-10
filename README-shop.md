# Единый HTTP API «Страховка в один клик»

FastAPI + SQLite по утверждённым контрактам `docs/api-contract.md`,
`docs/data-model.md`, `docs/agent-contract.md` и `docs/claims-api.md`.

Приложение магазина включает `insurance_core.claims_api.claims_router`, поэтому
каталог, корзина, checkout, выпуск полиса и страховые события доступны через
**один процесс и порт 8000**. Отдельный `claims_service.py` для интегрированного
сценария запускать не нужно.

## Структура проекта

```text
backend/shop/                    API и бизнес-логика магазина
  main.py                        FastAPI, create_app(settings), claims_router
  models.py                      SQLAlchemy-модели магазина
  schemas.py                     Pydantic-схемы запросов
  errors.py                      Единый формат {code, message, details}
  config.py                      Настройки окружения, часовой пояс UTC+5
  services/claims_integration.py Адаптер Order/Policy → PolicyRegistry
insurance_core/                  Калькулятор, реестр полисов, claims и simulator
agent_stub/                      Детерминированная заглушка Agent API v1
tests/shop/test_claims_integration.py  Полный цикл purchase → policy → claim → verdict
```

## Быстрый запуск для демо

Выполнять из корня репозитория:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

export AGENT_BASE_URL=asgi://stub
export SHOP_DATABASE_URL=sqlite:///./shop.db
export CLAIMS_DB_PATH=claims.sqlite3
python -m uvicorn backend.shop.main:create_app --factory --host 0.0.0.0 --port 8000
```

В Windows PowerShell переменные задаются так:

```powershell
$env:AGENT_BASE_URL="asgi://stub"
$env:SHOP_DATABASE_URL="sqlite:///./shop.db"
$env:CLAIMS_DB_PATH="claims.sqlite3"
python -m uvicorn backend.shop.main:create_app --factory --host 0.0.0.0 --port 8000
```

`asgi://stub` включает встроенную заглушку агента без отдельного сервиса.
Swagger: http://127.0.0.1:8000/docs. Проверка: http://127.0.0.1:8000/api/v1/health.

Для реального агента вместо `asgi://stub` укажите его URL, например
`http://127.0.0.1:8100`, и запустите сервис агента согласно его документации.

## Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SHOP_DATABASE_URL` | `sqlite:///./shop.db` | БД каталога, корзин, заказов и полисов магазина |
| `CLAIMS_DB_PATH` | `claims.sqlite3` | БД claims-реестра, снимков условий и заявлений |
| `AGENT_BASE_URL` | `http://127.0.0.1:8100` | Agent API v1; `asgi://stub` — встроенная заглушка |
| `AGENT_TIMEOUT_SECONDS` | `10` | Таймаут вызова агента |
| `PREMIUM_PERCENT` | `3` | Процент премии |
| `OFFER_TTL_MINUTES` | `30` | Срок жизни оффера |
| `SIMULATION_CASES_PATH` | `tests/harness/test_cases.json` | Набор событий для batch-симулятора |
| `AGENT_DB_PATH` | `agent.sqlite` | Идемпотентность выпуска в реальном графе агента |

**Не указывайте один и тот же SQLite-файл в `SHOP_DATABASE_URL` и
`CLAIMS_DB_PATH`:** таблицы `policies` имеют разные схемы. Связь обеспечивается
одинаковыми `order_id` и `policy_id`, а не общей таблицей.

## Полный сценарий

1. `POST /api/v1/carts` — создать корзину.
2. `POST /api/v1/carts/{cart_id}/items` — добавить товар, например `prod-001`.
3. `POST /api/v1/carts/{cart_id}/insurance-offer` — получить оффер.
4. `POST /api/v1/checkout` с `offer_id`, `insurance_decision="accepted"` и
   заголовком `Idempotency-Key` — создать заказ и выпустить полис.
5. `POST /api/v1/claims` с `policy_id` из checkout — подать заявление и получить
   вердикт, сумму, `clause_id` и цитату.

После успешного выпуска магазин автоматически регистрирует полис в
claims-контуре с неизменяемым снимком условий. Ручной `POST /api/v1/policies`
для этого сценария не нужен. Повтор checkout с тем же ключом не создаёт дубль
и повторно проверяет синхронизацию.

### Упрощённая демонстрация

`POST /api/v1/demo/claim` сам находит выпущенный полис по `order_id`:

```json
{
  "order_id": "order-...",
  "risk_code": "FALL",
  "damage_amount": "10000.00",
  "description": "Необязательное описание"
}
```

`occurred_at` можно передать в ISO 8601; если поле отсутствует, используется
текущее время. Ответ `201` содержит `order_id`, `policy_id`, `claim_id`,
`verdict`, `amount`, `amount_rub`, `clause_id`, `citation` и полный объект `claim`.
Для отказа можно использовать `risk_code="THEFT_STREET"`; вернутся
`EXCLUSION-7` и цитата `П. 3.4`.

### «Что если?» до покупки

`POST /api/v1/carts/{cart_id}/what-if` считает гипотетический случай по текущей
корзине тем же калькулятором, что и реальные заявления:

```bash
curl -X POST localhost:8000/api/v1/carts/cart-1/what-if \
  -H 'Content-Type: application/json' \
  -d '{"risk_code":"FALL","damage_amount":"89990.00"}'
```

Ответ содержит `verdict`, `amount`, `clause_id`, `citation`, `message` и
`breakdown` — расшифровку шагов (износ, лимит, франшиза). Заявление не
создаётся. Неизвестный риск возвращает `422 UNKNOWN_RISK_CODE`, а не выдуманный
пункт правил.

`POST /api/v1/carts/{cart_id}/insurance-offer` дополнительно возвращает
`warnings`: гарантия производителя, страховая сумма ниже цены товара
(`LIMIT-1`) и уже действующий полис по этому товару у того же контакта (если в
теле запроса передан `customer_contact`). Подробности — `docs/what-if-api.md`.

Дополнительно доступны `GET /api/v1/claims/{claim_id}`,
`GET /api/v1/policies/{policy_id}/claims`,
`GET /api/v1/policies/{policy_id}/conditions` и simulator-endpoints.

## Ошибки

Магазин и claims возвращают единый объект:

```json
{"code": "VALIDATION_ERROR", "message": "…", "details": {}}
```

Если полис выпущен, но не записан в claims-реестр, checkout возвращает
`500 CLAIMS_SYNC_FAILED` с `order_id` и `policy_id`. Заказ и полис сохраняются;
повтор с тем же `Idempotency-Key` повторяет синхронизацию.

## Проверка

```bash
python -m pytest
python tests/harness/run_tests.py --report report.json
```

`python -m pytest` запускает и `tests/unit`, и `tests/shop`. На момент интеграции
Issue #14 + киллер-фичи: **206 тестов**. Интеграционные тесты используют отдельные временные
SQLite-базы и встроенную заглушку агента.

## Развёртывание MVP

- Запускайте один Uvicorn-процесс `backend.shop.main:create_app --factory` на
  порту `8000`; отдельный claims-сервис не требуется.
- Сделайте `shop.db`, `claims.sqlite3` и, при использовании реального графа,
  `agent.sqlite` постоянными файлами/томами. Резервное копирование должно
  включать обе основные БД.
- Для SQLite используйте один worker и не запускайте несколько реплик с общим
  файлом. Для горизонтального масштабирования потребуется переход на PostgreSQL
  и централизованное хранилище идемпотентности агента.
- В production задайте реальный `AGENT_BASE_URL`, ограничьте CORS и не
  используйте демонстрационную заглушку.

## Ключевые решения и ограничения

- Премия и выплата считаются детерминированно; LLM не определяет суммы.
- Симулятор «что если?» вызывает тот же калькулятор, что и claims, поэтому его
  ответ совпадает с реальным заявлением (проверено тестом).
- Условия версионируются через `terms_version`; claims хранит снимок правил.
- Checkout и выпуск полиса идемпотентны; заказ не удаляется при сбое агента.
- `GET /api/v1/policies/{policy_id}` в едином приложении сохраняет контракт
  магазина `{"policy": …}`. Standalone claims-сервис возвращает `PolicyOut`.
- Seed-каталог и правила находятся в `backend/shop/seed.py`.
- Даты сравниваются как ISO 8601 с учётом часового пояса, а не как строки.
- `customer.name`, начинающееся с `FAIL`, заставляет встроенную заглушку вернуть
  ошибку выпуска для проверки негативного сценария.
