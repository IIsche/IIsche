# Отчёт VDS-деплой IIsche — 2026-12-15

Исполнитель: OpenClaw-агент (Kimi K2) по запросу команды.
Контур: VDS `138.16.175.135` (v3331656.hosted-by-vdsina.ru), root, Ubuntu 22.04.5 LTS, 4 CPU / 7.8 GiB RAM / 148 GB disk.
База сборки: PR #37, head `26ccb8d` (`docs/backend1-report-2026-12-14`): Shop API + Agent API (Cloud.ru) + frontend «ЛисПолис».

## 1. Итог

На VDS развёрнуты и работают три компонента единым сценарием:

| Компонент | Адрес | Статус |
|---|---|---|
| Shop API (FastAPI) | `http://138.16.175.135:8000` | active, health 200 |
| Agent API (LLM-агент) | `http://127.0.0.1:8001` (только localhost) | active, health 200 |
| Frontend (Vite dev, прокси `/api/v1` → Shop API) | `http://138.16.175.135:5173` | active, HTTP 200 |

Сквозной сценарий подтверждён извне (не только с localhost VDS):
каталог → корзина → оффер → checkout → полис `POL-2026-000001` (status `issued`) →
coverage через агента → заявление с выплатой (`payout`, 7500 ₽, `COVERAGE-1`) →
заявление с отказом (`denial`, `EXCLUSION-7`, цитата `П. 3.4`).
Идемпотентность checkout подтверждена: повтор с тем же `Idempotency-Key` вернул
HTTP 200 и прежний `order_id`.

## 2. Окружение VDS

- Ubuntu 22.04.5 LTS (systemd 249); Python 3.12.16 (deadsnakes); Node v22.24.0 (NodeSource); git 2.34.1.
- Python 3.14+ не использовался (несовместимость бинарных зависимостей, см. PR #37).
- Firewall: публично открыты только `8000/tcp` (Shop API) и `5173/tcp` (frontend); `8001` слушает `127.0.0.1`.

## 3. Установка и запуск

Скрипт `scripts/vds-deploy.sh` (idempotent, запуск от root):

1. `apt`: `git`, `curl`; Python 3.12 + venv (deadsnakes для jammy); Node.js 22 (NodeSource).
2. Клон в `/opt/iische`, checkout `26ccb8d` (head PR #37).
3. `.venv` + `pip install -r requirements.txt`; `npm ci` в `site/`.
4. Каталог данных `/opt/iische/data/` (`shop.db`, `claims.sqlite3`, `agent.sqlite`).
5. systemd-юниты (`systemctl enable --now`):
   - `iische-agent.service` — `uvicorn backend.agent.service:app --host 127.0.0.1 --port 8001`, `EnvironmentFile=/etc/iische/agent.env` (права `600`);
   - `iische-shop.service` — `uvicorn backend.shop.main:create_app --factory --host 0.0.0.0 --port 8000`, `AGENT_BASE_URL=http://127.0.0.1:8001`, `AGENT_TIMEOUT_SECONDS=30`;
   - `iische-frontend.service` — `npm run dev -- --host 0.0.0.0 --port 5173` в `site/`, прокси `/api/v1` → `http://127.0.0.1:8000`.
6. Smoke-check: health обоих API + `HTTP 200` фронта.

Результат прогона: `DEPLOY OK`, все три сервиса `active`.

## 4. Проверки (E2E)

Скрипт `scripts/smoke.sh` (исправлена обработка тел ответов: тело и HTTP-код
раздельно; в первой версии смоук-скрипта парсинг JSON цепочки ломался — баг
скрипта, не API). Evidence: каталог `evidence/` (не коммитится, см. `.gitignore`).

| Шаг | Результат |
|---|---|
| `GET /api/v1/products` | 200, 10 товаров (`evidence/01-catalog.json`) |
| `POST /api/v1/carts` + item (`prod-001`) | 201, корзина `cart-cf057568`, total 89990 |
| `POST .../insurance-offer` | 201, премия 2700 (3%), покрытие 50000 (`04-offer.json`) |
| `POST /api/v1/checkout` (+`Idempotency-Key`) | 201, `order-5672802e`, `policy-95f55759` → `POL-2026-000001`, `issued` (`05-checkout.json`) |
| Повтор checkout с тем же ключом | 200, тот же `order_id` — дубль не создан (`05b-checkout-replay.json`) |
| `GET /api/v1/policies/{id}` | 200, `issued` (`06-policy.json`) |
| `GET /api/v1/products/prod-001/coverage` | 200, 12 строк summary, 14 пунктов — через агента (`07-coverage.json`) |
| `POST /v1`-агент напрямую `/check-coverage` | 200, контрактный summary + `clause_ids` (`11-agent-check-coverage.json`) |
| `POST /api/v1/demo/claim` (FALL, 10000) | 201, `payout`, 7500 ₽, `COVERAGE-1` (`08-claim-payout.json`) |
| `POST /api/v1/demo/claim` (THEFT_STREET) | 201, `denial`, `EXCLUSION-7`, цитата `П. 3.4` (`09-claim-denial.json`) |
| Frontend `/` и прокси `/api/v1/products` | 200 / 200, 10 товаров (`10-frontend-proxy-products.json`) |

Все проверки выполнялись с хоста вне VDS (через публичный IP) — подтверждена
доступность снаружи, а не только внутри сервера.

## 5. Проблемы и решения

| Проблема | Решение |
|---|---|
| Локальный pytest на машине исполнителя: Python 3.14 на хосте несовместим | Использован Python 3.12; на VDS ставится 3.12 через deadsnakes |
| Баг первой версии `smoke.sh`: тело ответа и HTTP-код писались в один файл, парсинг цепочки ломался | Переписан: `curl -o body.json -w '%{http_code}'`, код в лог; API при этом был здоров |
| SSH-доступ: ключ исполнителя не был авторизован | В `authorized_keys` root добавлен публичный ключ агента; приватные ключи команды не копировались |
| `CLOUD_RU_API_KEY` | Только в `/etc/iische/agent.env` (600, root) и окружении процесса; в git/логи/отчёт не попадает |

## 6. Управление сервисами

```bash
systemctl status iische-agent iische-shop iische-frontend
journalctl -u iische-shop -f
bash /root/iische-smoke.sh http://127.0.0.1:8000 http://127.0.0.1:8001 http://127.0.0.1:5173 /root/iische-evidence
```

Публичные адреса: фронт `http://138.16.175.135:5173`, API `http://138.16.175.135:8000` (Swagger `/docs`).

## 7. Замечания по безопасности

- `8001` (Agent API) доступен только с localhost — фронт ходит к агенту через Shop API.
- Ключ Cloud.ru хранится только на VDS; рекомендуется ротация после завершения хакатона и мониторинг баланса (в PR #37 был случай HTTP 402).
- CORS у агента `*` — допустимо для хакатона, в проде сузить.
- Vite dev-сервер — демонстрационный режим; для прод-деплоя собрать статику (`npm run build`) и отдавать через nginx с TLS.

## 8. Не закрыто / следующие шаги

- PostgreSQL вместо SQLite при росте нагрузки (ADR-1 допускает).
- Настроить nginx + TLS (домен) для публичного демо.
- Ротация `CLOUD_RU_API_KEY` после хакатона.
