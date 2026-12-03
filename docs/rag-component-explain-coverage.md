# RAG-компонент для операции `explain-coverage`

**Роль:** AI-инженер (ядро продукта) · **Статус:** реализовано
**Модуль:** `backend/agent/nodes/handlers.py`
**Контракт:** `docs/agent-contract.md` (Agent API v1, Операция 2)

## 1. Назначение

Компонент превращает формальные правила страхования (`coverage_rules`), переданные бэкендом, в понятное для пользователя объяснение. Он **не является классическим RAG** с векторной базой, так как контекст (правила) уже передан в запросе. Вместо этого реализован **структурированный RAG-подход**: правила группируются по типам, и на их основе генерируется краткая выжимка.

Ключевые задачи:
- Сформировать `summary` (не более 6 пунктов), сгруппировав правила по типам: `coverage`, `exclusion`, `limit`.
- Вернуть `clause_ids` — **все** переданные идентификаторы правил (для валидации на бэкенде).
- Обеспечить строгую валидацию цитат: ни один `clause_id` не может быть выдуман.

## 2. Архитектура и место в графе

Компонент реализован как узел `explain_coverage` в LangGraph. Он вызывается только для операции `explain-coverage` (определяется роутером `route_intent`).

START → route_intent → explain_coverage → END

Внутри узла выполняется следующая логика:
1. Извлечение `coverage_rules` из `state["validated"]`.
2. Генерация `summary` и списка `clause_ids` с помощью `_generate_explanation_summary`.
3. Валидация цитат с помощью `_validate_citations`.
4. Формирование ответа по контракту (или ошибки `INVALID_RESPONSE_SCHEMA`).

## 3. Ключевые функции

### 3.1. `_validate_citations(clause_ids: List[str], coverage_rules: List[Dict]) -> bool`

Проверяет, что все возвращённые `clause_id` существуют в переданных правилах.

```python
def _validate_citations(clause_ids: List[str], coverage_rules: List[Dict]) -> bool:
    available_clause_ids = {rule['clause_id'] for rule in coverage_rules}
    return set(clause_ids).issubset(available_clause_ids)
```

Контрактное требование: если возвращён хотя бы один clause_id, которого нет в coverage_rules, весь ответ отклоняется с ошибкой INVALID_RESPONSE_SCHEMA.

### 3.2. _generate_explanation_summary(coverage_rules: List[Dict], max_items: int = 6) -> Tuple[List[str], List[str]]
Генерирует summary и список clause_ids на основе переданных правил.

**Алгоритм:**
1. Группирует правила по type (coverage, exclusion, limit).
2. Для каждого типа формирует один пункт summary:

- Покрытие: <текст правил через запятую>

- Не покрывается: <текст правил через запятую>

- Ограничения: <текст правил через запятую>

3. Ограничивает количество пунктов summary значением max_items (по умолчанию 6).

4. Собирает все clause_id из переданных правил (не только те, что попали в summary).

Возвращает: кортеж (summary_parts, clause_ids).

### 3.3. explain_coverage(state: AgentState) -> dict
Основная функция-обработчик узла. Выполняет:
- Извлечение request_id и coverage_rules из состояния.
- Вызов _generate_explanation_summary.
- Вызов _validate_citations.
- Возврат структурированного ответа по контракту (или ошибки).

## 4. Соответствие контракту agent-contract.md
|Требование контракта|Реализация|
|---|---|
|summary — список строк|Формируется из сгруппированных правил (до 6 пунктов)|
|summary не превышает лимит|max_items=6|
|Все clause_ids существуют в переданных правилах|	Проверка _validate_citations|
|clause_ids — строгое подмножество переданных|Все clause_id берутся из coverage_rules|
|Ответ содержит request_id|Берётся из state|
Ошибка при невалидных цитатах|INVALID_RESPONSE_SCHEMA|

## 5. Пример работы
Входные данные (из запроса):

```json
{
  "request_id": "req-002",
  "coverage_rules": [
    {"clause_id": "COVERAGE-1", "type": "coverage", "text": "П. 2.1: Повреждение устройства в результате падения с высоты"},
    {"clause_id": "COVERAGE-2", "type": "coverage", "text": "П. 2.2: Повреждение в результате попадания жидкости"},
    {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается"},
    {"clause_id": "LIMIT-1", "type": "limit", "text": "Сумма выплаты не превышает страховую сумму"}
  ]
}
```
Выходные данные (ответ):

```json
{
  "request_id": "req-002",
  "explanation": {
    "summary": [
      "Покрытие: П. 2.1: Повреждение устройства в результате падения с высоты, П. 2.2: Повреждение в результате попадания жидкости",
      "Не покрывается: П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается",
      "Ограничения: Сумма выплаты не превышает страховую сумму"
    ],
    "clause_ids": ["COVERAGE-1", "COVERAGE-2", "EXCLUSION-7", "LIMIT-1"]
  }
}
```

## 6. Тестирование
Тесты находятся в tests/unit/test_explain_coverage_rag.py и проверяют:

- Корректность группировки правил по типам.

- Ограничение количества пунктов summary.

- Валидацию цитат (все clause_id существуют).

- Обработку ошибки INVALID_RESPONSE_SCHEMA при выдуманных цитатах.

- Соответствие структуры ответа контракту.

Запуск:

```bash
pytest tests/unit/test_explain_coverage_rag.py -v
```