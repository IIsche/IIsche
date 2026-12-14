# Метрики агентности агента

Документ обосновывает **каждый** балл по рубрике агентности (Issue #19, ревью B2-03):
где критерий реализован и почему выставлен именно такой балл. Рубрика — 7 критериев,
каждый оценивается по внутренней шкале; сводная оценка приведена в конце.

Итоговый результат после доработок: **Reasoning 2.5** и **Domain 2.5** (см. пояснение
в конце документа).

| Критерий | Балл | Где реализовано | Почему именно столько |
| --- | --- | --- | --- |
| Role | 2 | `handlers.SYSTEM_PROMPT`, `llm.call_structured` | Роль эксперта по микрострахованию передаётся `SystemMessage` в каждый вызов LLM |
| Reasoning | 2.5 | `nodes/planner.planner`, `router.classify_intent_llm` | Выбор узла (planner: да/нет) и намерения — условная маршрутизация, без многошагового планирования |
| Reflection | 2 | `handlers.reflection`, `handlers._validate_citations` | Самопроверка цитат и формата с повтором генерации (до 2 попыток) |
| Memory | 2 | `graph.build_agent_graph`, `handlers._db` | Короткая память потока (`MemorySaver`) + долговременная SQLite по `operation_id` |
| Domain | 2.5 | `retrieval.build_index`, `nodes/retrieval.retrieval_node` | Отдельный узел RAG с индексом при старте, но поиск keyword-based (без векторов) |
| Autonomy | 3 | `handlers.TOOLS`, `llm.run_tool_loop` | LLM сама выбирает инструменты и их порядок (tool calling) |
| Action | 3 | `handlers.issue_policy` + tools | Структурированные вызовы инструментов, факт в SQLite, ответ из БД |

## Role — 2

Роль задаётся один раз и подаётся первым сообщением в каждый вызов модели.

```text
# backend/agent/nodes/handlers.py
SYSTEM_PROMPT = "Ты — экспертный ИИ-ассистент по микрострахованию. ..."
# backend/agent/llm.py: call_structured(model, schema, messages)
```

Пример: `POST /v1/explain-coverage` с телом `tests/fixtures/explain-coverage.json`
инициирует вызов модели со `SystemMessage(content=SYSTEM_PROMPT)`; без него модель не
знала бы свою роль и запреты (не выдумывать условия, не считать деньги).

Балл 2 (не 3): роль статична и не адаптируется под операцию — это заготовка, а не
динамическая персона.

## Reasoning — 2.5

Агент **сам принимает решение о последовательности узлов** на основе анализа запроса.
Решение принимает узел `planner` (`backend/agent/nodes/planner.py`); условное ребро
`router.route_after_planner` направляет в `retrieval` или сразу в `explain_coverage`.
При достаточном числе переданных правил (`>= 10`) планировщик пропускает retrieval по
эвристике, иначе спрашивает LLM, достаточно ли правил.

### Пример 1. LLM решила, что правил достаточно → retrieval пропускается

Запрос содержит полный набор правил для товара:

```json
{ "request_id": "req-002", "product": {"id": "prod-001", "name": "Смартфон"},
  "insurance_product": {"id": "device-protection", "name": "Защита техники"},
  "coverage_rules": [
    {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"},
    {"clause_id": "COVERAGE-2", "type": "coverage", "text": "Жидкость"},
    {"clause_id": "COVERAGE-4", "type": "coverage", "text": "Кража"}
  ] }
```

LLM-планировщик анализирует запрос и возвращает:

```json
{ "plan_use_retrieval": false, "plan_reasoning": "переданных правил достаточно для полного объяснения" }
```

Узел `retrieval` пропускается — данные уже есть, поиск по базе знаний избыточен.

### Пример 2. LLM решила, что правил мало → retrieval выполняется

Запрос содержит только одно правило, хотя у товара несколько рисков:

```json
{ "request_id": "req-003", "product": {"id": "prod-001", "name": "Смартфон"},
  "insurance_product": {"id": "device-protection", "name": "Защита техники"},
  "coverage_rules": [
    {"clause_id": "COVERAGE-1", "type": "coverage", "text": "Падение"}
  ] }
```

LLM-планировщик видит, что 1 правило не покрывает все риски, и возвращает:

```json
{ "plan_use_retrieval": true, "plan_reasoning": "правил мало, нужно подтянуть из базы" }
```

Узел `retrieval` подтягивает дополнительные правила из индекса, и `explain_coverage`
работает уже с расширенным набором: `["COVERAGE-1", "COVERAGE-2", "COVERAGE-4"]`.

Тот же `explain_coverage` обслуживает оба сценария, но путь разный. Именно это —
недетерминированное планирование цепочки, а не жёсткая маршрутизация.

Балл 2.5 (не 3): есть ветвление по решению (эвристика/LLM), но это условная
маршрутизация «да/нет», а не многошаговое планирование с декомпозицией задачи.

## Reflection — 2

Узел `handlers.reflection` проверяет ответ `explain_coverage`: все ли `clause_id`
существуют в переданных правилах (`_validate_citations`) и не превышен ли лимит пунктов.
При ошибке ответ отбрасывается, `retry_count` растёт, и граф возвращается к генерации
(не больше `MAX_LLM_ATTEMPTS = 2`). Текст замечания попадает в следующий промпт.

Наличие цикла самопроверки (не просто одной валидации) — это 2; балл не выше, так
как проверка формальная (цитаты/длина), без семантической оценки качества.

## Memory — 2

Два уровня памяти:

- короткая — `MemorySaver` в `graph.build_agent_graph` + `thread_id`; история копится в
  `state.messages` через `add_messages`;
- долговременная — таблица `issued_policies` в SQLite (`handlers._db`): повторный
  `issue_policy` с тем же `operation_id` возвращает сохранённый полис.

Межсессионная семантическая память отсутствует — поэтому 2, а не больше.

## Domain — 2.5

Поиск по базе знаний вынесен в **отдельный узел** `retrieval` и отдельный модуль, а
индекс правил строится один раз при старте сервиса.

### Индексация при старте

`backend/agent/service.py` (lifespan) строит обратный индекс `token -> {clause_id}`:

```text
INFO backend.agent.service: retrieval index built with 14 rules
```

Источник правил — seed магазина (`backend.shop.seed.COVERAGE_RULES_SEED`, только чтение),
резерв — `data/coverage_rules.json`.

### Применение в конвейере

`retrieval_node` (`backend/agent/nodes/retrieval.py`) формирует запрос из товара/продукта
и кладёт результат в состояние:

```json
{ "retrieved_clause_ids": ["COVERAGE-1", "EXCLUSION-7"],
  "retrieved_rules": [{"clause_id": "COVERAGE-1", "type": "coverage"}] }
```

`explain_coverage` использует уже отобранный набор (`handlers._resolve_retrieved`), а не
ищет правила сам. Проверить индекс можно напрямую:

```python
from backend.agent import retrieval
retrieval.build_index(retrieval.load_default_rules())
retrieval.get_index()["кража"]   # {'EXCLUSION-7'}
```

Балл 2.5 (не 3): есть отдельный retrieval-шаг и индекс, но поиск — keyword-based
(пересечение токенов), без эмбеддингов/векторного хранилища.

## Autonomy — 3

На операции `issue_policy` модель сама решает, какие инструменты вызвать и в каком
порядке (`check_operation_id`, `generate_policy_number`, `save_policy`), без подсказок
и подтверждений. Агент не задаёт уточняющих вопросов и сам завершает цепочку.

## Action — 3

Инструменты описаны в `handlers.TOOLS`, цикл «модель → инструменты → модель» — в
`llm.run_tool_loop`. Действие агента — реальные вызовы с побочным эффектом, но факт
владения полисом фиксируется в SQLite, а не в тексте модели:

```json
{ "request_id": "req-003", "operation_id": "issue-order-001-policy-001",
  "result": { "status": "issued", "policy_number": "POL-2026-000001" } }
```

## Итого: 16.5/21

Сумма баллов: **16.5/21**. Планирование реализовано как условная маршрутизация,
а RAG использует keyword-поиск. Полноценное многошаговое планирование и векторный
RAG — следующие шаги.