# Агент GigaChat + LangGraph

Сервис `backend/agent` был детерминированным конвейером: маршрут выбирался по
ключевым словам, а тексты объяснений собирались шаблонами. Теперь узлы графа
вызывают GigaChat, а шаблоны остались страховкой: если LLM недоступна, сервис
ведёт себя ровно как раньше и не нарушает Agent API v1.

## Схема графа

```text
START
  └→ route_intent            классификатор намерения (LLM или эвристика)
       ├→ recommend_policy   подбор продукта            → END
       ├→ explain_coverage   объяснение условий
       │    └→ reflection    проверка цитат и формата
       │         ├→ explain_coverage  (retry, не больше 2 попыток LLM)
       │         └→ END
       ├→ issue_policy       выпуск полиса (tool calling) → END
       └→ error_handler      неизвестное намерение        → END
```

Узлы и переходы описаны в `backend/agent/graph.py`, бизнес-логика — в
`backend/agent/nodes/handlers.py`, классификатор — в `backend/agent/router.py`,
обвязка над GigaChat — в `backend/agent/llm.py`.

## Соответствие критериям агентности

| Критерий | Балл | Где реализован | Что делает LLM |
| --- | --- | --- | --- |
| Role | 2 | `handlers.SYSTEM_PROMPT` | Роль эксперта по микрострахованию; передаётся первым сообщением (`SystemMessage`) в каждый вызов |
| Reasoning | 2.5 | `router.classify_intent_llm`, `_recommend_with_llm`, `_explain_with_llm` | Выбирает намерение, продукт и формулировки вместо `if`-ов и шаблонов (LLM выбирает намерение и формулировки, но планирование цепочки рассуждений — следующий шаг) |
| Action | 3 | `handlers.TOOLS`, `llm.run_tool_loop` | Сама решает, вызывать `check_operation_id`, `generate_policy_number` или `save_policy`, и в каком порядке |
| Memory | 2 | `graph.build_agent_graph`, `state.messages` | Короткая память диалога через `MemorySaver` и `thread_id`; долговременная — SQLite |
| Reflection | 2 | `handlers.reflection`, `_validate_citations` | Получает `reflection_error` в следующем промпте и исправляет ответ |
| Domain knowledge | 2.5 | `handlers.retrieve_rules` | Отвечает только по правилам, найденным в `coverage_rules` (Поиск по ключевым словам, полноценный RAG — следующий шаг) |
| Autonomy | 3 | `graph.run_agent` | Не задаёт уточняющих вопросов и не ждёт подтверждений: сам выбирает ветку и инструменты |

**Итого: 16.5/21** (честная оценка для защиты; изначально в PR заявлялось 17/21).

## Как включить

```bash
pip install -r requirements.txt          # ставит langchain-gigachat
export GIGACHAT_CREDENTIALS=<authorization key>
export GIGACHAT_SCOPE=GIGACHAT_API_PERS
export GIGACHAT_VERIFY_SSL=false         # тестовый контур НУЦ Минцифры
python -m uvicorn backend.agent.service:app --port 8100
```

Проверка, что модель действительно отвечает:

```bash
curl -s -X POST http://127.0.0.1:8100/v1/explain-coverage \
  -H 'Content-Type: application/json' \
  -d @tests/fixtures/explain-coverage.json | python -m json.tool
```

Ответ остаётся прежним по контракту; факт использования LLM виден во внутреннем
состоянии графа (`llm_used`) и в логах `backend.agent.llm`.

## Переменные окружения

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `AGENT_LLM` | авто | `on` — включить LLM без кредов (для моков), `off` — принудительно выключить |
| `AGENT_LLM_ROUTER` | `auto` | `always` — классифицировать намерение моделью даже при известном endpoint |
| `GIGACHAT_CREDENTIALS` | — | Authorization key GigaChat |
| `GIGACHAT_ACCESS_TOKEN` | — | Готовый access token вместо кредов |
| `GIGACHAT_SCOPE` | `GIGACHAT_API_PERS` | Область доступа |
| `GIGACHAT_MODEL` | `GigaChat` | Имя модели |
| `GIGACHAT_TEMPERATURE` | `0` | Температура: для объяснений нужна стабильность |
| `GIGACHAT_TIMEOUT` | `30` | Таймаут запроса, секунды |
| `GIGACHAT_MAX_RETRIES` | `1` | Повторы HTTP-клиента |
| `GIGACHAT_VERIFY_SSL` | `false` | Проверка сертификата (у тестового контура свой УЦ) |
| `GIGACHAT_BASE_URL` | — | Свой шлюз/прокси |

Без `GIGACHAT_CREDENTIALS` и `GIGACHAT_ACCESS_TOKEN` агент работает
детерминированно — это тот же код, что и раньше, поэтому тесты и демо без
интернета остаются зелёными.

## Reasoning: структурированный ответ

