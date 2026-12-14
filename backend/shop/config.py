# -*- coding: utf-8 -*-
"""Настройки магазина. Переопределяются переменными окружения."""
import os
from dataclasses import dataclass, field
from datetime import timedelta, timezone

# Часовой пояс контура: Екатеринбург (UTC+5). Даты — ISO 8601 с tz.
TZ = timezone(timedelta(hours=5))


@dataclass
class Settings:
    database_url: str = "sqlite:///./shop.db"
    # Отдельная SQLite-база claims-контура: её схема policies отличается от shop.db.
    claims_db_path: str = "claims.sqlite3"
    # URL ИИ-агента (Agent API v1 + /check-coverage). Таймаут <3 с, чтобы
    # демо успевало отдать template-based fallback.
    # Специальное значение "asgi://stub" включает встроенную заглушку агента.
    agent_base_url: str = "http://localhost:8001"
    agent_timeout_seconds: float = 2.5
    premium_percent: int = 3
    offer_ttl_minutes: int = 30
    # Максимум пунктов в объяснении агента (согласование с разработчиком агента)
    explanation_summary_limit: int = 6
    # CORS для фронтенда: "*" локально или список origin через запятую в проде.
    cors_origins: str = "*"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("SHOP_DATABASE_URL", cls.database_url),
            claims_db_path=os.getenv("CLAIMS_DB_PATH", cls.claims_db_path),
            agent_base_url=os.getenv("AGENT_BASE_URL", cls.agent_base_url),
            agent_timeout_seconds=float(
                os.getenv("AGENT_TIMEOUT_SECONDS", cls.agent_timeout_seconds)
            ),
            premium_percent=int(os.getenv("PREMIUM_PERCENT", cls.premium_percent)),
            offer_ttl_minutes=int(os.getenv("OFFER_TTL_MINUTES", cls.offer_ttl_minutes)),
            cors_origins=os.getenv("CORS_ORIGINS", cls.cors_origins),
        )


def now_tz():
    """Текущее время в tz контура (datetime с tzinfo)."""
    from datetime import datetime

    return datetime.now(TZ)
