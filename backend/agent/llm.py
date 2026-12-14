"""Обвязка над GigaChat: фабрика модели, structured output, tool calling.

Модуль не зависит от узлов графа: узлы передают сюда свои Pydantic-схемы
и инструменты, поэтому циклических импортов нет.

Если креды GigaChat не заданы или пакет ``langchain-gigachat`` не установлен,
``get_chat_model()`` возвращает ``None``, и узлы работают в детерминированном
режиме. Agent API v1 остаётся работоспособным без сети и без ключей — это
требование контракта (ответ всегда 200 + структурированный JSON).
"""

from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "GigaChat"
DEFAULT_SCOPE = "GIGACHAT_API_PERS"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_ROUNDS = 4

_DISABLED = {"0", "off", "false", "no"}
_ENABLED = {"1", "on", "true", "yes"}

_JSON_INSTRUCTION = (
    "Верни только JSON-объект, соответствующий схеме. "
    "Без markdown, без пояснений и без текста до или после JSON."
)


def _env_flag(name: str, default: bool) -> bool:
    """Читает булеву env-переменную в формате 0/1, on/off, true/false."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _ENABLED:
        return True
    if value in _DISABLED:
        return False
    return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, TypeError, ValueError):
        return default


def llm_enabled() -> bool:
    """Включён ли LLM-режим (креды есть и явного запрета нет)."""
    raw = os.environ.get("AGENT_LLM", "").strip().lower()
    if raw in _DISABLED:
        return False
    if os.environ.get("CLOUD_RU_API_KEY"):
        return raw not in _DISABLED
    has_credentials = bool(
        os.environ.get("GIGACHAT_CREDENTIALS")
        or os.environ.get("GIGACHAT_ACCESS_TOKEN")
    )
    if has_credentials:
        return True
    return raw in _ENABLED


def get_chat_model() -> BaseChatModel | None:
    """Создаёт клиент GigaChat или возвращает None, если LLM недоступен.

    Любая проблема (нет пакета, нет кредов, ошибка конфигурации) не роняет
    агент: вызывающий узел просто уходит в детерминированную ветку.
    """
    if not llm_enabled():
        return None

    if os.environ.get("CLOUD_RU_API_KEY"):
        try:
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=os.environ.get(
                    "CLOUD_RU_MODEL", "GigaChat/GigaChat-4-37B-A3"
                ),
                api_key=os.environ["CLOUD_RU_API_KEY"],
                base_url=os.environ.get(
                    "CLOUD_RU_BASE_URL",
                    "https://foundation-models.api.cloud.ru/v1",
                ),
                temperature=_env_float("GIGACHAT_TEMPERATURE", 0.0),
                timeout=_env_float("GIGACHAT_TIMEOUT", 30.0),
                max_retries=int(_env_float("GIGACHAT_MAX_RETRIES", 1)),
                extra_body={"provider": {"sort": "price"}},
            )
        except Exception as exc:
            logger.warning("?? ??????? ??????? Cloud.ru client: %s", exc)
            return None

    try:
        from langchain_gigachat.chat_models import GigaChat
    except ImportError:
        logger.warning("langchain-gigachat не установлен — LLM отключён")
        return None

    options: dict[str, Any] = {
        "model": os.environ.get("GIGACHAT_MODEL", DEFAULT_MODEL),
        "scope": os.environ.get("GIGACHAT_SCOPE", DEFAULT_SCOPE),
        "temperature": _env_float("GIGACHAT_TEMPERATURE", 0.0),
        "timeout": _env_float("GIGACHAT_TIMEOUT", DEFAULT_TIMEOUT),
        "max_retries": int(_env_float("GIGACHAT_MAX_RETRIES", 1)),
        "verify_ssl_certs": _env_flag("GIGACHAT_VERIFY_SSL", False),
        "profanity_check": False,
    }
    credentials = os.environ.get("GIGACHAT_CREDENTIALS")
    if credentials:
        options["credentials"] = credentials
    token = os.environ.get("GIGACHAT_ACCESS_TOKEN")
    if token:
        options["access_token"] = token
    if os.environ.get("GIGACHAT_BASE_URL"):
        options["base_url"] = os.environ["GIGACHAT_BASE_URL"]

    try:
        return GigaChat(**options)
    except Exception as exc:  # noqa: BLE001 — LLM не должен ронять агент
        logger.warning("не удалось создать GigaChat: %s", exc)
        return None


def message_text(message: BaseMessage) -> str:
    """Текст сообщения независимо от формата content (str или блоки)."""
    content = message.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "".join(parts).strip()
    return str(content).strip()


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Достаёт первый JSON-объект из ответа модели, игнорируя ```-обёртки."""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        payload = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _coerce(data: Any, schema: type[BaseModel]) -> BaseModel | None:
    """Приводит ответ модели к схеме: объект, dict или строка JSON."""
    if isinstance(data, schema):
        return data
    if isinstance(data, BaseModel):
        data = data.model_dump()
    if isinstance(data, str):
        data = extract_json_object(data)
    if isinstance(data, dict):
        try:
            return schema.model_validate(data)
        except ValidationError as exc:
            logger.warning("ответ не соответствует %s: %s", schema.__name__, exc)
    return None