Узлы просят модель вернуть объект Pydantic-схемы из `backend/agent/schemas.py`:
`RouteDecision`, `RecommendationDraft`, `ExplanationDraft`. Схема передаётся в
`with_structured_output`, то есть как json_schema через function calling.

Прямого параметра `response_format={"type": "json_object"}` у GigaChat в
`langchain-gigachat` нет, поэтому `llm.call_structured` сначала пробует
structured output, а при ошибке делает обычный вызов с инструкцией «верни только
JSON» и разбирает ответ через `extract_json_object`. Валидация схемы в обоих
случаях одна и та же, и любое расхождение ведёт в детерминированную ветку.

## Action: инструменты и цикл

```python
@tool
def check_operation_id(operation_id: str) -> dict | None:
    """Возвращает ранее выпущенный полис или None."""


@tool
def generate_policy_number() -> str:
    """Резервирует следующий номер полиса."""


@tool
def save_policy(operation_id: str, response_json: str) -> bool:
    """Сохраняет выпущенный полис идемпотентно по operation_id."""
```

`llm.run_tool_loop` привязывает инструменты через `bind_tools`, крутит цикл
«модель → инструменты → модель» и складывает трассу вызовов в `ToolLoopResult`.
Максимум 4 раунда — защита от бесконечного цикла. Решение о порядке вызовов
принимает модель: повторная операция требует `check_operation_id`, новая —
`generate_policy_number` и затем `save_policy`.

Какой бы путь модель ни выбрала, номер полиса и тело ответа собираются из
SQLite-транзакции в `issue_policy`: выдуманные моделью суммы и номера в ответ
клиенту не попадают.

## Memory: два уровня

- Короткая память диалога: `MemorySaver` из `langgraph.checkpoint.memory` и
  `thread_id` (по умолчанию `request_id`), история копится в `state.messages`
  через `add_messages`.
- Долговременная память: `issued_policies` в SQLite. Она же обеспечивает
  идемпотентность выпуска: повторный запрос с тем же `operation_id` возвращает
  сохранённый полис.

`MemorySaver` живёт в процессе и ничем не ограничен по числу потоков: после
рестарта история диалога теряется, а полисы остаются в SQLite. Для нескольких
реплик или долгих сессий достаточно заменить checkpointer на Redis/SQLite-вариант
из LangGraph с TTL — сигнатура `build_agent_graph(checkpointer=...)` это уже
поддерживает.

## Reflection: самопроверка

`reflection` смотрит на последний ответ узла `explain_coverage`:

1. Проверяет, что все `clause_id` есть в правилах запроса
   (`_validate_citations`). Выдуманная ссылка — это галлюцинация.
2. Проверяет формат: не больше 6 пунктов, непустой список.

При ошибке узел возвращает `retry_count + 1` и текст ошибки в
`reflection_error`. Условное ребро ведёт обратно в `explain_coverage`, где
подсказка добавляется в промпт: модель видит, какие `clause_id` невалидны.
Всего не больше двух попыток LLM (`MAX_LLM_ATTEMPTS = 2`). Если и вторая
неудачна, включается детерминированный ответ — контракт не нарушается.

## Domain knowledge: поиск по правилам

`retrieve_rules(query, rules, limit=8)` считает пересечение токенов запроса с
текстом правил, поднимает редкие слова и отдаёт топ-N `clause_id`. Найденные
правила идут в промпт как единственный источник условий: `SYSTEM_PROMPT`
запрещает ссылаться на что-либо ещё. Ранжирование устойчиво к порядку входа,
а при отсутствии совпадений возвращаются первые N правил — модель всё равно
ограничена переданным набором.

ChromaDB не подключена намеренно: 14 правил ищутся по ключевым словам быстрее,
чем строится индекс, а интерфейс `retrieve_rules` позволяет заменить реализацию
без изменения узлов.

## Что модель не делает никогда

- Не считает деньги: премия, франшиза и выплата считаются в
  `backend/insurance_core`, ответ LLM проходит валидацию схемой.
- Не придумывает условия: единственный источник — правила из `coverage_rules`.
- Не выпускает полис без `save_policy`: номер и запись в базе создаёт
  инструмент, а не текст модели.

## Тесты

```bash
python -m pytest -o addopts="" -q tests/unit/test_agent_llm.py
```

`tests/unit/test_agent_llm.py` подменяет GigaChat скриптовым фейком и проверяет
18 сценариев: роль в каждом вызове, отключение LLM, маршрутизацию моделью,
приоритет известного endpoint, фолбэк при ошибке модели, подбор продукта,
объяснение с цитатами, retry после галлюцинации, детерминированный фолбэк после
двух неудач, идемпотентный выпуск через инструменты, валидацию `save_policy`,
лимит пунктов, ранжирование правил, память между вызовами и состав реестра
инструментов. Сеть и ключи не нужны.
