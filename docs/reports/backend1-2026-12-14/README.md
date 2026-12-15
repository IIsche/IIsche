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
| Пройти заявление → вердикт с цитатой | Подтверждено автотестами | `POST /api/v1/claims` и `/demo/claim`: payout с `COVERAGE-1` / `П. 2.1`, denial с `EXCLUSION-7` / `П. 3.4` |
| Проверить недоступность агента | Выполнено на уровне API и UI | После остановки `8001` `POST /insurance-offer` вернул 502; UI показал «ИИ-агент временно недоступен» |
| Проверить timeout | Подтверждено автотестами | `AGENT_TIMEOUT` преобразуется в HTTP 408; frontend-таймаут увеличен до 35 с, демонстрационный shop-timeout — 30 с |
| Проверить невалидный ответ агента | Подтверждено автотестами | Некорректная схема и неизвестный `clause_id` возвращают HTTP 422 `INVALID_RESPONSE_SCHEMA`; demo использует template fallback |
| Проверить повторный checkout с тем же `Idempotency-Key` | Подтверждено автотестами | Повтор возвращает HTTP 200 и прежний `order_id`; Agent API вызывается только один раз, дубль claims-полиса не создаётся |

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

### Автоматическая проверка после ревью

После ревью выполнены 23 целевых теста, все прошли. Проверены:

- полный цикл purchase → policy → claim → verdict с суммой, `clause_id` и цитатой;
- payout и denial через `/api/v1/demo/claim`;
- повтор checkout: HTTP 200, тот же `order_id`, один вызов Agent API и отсутствие дубля claims-полиса;
- серверный timeout → HTTP 408 `AGENT_TIMEOUT`;
- невалидная схема и неизвестный `clause_id` → HTTP 422 `INVALID_RESPONSE_SCHEMA`;
- недоступность Cloud.ru → успешный детерминированный ответ без ошибки клиенту.

Тесты используют изолированные SQLite-базы и mock-транспорт, сетевые вызовы и реальный API-ключ не нужны.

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
| Frontend обрывал coverage через 3 с | Исправлено | Frontend ждёт 35 с; причина и связь с backend-timeout описаны в `README-shop.md` |
| Серверный 408 | Закрыто автотестами | Timeout преобразуется в `AGENT_TIMEOUT` с HTTP 408 |
| Невалидный ответ агента | Закрыто автотестами | Некорректная схема и неизвестный `clause_id` возвращают 422; demo отдаёт template fallback |
| Идемпотентность checkout | Закрыто автотестами | Повтор с тем же ключом возвращает прежний заказ и не вызывает агента повторно |
| Claims и вердикт с цитатой | Закрыто автотестами | Проверены payout и denial, суммы, `clause_id` и `citation` |
| Фрагменты API-ключа в evidence-логах | Логи удалены; требуется ротация | Backend-1: отозвать старый ключ Cloud.ru и выпустить новый; `docs/reports/*/evidence/` добавлено в `.gitignore` |
| Fallback при недоступности Cloud.ru | Закрыто автотестом | `test_cloud_ru_unavailable_falls_back_to_deterministic` подтверждает детерминированный ответ |
| PR #31 и локальные изменения Cloud.ru/timeout требуют интеграционного ревью | Открыто | Backend-1 + frontend + AI-инженер: тесты, review, затем merge |

## 6. Как воспроизвести запуск

Ветка содержит изменённые исходные файлы и PowerShell-скрипты. Evidence-логи из репозитория удалены и не должны добавляться повторно.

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
- `backend/agent/llm.py` — Cloud.ru provider с сохранением исходного GigaChat provider;
- `tests/unit/test_agent_llm.py` — тест детерминированного fallback при недоступности Cloud.ru;
- `requirements.txt` — зависимость `langchain-openai`;
- `site/src/api/shopApi.ts` — frontend timeout 35 с;
- `site/src/api/shopApi.test.ts` — обновлённый тест timeout;
- `README-shop.md` — требования Python, запуск Windows/Linux/macOS и пояснение таймаутов.

Evidence-логи в комплект не входят: каталог `docs/reports/*/evidence/` добавлен в `.gitignore`.

## 8. Замечание по безопасности

При проверке текущей версии и обоих коммитов PR обнаружены незамаскированные фрагменты значений API-ключа в evidence-логах. Все файлы `evidence/` удалены из ветки. Старый ключ Cloud.ru необходимо считать скомпрометированным: отозвать его и выпустить новый до дальнейшего использования.

Удаление файлов новым коммитом не очищает прежние коммиты публичной истории Git, поэтому ротация ключа обязательна. Новый ключ следует передавать только через переменные окружения или секретное хранилище. Ключи не должны попадать в Git, отчёты, логи, скриншоты и чаты.