def call_structured(
    model: BaseChatModel,
    schema: type[BaseModel],
    messages: list[BaseMessage],
) -> BaseModel | None:
    """Структурированный ответ модели, приведённый к Pydantic-схеме.

    ``messages`` — готовый список сообщений: первым должен идти
    ``SystemMessage`` с ролью (его собирает вызывающий узел). Сначала пробуется
    нативный structured output (function calling), затем обычный вызов с просьбой
    вернуть JSON и разбор текста. ``None`` означает «модель не дала валидный
    ответ» — узел уйдёт в детерминированную ветку.
    """
    try:
        runner = model.with_structured_output(schema)
        parsed = _coerce(runner.invoke(messages), schema)
    except Exception as exc:  # noqa: BLE001 — пробуем текстовый фолбэк
        logger.warning("structured output недоступен: %s", exc)
        parsed = None
    if parsed is not None:
        return parsed

    try:
        answer = model.invoke([*messages, HumanMessage(content=_JSON_INSTRUCTION)])
    except Exception as exc:  # noqa: BLE001 — LLM недоступен, ветка фолбэка
        logger.warning("вызов LLM не удался: %s", exc)
        return None
    return _coerce(message_text(answer), schema)


@dataclass
class ToolLoopResult:
    """Итог цикла «модель -> инструменты -> модель»."""

    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    final_text: str = ""
    rounds: int = 0
    error: str | None = None


def run_tool_loop(
    model: BaseChatModel,
    tools: list[Any],
    messages: list[BaseMessage],
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> ToolLoopResult:
    """Даёт модели самой вызвать инструменты и возвращает трассу вызовов.

    ``messages`` — готовый список сообщений (первым ``SystemMessage`` с ролью);
    он копируется, чтобы накопление ответов модели и результатов инструментов не
    меняло список вызывающей стороны. Модель решает, какие инструменты и в каком
    порядке вызывать; цикл продолжается, пока она не вернёт ответ без
    ``tool_calls`` или пока не исчерпан лимит раундов (защита от бесконечного
    цикла).
    """
    result = ToolLoopResult()
    by_name = {getattr(tool, "name", ""): tool for tool in tools}
    bound = model.bind_tools(tools)
    messages = list(messages)

    try:
        for round_no in range(1, max_rounds + 1):
            result.rounds = round_no
            answer = bound.invoke(messages)
            messages.append(answer)
            calls = getattr(answer, "tool_calls", None) or []
            if not calls:
                result.final_text = message_text(answer)
                return result
            for call in calls:
                name = call.get("name") or ""
                args = call.get("args") or {}
                tool = by_name.get(name)
                if tool is None:
                    payload: Any = {"error": f"unknown tool: {name}"}
                else:
                    try:
                        payload = tool.invoke(args)
                    except Exception as exc:  # noqa: BLE001 — ошибка инструмента
                        payload = {"error": f"{type(exc).__name__}: {exc}"}
                result.tool_calls.append(
                    {"name": name, "args": args, "result": payload}
                )
                messages.append(
                    ToolMessage(
                        content=json.dumps(payload, ensure_ascii=False, default=str),
                        tool_call_id=call.get("id") or "",
                    )
                )
    except Exception as exc:  # noqa: BLE001 — LLM не должен ронять агент
        logger.warning("tool loop прерван: %s", exc)
        result.error = f"{type(exc).__name__}: {exc}"
    return result


__all__ = [
    "DEFAULT_MAX_ROUNDS",
    "ToolLoopResult",
    "call_structured",
    "extract_json_object",
    "get_chat_model",
    "llm_enabled",
    "message_text",
    "run_tool_loop",
]
