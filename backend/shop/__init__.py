# -*- coding: utf-8 -*-
"""Магазин: HTTP API «Страховка в один клик» (FastAPI + SQLite).

Структура пакета:
- config      — настройки (БД, агент, таймауты, процент премии);
- errors      — единый формат ошибки и обработчики;
- db          — подключение к SQLite;
- models      — таблицы по docs/data-model.md;
- schemas     — Pydantic-схемы запросов/ответов по docs/api-contract.md;
- seed        — стартовое наполнение (каталог, страховой продукт, правила);
- money       — детерминированные денежные расчёты (ADR-3);
- agent_client — клиент ИИ-агента (Agent API v1 + /check-coverage, timeout 2.5 с);
- services    — бизнес-логика (каталог, корзина, страхование, заказы);
- main        — FastAPI-приложение и маршруты /api/v1.
"""

