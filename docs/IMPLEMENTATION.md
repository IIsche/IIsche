# Реализация RAG-компонента для explain_coverage

## Обзор реализации

В рамках задачи реализован RAG-компонент для узла `explain_coverage`, который обеспечивает:
1. Извлечение и обработку правил покрытия из переданных `coverage_rules`
2. Генерацию понятного объяснения покрытия
3. Строгую валидацию цитат по контракту
4. Соответствие формату ответа по контракту Agent API v1

## Архитектурные особенности

### Структура файлов

- `backend/agent/nodes/handlers.py` - Основная реализация узла `explain_coverage`
- `tests/unit/test_explain_coverage_rag.py` - Тесты для нового функционала
- `docs/rag-component-explain-coverage.md` - Документация по компоненту

### Функции компонента

1. `_validate_citations(clause_ids: List[str], coverage_rules: List[Dict]) -> bool` 
   - Валидация цитат: проверяет, что все `clause_id` существуют в переданных правилах
   - Возвращает `True` если все clause_id корректны, `False` в противном случае

2. `_generate_explanation_summary(coverage_rules: List[Dict], max_items: int = 6) -> Tuple[List[str], List[str]]`
   - Генерирует краткое объяснение покрытия на основе правил
   - Группирует правила по типу (coverage, exclusion, limit)
   - Формирует структурированные текстовые объяснения для разных типов правил
   - Ограничивает количество пунктов в summary до max_items (по умолчанию 6)
   - Возвращает кортеж из (список текстовых объяснений, список clause_ids)

3. `explain_coverage(state: AgentState) -> dict`
   - Основная функция обработки запроса к узлу `explain_coverage`
   - Извлекает данные из состояния агента
   - Генерирует объяснение и валидирует цитаты
   - Возвращает структурированный ответ по контракту Agent API v1
   - Обрабатывает ошибки валидации с возвратом `INVALID_RESPONSE_SCHEMA`

## Реализация ключевых компонентов

### Валидация цитат

```python
def _validate_citations(clause_ids: List[str], coverage_rules: List[Dict]) -> bool:
    """Валидация цитат: проверяет, что все clause_id существуют в переданных правилах."""
    available_clause_ids = {rule['clause_id'] for rule in coverage_rules}
    return set(clause_ids).issubset(available_clause_ids)
```

### Генерация объяснения

```python
def _generate_explanation_summary(coverage_rules: List[Dict], max_items: int = 6) -> tuple[List[str], List[str]]:
    """Генерирует краткое объяснение и список clause_id."""
    # Группировка правил по типу
    coverage_by_type = {}
    clause_ids = []
    
    for rule in coverage_rules:
        rule_type = rule['type']
        if rule_type not in coverage_by_type:
            coverage_by_type[rule_type] = []
        coverage_by_type[rule_type].append(rule)
        clause_ids.append(rule['clause_id'])
    
    summary_parts = []
    
    # Обработка покрытия (coverage)
    if 'coverage' in coverage_by_type:
        coverage_items = [f"{rule['text']}" for rule in coverage_by_type['coverage']]
        if coverage_items:
            summary_parts.append(f"Покрытие: {', '.join(coverage_items[:max_items])}")
    
    # Обработка исключений (exclusion)
    if 'exclusion' in coverage_by_type:
        exclusion_items = [f"{rule['text']}" for rule in coverage_by_type['exclusion']]
        if exclusion_items:
            summary_parts.append(f"Не покрывается: {', '.join(exclusion_items[:max_items])}")
    
    # Обработка ограничений (limit)
    if 'limit' in coverage_by_type:
        limit_items = [f"{rule['text']}" for rule in coverage_by_type['limit']]
        if limit_items:
            summary_parts.append(f"Ограничения: {', '.join(limit_items[:max_items])}")
    
    # Ограничиваем количество пунктов
    if len(summary_parts) > max_items:
        summary_parts = summary_parts[:max_items]
    
    return summary_parts, clause_ids
```

## Соответствие контракту

Компонент полностью соответствует требованиям из `docs/agent-contract.md`:

1. **Валидация clause_ids**: Все `clause_ids` в ответе должны существовать в переданных правилах
2. **Ограничение количества пунктов**: `summary` не превышает 6 пунктов
3. **Структура ответа**: Соответствует формату `Explanation` из контракта
4. **Обработка ошибок**: При некорректных `clause_ids` возвращается ошибка `INVALID_RESPONSE_SCHEMA`

## Пример использования

При вызове `explain_coverage()` с корректным запросом:
```python
request_data = {
    "request_id": "req-002",
    "product": {...},
    "insurance_product": {...},
    "coverage_rules": [
        {"clause_id": "COVERAGE-1", "type": "coverage", "text": "..."},
        {"clause_id": "EXCLUSION-7", "type": "exclusion", "text": "..."}
    ]
}

# Результат:
{
    "request_id": "req-002",
    "explanation": {
        "summary": [
            "Покрытие: Повреждение устройства в результате падения с высоты",
            "Не покрывается: Кража вне места хранения (улица, транспорт)"
        ],
        "clause_ids": ["COVERAGE-1", "EXCLUSION-7"]
    }
}
```

## Требования к запуску

Для работы компонента необходимы:
- Python 3.8+
- Установленные зависимости из `requirements.txt`
- Запущенный сервис FastAPI с поддержкой агентов
