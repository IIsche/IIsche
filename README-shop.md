# Единый HTTP API «Страховка в один клик»

FastAPI + SQLite по утверждённым контрактам `docs/api-contract.md`,
`docs/data-model.md`, `docs/agent-contract.md` и `docs/claims-api.md`;
LLM-режим агента — `docs/agent-llm.md`.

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
`http://localhost:8001`, и запустите сервис агента согласно его документации.
Чтобы агент отвечал через GigaChat, задайте `GIGACHAT_CREDENTIALS` и
`GIGACHAT_SCOPE`: без них сервис работает детерминированно. Подробности —
`docs/agent-llm.md`.

```bash
export GIGACHAT_CREDENTIALS=<key>
export GIGACHAT_SCOPE=GIGACHAT_API_PERS
```

## Требования к Python

Используйте Python 3.11 или 3.12. Python 3.14+ может быть несовместим с
бинарными пакетами зависимостей проекта.

## Запуск трёх компонентов

### Windows PowerShell

Готовые скрипты находятся в `docs/reports/backend1-2026-12-14/scripts/`:
`setup.ps1` устанавливает зависимости, а `run-agent.ps1`, `run-shop.ps1` и
`run-frontend.ps1` запускают Agent API, Shop API и frontend в отдельных
терминалах. Скрипт агента запрашивает ключ интерактивно и не сохраняет его
в файл.

### Linux/macOS

Выполняйте команды из корня репозитория в трёх терминалах после установки
зависимостей. Ключ передаётся только через окружение текущей оболочки.

```bash
# Terminal 1: Agent API, порт 8001
export CLOUD_RU_API_KEY=<key>
python -m uvicorn backend.agent.service:app --host 127.0.0.1 --port 8001

# Terminal 2: Shop API, порт 8000
export AGENT_BASE_URL=http://127.0.0.1:8001
export AGENT_TIMEOUT_SECONDS=30
python -m uvicorn backend.shop.main:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 3: Frontend, порт 5173
cd site
npm run dev
```

## Таймауты

Frontend ожидает ответа coverage до 35 секунд (было 3 секунды). Причина:
реальный LLM Cloud.ru/GigaChat отвечает дольше детерминированного fallback.

По умолчанию `AGENT_TIMEOUT_SECONDS=2.5`; демонстрационный `run-shop.ps1`
и приведённая выше команда задают `AGENT_TIMEOUT_SECONDS=30`. Поэтому frontend
ждёт дольше backend и не обрывает запрос раньше серверного таймаута.

## Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SHOP_DATABASE_URL` | `sqlite:///./shop.db` | БД каталога, корзин, заказов и полисов магазина |
| `CLAIMS_DB_PATH` | `claims.sqlite3` | БД claims-реестра, снимков условий и заявлений |
| `AGENT_BASE_URL` | `http://localhost:8001` | Agent API v1 + `/check-coverage`; `asgi://stub` — встроенная заглушка |
| `AGENT_TIMEOUT_SECONDS` | `2.5` | Таймаут вызова агента (<3 с, иначе fallback/408) |
| `PREMIUM_PERCENT` | `3` | Процент премии |
| `OFFER_TTL_MINUTES` | `30` | Срок жизни оффера |
| `SIMULATION_CASES_PATH` | `tests/harness/test_cases.json` | Набор событий для batch-симулятора |
| `AGENT_DB_PATH` | `agent.sqlite` | Идемпотентность выпуска в реальном графе агента |
| `CORS_ORIGINS` | `*` | Origin фронтенда для CORS; в проде — список через запятую |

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

Дополнительно доступны `GET /api/v1/claims/{claim_id}`,
`GET /api/v1/policies/{policy_id}/claims`,
`GET /api/v1/policies/{policy_id}/conditions` и simulator-endpoints.

### Проверка покрытия через агент

- `POST /api/v1/agent/check-coverage` — strict-прокси к агенту:
  `{"product_id": "prod-001"}`. Ошибки: `502 AGENT_UNAVAILABLE`,
  `408 AGENT_TIMEOUT`, `422 INVALID_RESPONSE_SCHEMA`.
- `POST /api/v1/demo/coverage-check` — упрощённая демонстрация: тот же
  запрос, но при таймауте/невалидном ответе возвращает `200` с
  template-based `summary` и `fallback: true`.
- Таймаут агента — 2.5 с (`AGENT_TIMEOUT_SECONDS`), поэтому демо не зависает.
- Ответ содержит `summary`, `clause_ids`, `source` (`agent`/`template`),
  `fallback`, `fallback_reason` (при fallback), `product_id`,
  `insurance_product_id`, `terms_version`.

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
Issue #14: **196 тестов**. Интеграционные тесты используют отдельные временные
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
- Условия версионируются через `terms_version`; claims хранит снимок правил.
- Checkout и выпуск полиса идемпотентны; заказ не удаляется при сбое агента.
- `GET /api/v1/policies/{policy_id}` в едином приложении сохраняет контракт
  магазина `{"policy": …}`. Standalone claims-сервис возвращает `PolicyOut`.
- Seed-каталог и правила находятся в `backend/shop/seed.py`.
- Даты сравниваются как ISO 8601 с учётом часового пояса, а не как строки.
- `customer.name`, начинающееся с `FAIL`, заставляет встроенную заглушку вернуть
  ошибку выпуска для проверки негативного сценария.
