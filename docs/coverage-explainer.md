# Template-based explainer для операции `explain-coverage`

**Роль:** AI-инженер (ядро продукта) · **Статус:** реализовано
**Модуль:** `backend/agent/nodes/handlers.py`
**Контракт:** `docs/agent-contract.md` (Agent API v1, Операция 2)

## 1. Назначение

Компонент превращает формальные правила страхования (`coverage_rules`), переданные бэкендом, в понятное для пользователя объяснение.

Это **детерминированный шаблонный генератор (template-based explainer)**, а не RAG:
- контекст (правила) уже передан в запросе — retrieval не нужен;
- векторные базы и эмбеддинги не используются;
- вывод детерминирован: на одинаковый вход — одинаковый `summary`.

Когда в узел будет подключён LLM-генератор (следующий этап), валидация цитат останется той же и станет реальной защитой от галлюцинаций. Интеграционный тест на эту защиту уже написан (`test_explain_coverage_catches_hallucinated_citation`).

## 2. Место в графе

Узел `explain_coverage` в LangGraph. Вызывается только для операции `explain-coverage` (определяется роутером `route_intent`).

```text
START → route_intent → explain_coverage → END
```

Логика узла:
1. Нормализация `coverage_rules` из Pydantic-моделей в `dict` (один раз).
2. Генерация `summary` и списка `clause_ids` через `_generate_explanation_summary`.
3. Валидация цитат через `_validate_citations`.
4. Формирование ответа по контракту либо ошибки `INVALID_RESPONSE_SCHEMA`.

## 3. Ключевые функции

### 3.1. `_generate_explanation_summary(coverage_rules, max_items=6) -> (summary, clause_ids)`

Генерирует `summary` с бюджетированием и приоритизацией.

**Приоритет категорий:**
1. `exclusion` — **всегда полностью**, вне бюджета `max_items`. Пропуск исключения = клиент не узнает, что не покрывается. Критично для страхования.
2. `limit` — из бюджета (первыми).
3. `coverage` — из оставшегося бюджета.

**Формат `summary`:** список строк, каждая — одно правило с префиксом (`Не покрывается:`, `Ограничение:`, `Покрытие:`). Без склейки через запятую.

**Возвращает:** `(summary_parts, clause_ids)`, где `clause_ids` — **все** переданные идентификаторы (для валидации на backend).

### 3.2. `_validate_citations(clause_ids, coverage_rules) -> list[str]`

Проверяет цитаты по контракту. Возвращает **список проблем** (пустой = валидация пройдена):

| Код проблемы | Что значит |
|---|---|
| `unknown:<id>` | `clause_id` выдуман (нет в `coverage_rules`) |
| `duplicate:<id>` | `clause_id` повторяется (по контракту — множество) |
| `empty` | `clause_ids` пуст при непустых `coverage_rules` |
| `malformed_rule` | в `coverage_rules` есть правило без `clause_id` |

Возврат `list[str]` вместо `bool` даёт диагностичное сообщение в ответе (`unknown:EXCLUSION-99; duplicate:COVERAGE-1`) вместо бесполезного «Некорректные clause_id».

### 3.3. `explain_coverage(state) -> dict`

Обработчик узла. Если `_validate_citations` вернул непустой список проблем — возвращает `INVALID_RESPONSE_SCHEMA` с перечислением проблем. Иначе — контрактный ответ с `summary` и `clause_ids`.

## 4. Соответствие контракту `agent-contract.md`

| Требование контракта | Реализация |
|---|---|
| `summary` — список строк | Каждая строка — одно правило |
| `exclusion` не теряются | Вне бюджета `max_items` |
| `limit` + `coverage` ≤ `max_items` | Бюджет расходуется в этом порядке |
| Все `clause_ids` существуют в переданных правилах | `_validate_citations` |
| Ошибка при выдуманном `clause_id` | `INVALID_RESPONSE_SCHEMA` + диагностика |
| `request_id` в ответе | Из `state["validated"]` |
| Пустой `clause_ids` недопустим при непустых правилах | Проблема `empty` |

## 5. Пример

**Вход:**

```json
{
  "request_id": "req-002",
  "coverage_rules": [
    { "clause_id": "COVERAGE-1", "type": "coverage", "text": "П. 2.1: Повреждение устройства в результате падения с высоты" },
    { "clause_id": "COVERAGE-2", "type": "coverage", "text": "П. 2.2: Повреждение в результате попадания жидкости" },
    { "clause_id": "EXCLUSION-7", "type": "exclusion", "text": "П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается" },
    { "clause_id": "LIMIT-1", "type": "limit", "text": "Сумма выплаты не превышает страховую сумму" }
  ]
}
```

**Выход:**

```json
{
  "request_id": "req-002",
  "explanation": {
    "summary": [
      "Не покрывается: П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается",
      "Ограничение: Сумма выплаты не превышает страховую сумму",
      "Покрытие: П. 2.1: Повреждение устройства в результате падения с высоты",
      "Покрытие: П. 2.2: Повреждение в результате попадания жидкости"
    ],
    "clause_ids": ["COVERAGE-1", "COVERAGE-2", "EXCLUSION-7", "LIMIT-1"]
  }
}
```

## 6. Тестирование

`tests/unit/test_explain_coverage_rag.py` покрывает:

**Интеграционные (через `explain_coverage`):**
- `test_explain_coverage_accepts_pydantic_models` — фикс `TypeError` на Pydantic-моделях.
- `test_explain_coverage_catches_hallucinated_citation` — **ключевой тест**: подменяет генератор через `monkeypatch`, имитируя LLM-галлюцинацию. Проверяет, что ветка `INVALID_RESPONSE_SCHEMA` достижима и покрыта. Без него валидация была бы декорацией (замечание ревью).
- `test_explain_coverage_catches_duplicate_citation` — дубликаты тоже ловятся через узел.
- `test_explain_coverage_has_no_recommendation_field` — в ответе нет лишнего поля.

**Генератор `summary`:**
- `test_summary_is_readable_and_keeps_all_exclusions` — все исключения на месте, строки — отдельные предложения.
- `test_coverage_budget_respected` — `limit` + `coverage` укладываются в бюджет.
- `test_zero_budget_still_shows_exclusions` — при `max_items=0` исключения всё равно показываются.
- `test_generate_explanation_summary_empty` — пустой вход → пустой выход.

**Unit-тесты `_validate_citations`:**
- ok / unknown / duplicate / empty / malformed_rule.

**Запуск:**

```bash
pytest tests/unit/test_explain_coverage_rag.py -v
```

## 7. Требования к запуску

- Python 3.10+
- Зависимости из `requirements.txt`
- Pydantic-схемы `ExplainCoverageRequest` в `backend/agent/schemas.py`

## 8. Вне MVP

- Замена шаблонной генерации на LLM с промптом, учитывающим переданные правила.
- Сортировка `coverage` по релевантности к `risk_factors` товара — чтобы при обрезке бюджета «пропадали» менее значимые покрытия.
- Мультиязычность.
