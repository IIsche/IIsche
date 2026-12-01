# Магазин: HTTP API «Страховка в один клик» (Backend-1)

FastAPI + SQLite по утверждённым контрактам: `docs/api-contract.md` v1.2,
`docs/data-model.md` v1.0, `docs/agent-contract.md` (Agent API v1).
Задачи бэклога: B1-06 … B1-15 (среда–четверг первой недели).

## Структура

```
backend/shop/            API магазина (пакет)
  main.py                FastAPI-приложение, маршруты /api/v1 (13 эндпоинтов)
  models.py              Таблицы: Product, InsuranceProduct, CoverageRule,
                         Cart, CartItem, InsuranceOffer, Order, OrderItem, Policy
  seed.py                10 товаров, страховой продукт, 14 правил покрытия
  services/              Бизнес-логика: catalog, cart, insurance, orders
  agent_client.py        Клиент ИИ-агента (3 операции, timeout 10 с)
  errors.py              Единый формат ошибки {code, message, details}
agent_stub/              Заглушка ИИ-агента (core.py + HTTP-обёртка app.py)
tests/shop/              30 автотестов: test_wednesday.py, test_thursday.py
```

## Запуск

```bash
pip install -r requirements-shop.txt

# 1) заглушка агента (пока нет реального сервиса агента)
python -m uvicorn agent_stub.app:app --port 8100

# 2) магазин
python -m uvicorn backend.shop.main:app --port 8000
```

Swagger: http://127.0.0.1:8000/docs

### Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SHOP_DATABASE_URL` | `sqlite:///./shop.db` | путь к БД SQLite |
| `AGENT_BASE_URL` | `http://127.0.0.1:8100` | URL ИИ-агента; `asgi://stub` — встроенная заглушка без поднятия сервиса |
| `AGENT_TIMEOUT_SECONDS` | `10` | таймаут вызова агента |
| `PREMIUM_PERCENT` | `3` | процент премии (правило PERCENT_OF_PRODUCT_PRICE) |
| `OFFER_TTL_MINUTES` | `30` | срок жизни оффера |

## Проверка

```bash
pytest tests/shop -q        # 30 тестов
```

## Ключевые решения

- Премия и суммы заказа считает backend детерминированно (ADR-3):
  3 % от суммы корзины, округление до рублей ROUND_HALF_UP.
- Оффер хранит `cart_snapshot_hash`: изменение корзины делает его
  устаревшим (checkout → 409 `OFFER_OUTDATED`).
- Checkout идемпотентен по заголовку `Idempotency-Key`; повтор даёт 200
  с существующим заказом и не вызывает агента второй раз.
- Выпуск полиса синхронный: заказ фиксируется транзакцией, полис — `issuing`,
  после ответа агента — `issued`/`failed` с кодом ошибки. Заказ не теряется.
- Агент никогда не определяет цену и не придумывает пункты: backend
  валидирует `clause_ids` (строгое подмножество переданных правил) и выбор
  продукта (существует, активен, покрывает категории корзины).

## Тестовые хуки заглушки агента

- `customer.name`, начинающееся с `FAIL` → операция выпуска явно возвращает
  `failed` (проверка ветки `POLICY_ISSUANCE_FAILED`).
