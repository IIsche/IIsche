# Отчёт Backend-1 за 14 декабря 2026

Исполнитель: Backend-1 (Voldemurik)  
Контур: локальная интеграция Frontend → Shop API → LLM Agent (Cloud.ru)  
База ветки отчёта: `origin/main`, commit `717c011` (PR #30 уже слит)

## 1. Итог

Локально запущены три компонента:

- frontend — `http://127.0.0.1:5173`;
- магазин FastAPI — `http://127.0.0.1:8000`;
- реальный агент FastAPI — `http://127.0.0.1:8001`.

Магазин подключён к отдельному агенту через `AGENT_BASE_URL=http://127.0.0.1:8001`; встроенная заглушка `asgi://stub` в основном сценарии не используется.

Проверены каталог, корзина, страховой оффер, checkout, создание и просмотр полиса, получение объяснения покрытия. Для LLM настроен OpenAI-совместимый API Cloud.ru с моделью `GigaChat/GigaChat-4-37B-A3`. Обработана недоступность агента: магазин возвращает HTTP 502, а frontend показывает понятное сообщение.

Подготовка VDS в данный отчёт не входит.

## 2. Статус плановых пунктов

| Пункт | Статус | Подтверждение |
|---|---|---|
| Обновить PR #30, проверить совместимость с PR #31 и слить оба | Частично | База отчёта содержит merge PR #30 (`717c011`). Изменения PR #31 и увеличение таймаута применены в рабочем коде; самостоятельное слияние PR #31 в рамках проверки не выполнялось |
| Запустить frontend `5173`, магазин `8000`, агент `8001` | Выполнено | Uvicorn запущен на `8000` и `8001`; frontend открыт на `5173`; health checks возвращают 200 |
| Установить `AGENT_BASE_URL`, исключить заглушку | Выполнено | Shop вызывает отдельный Agent API на `127.0.0.1:8001`; в логах агента есть recommend/explain/issue |
| Пройти каталог → корзина → coverage → checkout → полис | Выполнено | `GET /products` 200, добавление позиций 201, offer 201, checkout 201, `GET /policies/{id}` 200, coverage 200 |
| Пройти заявление → вердикт с цитатой | Не подтверждено | В предоставленных логах нет `POST /api/v1/claims` или `/demo/claim`; требуется отдельная проверка |
| Проверить недоступность агента | Выполнено на уровне API и UI | После остановки `8001` `POST /insurance-offer` вернул 502; UI показал «ИИ-агент временно недоступен» |
| Проверить timeout | Частично | Выявлен клиентский timeout 3 с; frontend увеличен до 35 с, shop — до 30 с; серверный 408 отдельно не воспроизводился |
| Проверить невалидный ответ агента | Не выполнено | Ручной тест с malformed JSON / неизвестным `clause_id` не проводился |
| Проверить повторный checkout с тем же `Idempotency-Key` | Не выполнено | Повтор идентичного запроса и сравнение `order_id` не зафиксированы |

## 3. Подтверждённые HTTP-результаты

По логам Shop API:

- `GET /api/v1/health` → `200 OK`;
- `GET /api/v1/products` → `200 OK`;
- `POST /api/v1/carts` → `201 Created`;
- `POST /api/v1/carts/{cart_id}/items` → `201 Created`;
- `POST /api/v1/carts/{cart_id}/insurance-offer` → `201 Created`;
- `POST /api/v1/checkout` → `201 Created`;
- `GET /api/v1/policies/{policy_id}` → `200 OK`;
- `GET /api/v1/products/{product_id}/coverage` → `200 OK`;
- при остановленном агенте `POST /api/v1/carts/{cart_id}/insurance-offer` → `502 Bad Gateway`.

По логам Agent API:

- `GET /health` → `200 OK`;
- `POST /v1/explain-coverage` → `200 OK`;
- `POST /v1/recommend-policy` → `200 OK`;
- `POST /v1/issue-policy` → `200 OK`.

Ответ `explain-coverage` содержит `request_id`, `explanation.summary` и `clause_ids`: `COVERAGE-1`, `COVERAGE-2`, `COVERAGE-4`, `LIMIT-1`, `EXCLUSION-7`, `EXCLUSION-8`.

## 4. Выполненные изменения

### Подключение Cloud.ru

В `backend/agent/llm.py` добавлен выбор OpenAI-совместимого провайдера:

- `CLOUD_RU_API_KEY` — API-ключ Cloud.ru;
- `CLOUD_RU_MODEL` — по умолчанию `GigaChat/GigaChat-4-37B-A3`;
- `CLOUD_RU_BASE_URL` — по умолчанию `https://foundation-models.api.cloud.ru/v1`.

Прежний GigaChat provider сохранён: если Cloud.ru-ключ не задан, используется исходная логика `GIGACHAT_CREDENTIALS` / `GIGACHAT_ACCESS_TOKEN`. `AGENT_LLM=off` сохраняет возможность принудительного отключения LLM.

В `requirements.txt` добавлен `langchain-openai>=1,<2`.

Отдельный тест Cloud.ru первоначально вернул HTTP 402; после пополнения баланса модель вернула осмысленный `message.content` и `finish_reason=stop`. Последующие вызовы агента на `8001` завершались 200 без сообщений `No such model` и `deterministic fallback`.

### Таймауты

Для реального LLM первоначального frontend-таймаута 3 секунды оказалось недостаточно.

Изменено в `site/src/api/shopApi.ts`:

- `COVERAGE_REQUEST_TIMEOUT_MS`: `3_000` → `35_000`;
- сообщение об ошибке обновлено на 35 секунд.

Shop запускался с `AGENT_TIMEOUT_SECONDS=30`, поэтому frontend ожидает дольше backend и не обрывает запрос раньше него.

Тест `site/src/api/shopApi.test.ts` обновлён под 35 секунд. Результат: **13/13 тестов файла прошли**.

### Среда запуска

В процессе выявлены и устранены локальные проблемы зависимостей Python, включая несовместимые бинарные пакеты в виртуальном окружении. После пересоздания окружения и установки зависимостей сервисы запустились. Это не потребовало изменения бизнес-логики проекта.

## 5. Обнаруженные проблемы и дальнейшие действия

| Проблема / задача | Статус | Ответственный / действие |
|---|---|---|
| Кириллица искажалась при выводе PowerShell | Диагностировано | Backend-1: использовать UTF-8 и Python `json.dumps(..., ensure_ascii=False)` для проверки JSON |
| GigaChat API Сбера возвращал `404 No such model` | Обойдено через Cloud.ru | Backend-1 + AI-инженер: позже согласовать единую production-конфигурацию |
| Cloud.ru вернул HTTP 402 | Решено | Backend-1: баланс проекта пополнен, запросы пошли |
| Frontend обрывал coverage через 3 с | Исправлено локально | Backend-1 + frontend: ревью и перенос изменения 35 с |
| Серверный 408 не воспроизведён | Открыто | Backend-1: проверить малый `AGENT_TIMEOUT_SECONDS` |
| Невалидный ответ агента не проверен вручную | Открыто | Backend-1 + AI-инженер: malformed JSON и неизвестный `clause_id`, ожидать 422 |
| Идемпотентность checkout не подтверждена повтором | Открыто | Backend-1: повторить тот же запрос и ключ, сравнить `order_id`, исключить дубли |
| Claims и вердикт с цитатой не проверены | Открыто | Backend-1: `POST /api/v1/demo/claim` или `/claims`, проверить `clause_id` и `citation` |
| PR #31 и локальные изменения Cloud.ru/timeout требуют интеграционного ревью | Открыто | Backend-1 + frontend + AI-инженер: тесты, review, затем merge |

## 6. Как воспроизвести запуск

Ветка содержит изменённые исходные файлы, PowerShell-скрипты и очищенные от секретов логи.

Требования: Windows PowerShell, Python с поддержкой установленных зависимостей, Node.js 18+, API-ключ Cloud.ru с доступом к модели и положительным балансом.

### 6.1. Установка

Из корня репозитория:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
& ".\docs\reports\backend1-2026-12-14\scripts\setup.ps1"
```

### 6.2. Терминал 1 — Agent API `8001`

```powershell
& ".\docs\reports\backend1-2026-12-14\scripts\run-agent.ps1"
```

Скрипт запросит Cloud.ru API-ключ, если `CLOUD_RU_API_KEY` не задан. Ключ не сохраняется в файлы.

Проверка из другого терминала:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
```

### 6.3. Терминал 2 — Shop API `8000`

```powershell
& ".\docs\reports\backend1-2026-12-14\scripts\run-shop.ps1"
```

Проверка:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

Swagger: `http://127.0.0.1:8000/docs`.

### 6.4. Терминал 3 — Frontend `5173`

```powershell
& ".\docs\reports\backend1-2026-12-14\scripts\run-frontend.ps1"
```

Открыть `http://127.0.0.1:5173/`.

### 6.5. Проверка `explain-coverage`

```powershell
python -c "import json,httpx; data=json.load(open('tests/fixtures/explain-coverage.json',encoding='utf-8')); r=httpx.post('http://127.0.0.1:8001/v1/explain-coverage',json=data); print(json.dumps(r.json(),ensure_ascii=False,indent=2))"
```

### 6.6. Frontend-тесты

```powershell
cd site
npm test -- src/api/shopApi.test.ts
cd ..
```

## 7. Состав комплекта

- `README.md` — настоящий отчёт;
- `scripts/setup.ps1` — создание окружения и установка зависимостей;
- `scripts/run-agent.ps1` — запуск Cloud.ru Agent API на `8001`;
- `scripts/run-shop.ps1` — запуск Shop API на `8000` с timeout 30 с;
- `scripts/run-frontend.ps1` — запуск Vite на `5173`;
- `evidence/` — предоставленные PowerShell-логи с удалёнными API-ключами;
- `backend/agent/llm.py` — Cloud.ru provider с сохранением исходного GigaChat provider;
- `requirements.txt` — зависимость `langchain-openai`;
- `site/src/api/shopApi.ts` — frontend timeout 35 с;
- `site/src/api/shopApi.test.ts` — обновлённый тест timeout.

## 8. Замечание по безопасности

В исходных присланных логах присутствовал API-ключ. В копиях `evidence/` он удалён. Ранее раскрытый ключ необходимо отозвать/перевыпустить в Cloud.ru и далее передавать только через переменные окружения или секретное хранилище. Ключи не должны попадать в Git, отчёты, скриншоты и чаты.
