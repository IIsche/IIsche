# ЛисПолис

Демо-интернет-магазин электроники со встроенной защитой покупки. Это frontend для существующего Shop API v1.2; backend не запускается и не изменяется в рамках frontend-интеграции. Публичный демо-деплой: https://site-proto-self.vercel.app

## Технологии

- React, TypeScript, Vite
- Tailwind CSS
- Lucide React
- Vitest, React Testing Library, jsdom

## Локальный запуск

1. Установите зависимости: `npm install`.
2. При необходимости скопируйте `.env.example` в `.env.local`.
3. Запустите frontend: `npm run dev`.
4. Vite обслуживает приложение на `http://localhost:5173` и проксирует `/api/v1` на `http://127.0.0.1:8000`.

Shop API должен быть запущен отдельно на порту 8000. Если API доступен по другому адресу, укажите его в `SHOP_API_ORIGIN`; браузер продолжит обращаться к относительному `/api/v1`, а прокси останется серверной частью Vite.

При недоступности API приложение показывает последний сохранённый каталог с предупреждением об устаревших данных. Если успешного каталога ещё нет, отображаются явно помеченные демо-товары; добавление их в корзину отключено. Запрос можно повторить. Checkout и страховое заявление считаются успешными только после подтверждённого ответа API.

## Интегрированные сценарии

- Каталог загружается из `GET /api/v1/products`; корзина синхронизируется через Shop API.
- Объяснение покрытия и выдержки из правил берутся из `GET /api/v1/products/{product_id}/coverage`.
- Перед оформлением запрашивается предложение через `POST /api/v1/carts/{cart_id}/insurance-offer`; премия берётся из `offer.premium`.
- Checkout использует `POST /api/v1/checkout` и обязательный `Idempotency-Key`. Перед оформлением покупатель вводит имя и контакт (email или телефон); frontend проверяет поля и передаёт их в `customer.name` и `customer.contact` для каждого оформляемого товара.
- Полисы обновляются через `GET /api/v1/policies/{policy_id}`. В Shop API v1.2 нет списка заказов/полисов, поэтому временно frontend хранит checkout IDs и историю демо-заявлений в `localStorage` этого браузера. Эти данные не синхронизируются между устройствами и могут исчезнуть при очистке хранилища. TODO: заменить локальную историю customer-scoped endpoint'ом, когда backend определит маршрут и проверку принадлежности данных.
- Админ-панель отправляет демонстрационное заявление на `POST /api/v1/demo/claim`; история заявления хранится в браузере.

## Vercel

Vite proxy работает только в dev-сервере и не настраивает production-переадресацию. Для Vercel задайте `VITE_API_BASE_URL` как публичный HTTPS API origin с путём `/api/v1` (например, `https://shop-api.example.com/api/v1`) либо настройте серверный rewrite на Shop API. Не указывайте `localhost` или `127.0.0.1` в браузерном URL.

`SHOP_API_ORIGIN` — адрес upstream только для Vite dev proxy; он не публикуется во frontend bundle. `VITE_API_BASE_URL` — публичный адрес API, если выбран прямой HTTPS-вызов из браузера. Пример `shop-api.example.com` — заглушка: для production нужен реальный публичный HTTPS-адрес от backend/deployment-команды; без него Vercel нельзя подключить к работающему API.

## Деплой frontend на VDS

Инструкции для пользовательского тестирования через Nginx и same-origin proxy находятся в [`deploy/README.md`](deploy/README.md); конфиг Nginx — в [`deploy/nginx/lispolis.conf`](deploy/nginx/lispolis.conf). Эти файлы описывают только frontend-часть: backend и AI должны быть развернуты отдельно.

## Проверки

- `npm test` — unit- и smoke-тесты (backend не требуется; API вызовы замоканы).
- `npm run test:watch` — запуск тестов в watch-режиме.
- `npm run build`
- `npm run lint`
