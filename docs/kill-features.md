# Документация для UI-инженера и фронтендера: три новые фичи

## 1. Архитектура и правила для фронта

### Схема

```
Frontend ──► Shop API (порт 8000) ──► Agent API (порт 8001)
              │                          │
              │                          ├── LLM (GigaChat)
              │                          └── insurance_core (calculate_payout)
              │
              └──► shop.db (SQLite)
                   claims.sqlite3 (PolicyRegistry)
```

**Правила:**
1. **Frontend общается ТОЛЬКО с Shop API** (`/api/v1/*`). К Agent API напрямую не ходит (ADR-2). Shop проксирует.
2. **Все суммы** — целые числа в рублях (`int`), не строки, не float. В JSON — `"premium_rub": 2700`.
3. **Даты** — строки ISO 8601 (`"2026-01-01T00:00:00+05:00"`). Часовой пояс — Екатеринбург (UTC+5).
4. **`damage_amount`** — приходит как строка (`"10000"`, `"10000.50"`), не число.
5. **Деньги форматировать на фронте**: `39500` → `39 500 ₽`.
6. **Служебные поля** (`source`, `fallback`, `clause_ids` массивы) — не показывать пользователю. `source`/`fallback` — только для дебага.

### Общий формат ошибок

Все ошибки Shop API — единый объект:

```json
{
  "code": "CART_NOT_FOUND",
  "message": "Корзина не найдена",
  "details": {}
}
```

HTTP-статусы, которые фронт должен обрабатывать: `404`, `422`, `502`, `409`. Единый экран «что-то пошло не так» + тост — достаточно.

---

## 2. Фича 1: Value Narrative

### Назначение

До покупки показать пользователю **что он получит за деньги** — сценарии в рублях и честные исключения. Снимает главную боль: «непонятно, за что плачу» (60% не читают условия).

### Endpoint

```
POST /api/v1/carts/{cart_id}/value-narrative
```

**Request body:** нет (всё по `cart_id`).
**Content-Type:** можно не ставить (body пустое).

### Response (200 OK)

```json
{
  "narrative": {
    "headline": "Смартфон Aurora X5 за 89 990 ₽ под защитой — 2 700 ₽ в год",
    "why_it_matters": [
      {
        "text": "Если уронишь телефон — полис вернёт до 39 500 ₽.",
        "clause_id": "COVERAGE-1"
      },
      {
        "text": "Если зальёшь жидкостью — до 34 500 ₽.",
        "clause_id": "COVERAGE-2"
      }
    ],
    "scenarios": [
      {
        "risk_code": "FALL",
        "title": "Уронил телефон",
        "max_payout_rub": 39500,
        "text": "До 39 500 ₽ (80%).",
        "clause_id": "COVERAGE-1"
      },
      {
        "risk_code": "LIQUID",
        "title": "Залил жидкостью",
        "max_payout_rub": 34500,
        "text": "До 34 500 ₽ (70%).",
        "clause_id": "COVERAGE-2"
      }
    ],
    "honest_exclusions": [
      {
        "text": "Кража вне места хранения (улица, транспорт) не покрывается (П. 3.4).",
        "clause_id": "EXCLUSION-7"
      },
      {
        "text": "Утеря устройства не является страховым случаем (П. 3.5).",
        "clause_id": "EXCLUSION-8"
      }
    ],
    "premium_rub": 2700,
    "coverage_amount_rub": 50000,
    "clause_ids": ["COVERAGE-1", "COVERAGE-2", "EXCLUSION-7", "EXCLUSION-8"]
  },
  "value_facts": {
    "scenarios": [ ... ],
    "exclusions": [ ... ],
    "premium_rub": 2700,
    "coverage_amount_rub": 50000,
    "coverage_period_days": 365
  }
}
```

**Поля `narrative`:**

| Поле | Тип | Что это | UI |
|---|---|---|---|
| `headline` | `str` | Заголовок (1 предложение) | `<h2>` или крупный текст |
| `why_it_matters` | `[{text, clause_id}]` | 2–4 пункта «зачем» | Список с иконками-чекмарками |
| `scenarios` | `[{risk_code, title, max_payout_rub, text, clause_id}]` | Карточки сценариев | Сетка карточек: иконка + `title` + `max_payout_rub` крупно |
| `honest_exclusions` | `[{text, clause_id}]` | Честные исключения (ВСЕ) | Отдельный блок, контрастный цвет |
| `premium_rub` | `int` | Премия | «2 700 ₽ в год» |
| `coverage_amount_rub` | `int` | Страховая сумма | «до 50 000 ₽» |
| `clause_ids` | `[str]` | Все пункты, на которые ссылается | Для рендера бейджей (по желанию) |

**Поля `value_facts`** — сырые данные для дебага. На фронте **можно игнорировать** (использовать `narrative`). Если хочется показать «сколько дней действует» — `value_facts.coverage_period_days` (`365`).

### Состояния

| Ситуация | HTTP | Что показывать |
|---|---|---|
| Успех | 200 | Карточка `narrative` |
| Корзина не найдена | 404 `CART_NOT_FOUND` | «Корзина не найдена» + редирект на каталог |
| Корзина пуста | 422 `CART_IS_EMPTY` | Скрыть блок, показать «Добавьте товар» |
| Агент недоступен | 502 `AGENT_UNAVAILABLE` | **Скрыть блок** или показать упрощённое «Страховка защищает от падения, жидкости и кражи» (generic) |
| Другая ошибка | 4xx/5xx | Generic error toast |

**Fallback на стороне агента:** если LLM недоступна **внутри** агента, агент всё равно вернёт 200 с шаблонным `narrative`. Frontend **не должен** знать разницу — визуально это валидный ответ.

**Fallback на стороне shop:** для Value Narrative **нет** локального фолбэка. Если агент вернул `AGENT_UNAVAILABLE`, shop возвращает 502. Frontend должен уметь это обработать (скрыть блок / показать generic).

### Когда вызывать

- При открытии корзины (если есть хотя бы один товар).
- **После** запроса страхового оффера (`POST /api/v1/carts/{id}/insurance-offer`) — чтобы `headline` показывал актуальную премию.
- Можно кэшировать по `cart_id` до изменения состава корзины.

### Пример UI-потока

```
Корзина:
  [Товар: Смартфон Aurora X5]
  [Оффер: премия 2 700 ₽, страховая сумма 50 000 ₽]
  
  ┌── «Что вы получаете» ───────────────────────────┐
  │ Смартфон Aurora X5 за 89 990 ₽ под защитой —    │
  │ 2 700 ₽ в год                                   │
  │                                                 │
  │ ✓ Если уронишь телефон — вернём до 39 500 ₽.   │
  │ ✓ Если зальёшь — до 34 500 ₽.                  │
  │                                                 │
  │ ┌────────┐ ┌────────┐ ┌────────┐               │
  │ │ 📱 Падение│ │💧Жидкость│ │🔓 Кража│              │
  │ │ 39 500 ₽│ │ 34 500 ₽│ │ 50 000 ₽│              │
  │ └────────┘ └────────┘ └────────┘               │
  │                                                 │
  │ ⚠ Не покрывается:                              │
  │ • Кража на улице (П. 3.4)                      │
  │ • Утеря устройства (П. 3.5)                    │
  │                                                 │
  │ [ Оформить полис ]                             │
  └─────────────────────────────────────────────────┘
```

**Дизайнерские заметки:**
- Блок `honest_exclusions` — **отдельный**, не сливать с `scenarios`. Визуально контрастный (оранжевый/жёлтый фон, иконка ⚠).
- `scenarios` — карточки, `title` и `max_payout_rub` — главные. `text` — опционально мелким шрифтом.
- `clause_id` (типа `COVERAGE-1`) — показывать не надо, если только не рисуем бейджи «П. 2.1».

### Пример cURL для тестирования

```bash
# 1. Создать корзину
curl -X POST http://localhost:8000/api/v1/carts
# → {"cart": {"id": "cart-abc123", ...}}

# 2. Добавить товар
curl -X POST http://localhost:8000/api/v1/carts/cart-abc123/items \
  -H "Content-Type: application/json" \
  -d '{"product_id": "prod-001", "quantity": 1}'

# 3. Запросить Value Narrative
curl -X POST http://localhost:8000/api/v1/carts/cart-abc123/value-narrative
```

---

## 3. Фича 2: Policy Receipt

### Назначение

После покупки показать «квитанцию ценности» — что защищено, как подать заявление, до какого срока. Снижает buyer's remorse и возвраты.

### Endpoint

```
GET /api/v1/policies/{policy_id}/receipt
```

**Request body:** нет. Всё по `policy_id` (обычно из ответа checkout).

### Response (200 OK)

```json
{
  "receipt": {
    "headline": "Полис POL-2026-000001 активен до 2027-01-01",
    "thanks_line": "Вы защитили Смартфон Aurora X5 от 6 рисков.",
    "covered_now": [
      {
        "text": "Если уронил телефон — до 39 500 ₽.",
        "clause_id": "COVERAGE-1"
      },
      {
        "text": "Если залил жидкостью — до 34 500 ₽.",
        "clause_id": "COVERAGE-2"
      }
    ],
    "how_to_claim": [
      "Опишите ситуацию в разделе «Подать заявление» — мы поможем выбрать случай.",
      "Приложите описание и дату. Решение приходит за пару минут."
    ],
    "important_deadline": "Полис действует до 2027-01-01",
    "clause_ids": ["COVERAGE-1", "COVERAGE-2"]
  },
  "source": "agent",
  "fallback": false
}
```

**Поля `receipt`:**

| Поле | Тип | UI |
|---|---|---|
| `headline` | `str` | Крупный заголовок «Полис... активен» |
| `thanks_line` | `str` | Мелкая строка под заголовком |
| `covered_now` | `[{text, clause_id}]` | Список «что защищено» (компактнее, чем в VN) |
| `how_to_claim` | `[str]` | Numbered list (2 шага) |
| `important_deadline` | `str` | Акцентный блок/бейдж «до 2027-01-01» |
| `clause_ids` | `[str]` | Техническое, игнорировать |

**Поля `source` / `fallback`:**
- `source: "agent"` + `fallback: false` — ответил LLM (обычно)
- `source: "fallback"` + `fallback: true` — LLM недоступна, shop собрал шаблон локально

**Frontend НЕ должен различать эти два случая** для UI. Оба — валидный receipt. `source` — только для дебага/логов.

### Состояния

| Ситуация | HTTP | UI |
|---|---|---|
| Успех (агент ответил) | 200, `source: "agent"` | Карточка receipt |
| Успех (агент недоступен, локальный шаблон) | 200, `source: "fallback"` | **Та же карточка** — не показывать разницу |
| Полис не найден | 404 `POLICY_NOT_FOUND` | «Полис не найден» |
| Полис не в статусе `issued` | 422 `VALIDATION_ERROR` | Скрыть блок (обычно `issuing` → показать «Полис оформляется...» через 2–3 сек) |
| В заказе нет позиций | 422 `VALIDATION_ERROR` | Техническая ошибка (не должно случаться) |

**Важно:** Policy Receipt **никогда не возвращает 502**. Если агент упал — shop делает локальный fallback, возвращает 200. Frontend может спокойно рендерить.

### Когда вызывать

- Сразу после успешного `POST /api/v1/checkout` (когда есть `policy_id`).
- При открытии страницы полиса (`GET /api/v1/policies/{id}`) — как дополнение.
- На экране «Спасибо за покупку» — как «что дальше».

### Опрос статуса полиса

Если `policy.status == "issuing"` (в ответе `checkout`) — полис ещё выпускается агентом (задержка 1–2 сек). Frontend:
1. Показывает «Полис оформляется...».
2. Поллит `GET /api/v1/policies/{id}` раз в секунду до `status: "issued"` (обычно ≤ 2 сек).
3. Когда `issued` — вызывает `GET /api/v1/policies/{id}/receipt`.

**Fallback на 422 при `issuing`:** не показывать ошибку, продолжить поллинг.

### Пример UI

```
Экран «Спасибо за покупку»:

  ✓ Заказ оформлен
  
  ┌── Ваш полис ─────────────────────────────────┐
  │ Полис POL-2026-000001 активен до 2027-01-01  │
  │ Вы защитили Смартфон Aurora X5 от 6 рисков  │
  │                                              │
  │ Что защищено:                                │
  │ • Если уронил телефон — до 39 500 ₽          │
  │ • Если залил — до 34 500 ₽                   │
  │ • Кража из дома — до 50 000 ₽                │
  │                                              │
  │ Как подать заявление:                        │
  │ 1. Опишите ситуацию в разделе «Подать        │
  │    заявление» — мы поможем выбрать случай.   │
  │ 2. Приложите описание и дату. Решение        │
  │    приходит за пару минут.                   │
  │                                              │
  │ 📅 Действует до 2027-01-01                   │
  │ [ Подать заявление ]                         │
  └──────────────────────────────────────────────┘
```

---

## 4. Фича 3: Claim Coaching (три endpoint'а)

### 4.1 Claim Assist — «Опишите, что случилось»

#### Endpoint

```
POST /api/v1/claim-assist
Content-Type: application/json
```

**Request:**
```json
{
  "policy_id": "policy-001",
  "user_description": "уронил телефон на плитку",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "damage_amount": "10000",
  "risk_code_hint": null
}
```

| Поле | Обязательное | Тип | Что |
|---|---|---|---|
| `policy_id` | ✅ | `str` | ID действующего полиса (из `GET /api/v1/policies/{id}`) |
| `user_description` | ✅ | `str` | Свободный текст, min 1 символ |
| `occurred_at` | ❌ | `str` | ISO 8601 (с таймзоной или без). Если `null` — берётся текущая дата |
| `damage_amount` | ❌ | `str` (decimal) | Сумма ущерба. Если `null` — берётся цена товара |
| `risk_code_hint` | ❌ | `str` | Явный `risk_code` (при уточнении). Если задан — LLM **не вызывается** |

**Response (200 OK) — успех:**
```json
{
  "assist": {
    "risk_code": "FALL",
    "risk_name": "Падение устройства",
    "verdict": "payout",
    "amount_rub": 7500,
    "clause_id": "COVERAGE-1",
    "citation": "П. 2.1",
    "clause_text": "Повреждение устройства в результате падения с высоты",
    "message": "Случай «Падение устройства»: покрыт. Ожидаемая выплата: 7500 ₽.",
    "breakdown": [
      {"step": "loss_base", "formula": "min(10000.00, 10000.00, 50000.00)", "value": "10000.00"},
      {"step": "proportional", "formula": "10000.00 * 0.8", "value": "8000.00"},
      {"step": "franchise", "formula": "8000.00 - 500.00", "value": "7500.00"},
      {"step": "limit", "formula": "min(7500.00, 50000.00)", "value": "7500.00"}
    ],
    "clarifying_question": null,
    "candidate_risk_codes": []
  }
}
```

**Response (200 OK) — неоднозначно (нужно уточнение):**
```json
{
  "assist": {
    "risk_code": null,
    "risk_name": null,
    "verdict": null,
    "amount_rub": null,
    "clause_id": null,
    "citation": null,
    "clause_text": null,
    "message": "Кража произошла дома/в офисе или на улице?",
    "breakdown": [],
    "clarifying_question": "Кража произошла дома/в офисе или на улице?",
    "candidate_risk_codes": ["THEFT_HOME", "THEFT_STREET"]
  }
}
```

**Response (200 OK) — не удалось определить случай (LLM+keyword не справились):**
```json
{
  "assist": {
    "risk_code": null,
    "verdict": null,
    "amount_rub": null,
    "message": "Не удалось определить случай. Уточните описание.",
    "clarifying_question": "Не удалось определить случай. Уточните описание.",
    "candidate_risk_codes": []
  }
}
```

**Response (200 OK) — случай определён, но не покрывается:**
```json
{
  "assist": {
    "risk_code": "THEFT_STREET",
    "risk_name": "Кража на улице",
    "verdict": "denial",
    "amount_rub": 0,
    "clause_id": "EXCLUSION-7",
    "citation": "П. 3.4",
    "clause_text": "Кража вне места хранения (улица, транспорт) не покрывается",
    "message": "Случай «Кража на улице»: не покрыт. Ожидаемая выплата: 0 ₽.",
    "breakdown": [
      {"step": "coverage", "formula": "not covered", "value": "0.00"}
    ],
    "clarifying_question": null,
    "candidate_risk_codes": []
  }
}
```

#### Поля `assist`

| Поле | Тип | Что значит |
|---|---|---|
| `risk_code` | `str \| null` | Определённый риск. `null` если неоднозначно / не распознано |
| `risk_name` | `str \| null` | Человекочитаемое название риска |
| `verdict` | `"payout" \| "denial" \| null` | Только если `risk_code` определён. `null` при уточнении |
| `amount_rub` | `int \| null` | Сумма выплаты. `0` при `denial`, `null` при уточнении |
| `clause_id` | `str \| null` | Пункт правил |
| `citation` | `str \| null` | Ссылка (П. 2.1) |
| `clause_text` | `str \| null` | Текст пункта (для рендера) |
| `message` | `str` | Готовая фраза для пользователя — **использовать как есть** |
| `breakdown` | `[{step, formula, value}]` | Расшифровка расчёта (шаг/формула/значение как строка) |
| `clarifying_question` | `str \| null` | Если не `null` — показать вопрос с чипами |
| `candidate_risk_codes` | `[str]` | Варианты для чипов (если `clarifying_question` не `null`) |

#### Как рендерить `candidate_risk_codes`

Коды без человекочитаемых имён. Нужно **смапить на UI**. Два варианта:
1. **Захардкодить словарь на фронте** — 2 значения для `THEFT_HOME`/`THEFT_STREET`. Маленькая таблица.
2. **Использовать поле `risk_name`** — но его нет в `candidate_risk_codes` (там массив строк). Значит — вариант 1.

Мини-словарь для UI:
```ts
const RISK_LABELS: Record<string, string> = {
  THEFT_HOME: "Дом / офис",
  THEFT_STREET: "Улица / транспорт",
};
```
Для остальных рисков (FALL, LIQUID, MECHANICAL, FIRE, POWER_SURGE) чипы не нужны — они всегда однозначны по ключевым словам.

#### Состояния

| Ситуация | HTTP | UI |
|---|---|---|
| Успех | 200 | Карточка предварительного расчёта **или** уточнение |
| Полис не найден | 404 `POLICY_NOT_FOUND` | «Полис не найден» |
| Полис не `issued` | 422 `VALIDATION_ERROR` | Скрыть форму / «Полис ещё не выпущен» |
| В заказе нет позиций | 422 `VALIDATION_ERROR` | Техническая ошибка |
| Агент недоступен | 502 `AGENT_UNAVAILABLE` | «Сервис временно недоступен, попробуйте позже» |

**Fallback на стороне агента:** если LLM недоступна, агент сам использует keyword-матч («уронил» → FALL, «залил» → LIQUID, «украли» → ambiguous). Frontend получает **200** с валидным ответом. Разницы не видно.

**Fallback на стороне shop:** для Claim Assist **нет** локального фолбэка. Если агент упал → 502.

#### Флоу уточнения (2 запроса)

```
┌─ Пользователь ввёл «украли телефон» ─────────────┐
│                                                   │
│ POST /api/v1/claim-assist                        │
│ {policy_id, user_description: "украли телефон"}   │
│                                                   │
│ ← 200 {assist: {verdict: null,                    │
│         clarifying_question: "Кража...?",         │
│         candidate_risk_codes: [A, B]}}            │
└───────────────────┬───────────────────────────────┘
                    │
                    ▼
      ┌─────────────────────────────────┐
      │ UI: показать исходный текст +   │
      │ уточняющий вопрос с чипами      │
      │ [Дом / офис] [Улица / транспорт]│
      └───────────┬─────────────────────┘
                  │ пользователь выбрал «Дом / офис» (THEFT_HOME)
                  ▼
┌───────────────────────────────────────────────────┐
│ POST /api/v1/claim-assist                         │
│ {policy_id,                                       │
│  user_description: "украли телефон",  // тот же  │
│  risk_code_hint: "THEFT_HOME"}        // новый   │
│                                                   │
│ ← 200 {assist: {verdict: payout, amount_rub: ...}} │
└───────────────────────────────────────────────────┘
```

**⚠️ `user_description` остаётся обязательным** на втором запросе (min_length=1). Frontend должен **сохранять исходный текст** в state и отправлять его снова с добавленным `risk_code_hint`.

Альтернатива (если не хочется возиться): после выбора чипа можно отправить `user_description: "уточнено: THEFT_HOME"` — но это ломает семантику. Лучше сохранять исходный текст.

#### Пример UI (успех)

```
Экран «Подать заявление»:

  Опишите, что произошло
  ┌──────────────────────────────────────────┐
  │ уронил телефон на плитку, треснул экран  │
  └──────────────────────────────────────────┘
  Дата: [01.06.2026]  Сумма ущерба: [10 000 ₽]
  [ Проверить ]
  
  ── после submit ──
  
  ┌── Предварительный расчёт ────────────────┐
  │ ✓ Покрыт                                 │
  │                                          │
  │ Выплата: 7 500 ₽                         │
  │                                          │
  │ П. 2.1: Повреждение устройства в         │
  │ результате падения с высоты              │
  │                                          │
  │ Как получилась сумма:                    │
  │ • Ущерб:           10 000 ₽              │
  │ • Пропорция (80%):  8 000 ₽              │
  │ • Франшиза:          −500 ₽              │
  │ • Лимит:            7 500 ₽              │
  │                                          │
  │ [ Подать заявление ]                     │
  └──────────────────────────────────────────┘
```

#### Пример UI (уточнение)

```
  Вы описали: «украли телефон»
  
  ┌── Уточните ──────────────────────────────┐
  │ Кража произошла дома/в офисе или на улице?│
  │                                          │
  │ [ Дом / офис ]  [ Улица / транспорт ]    │
  └──────────────────────────────────────────┘
```

---

### 4.2 Explain Denial — «Почему отказ»

#### Endpoint

```
POST /api/v1/claims/{claim_id}/explain
```

**Request body:** нет. `claim_id` в path.

`claim_id` берётся из ответа `POST /api/v1/demo/claim` (поле `claim_id`).

#### Response (200 OK)

```json
{
  "explanation": {
    "summary": [
      {
        "text": "Ваш случай — THEFT_STREET.",
        "clause_id": "EXCLUSION-7"
      },
      {
        "text": "По правилам (П. 3.4) кража вне места хранения не покрывается.",
        "clause_id": "EXCLUSION-7"
      },
      {
        "text": "Вот что покрывается: падение, жидкость, кража из дома.",
        "clause_id": "COVERAGE-1"
      }
    ],
    "clause_ids": ["EXCLUSION-7", "COVERAGE-1"],
    "what_could_change": [
      "Если кража произошла дома или в офисе — это уже другой случай (THEFT_HOME), он покрывается."
    ],
    "possible_appeal": true
  }
}
```

**Поля:**

| Поле | Тип | UI |
|---|---|---|
| `summary` | `[{text, clause_id}]` | Основной блок «Почему отказ» — список пунктов |
| `clause_ids` | `[str]` | Техническое |
| `what_could_change` | `[str]` | «Что могло бы изменить ситуацию» — список подсказок |
| `possible_appeal` | `bool` | Показывать ли кнопку «Оспорить» |

**Гарантия:** `summary` **всегда** содержит `clause_id` отказа (тот, что в запросе) — это валидируется на агенте. Если LLM попыталась выдумать другой пункт или забыть обязательный, ответ заменяется детерминированным шаблоном. Frontend **не должен** это различать.

#### Состояния

| Ситуация | HTTP | UI |
|---|---|---|
| Успех | 200 | Карточка объяснения |
| Claim не найден | 404 `CLAIM_NOT_FOUND` | «Заявление не найдено» |
| Claim не denial | 422 `VALIDATION_ERROR` | Скрыть блок (объяснение только для отказов) |
| Агент недоступен | 200 (fallback в shop) | **Та же карточка**, шаблонный текст |

**Fallback на стороне shop:** да. При `AGENT_UNAVAILABLE` shop возвращает 200 с шаблонным `summary` (`[{text: "Ваш случай — {risk_code}.", clause_id}, {text: "По правилам...", clause_id}]`). `possible_appeal: false`, `what_could_change: []`.

**Frontend не должен** показывать ошибку 502 для Explain Denial — его не будет.

#### Когда вызывать

Когда `claim.verdict === "denial"` на экране заявления. Кнопка «Почему отказ?» или автоматически при показе вердикта.

#### Пример UI

```
Экран заявления (verdict: denial):

  ✗ Отказ в выплате
  Сумма: 0 ₽
  
  ┌── Почему отказ ──────────────────────────┐
  │ Ваш случай — кража на улице.             │
  │ По правилам (П. 3.4) кража вне места     │
  │ хранения не покрывается.                 │
  │ Вот что покрывается: падение (80%),      │
  │ жидкость (70%), кража из дома (100%).    │
  └──────────────────────────────────────────┘
  
  ┌── Что могло бы изменить ситуацию ────────┐
  │ Если кража произошла дома или в офисе —  │
  │ это уже другой случай (THEFT_HOME), он   │
  │ покрывается.                             │
  │                                          │
  │ [ Оспорить ]                             │
  └──────────────────────────────────────────┘
```

---

### 4.3 Appeal — «Оспорить отказ»

#### Endpoint

```
POST /api/v1/claims/{claim_id}/appeal
Content-Type: application/json
```

**Request:**
```json
{
  "risk_code": "THEFT_HOME",
  "damage_amount": "10000",
  "occurred_at": "2026-06-01T12:00:00+05:00",
  "description": "На самом деле украли дома"
}
```

| Поле | Обязательное | Тип | Что |
|---|---|---|---|
| `risk_code` | ✅ | `str` | Новый код риска (из списка `RISK_CODES` или `candidate_risk_codes`) |
| `damage_amount` | ✅ | `str` (decimal) | Сумма ущерба |
| `occurred_at` | ❌ | `str` | ISO 8601. Если `null` — берётся из исходного claim |
| `description` | ❌ | `str` | Комментарий пользователя (сохраняется в истории) |

**Response (200 OK):**
```json
{
  "claim_id": "claim-abc123",
  "old_verdict": "denial",
  "new_verdict": "payout",
  "old_amount_rub": 0,
  "new_amount_rub": 7500,
  "clause_id": "COVERAGE-4",
  "citation": "П. 2.4"
}
```

**Response (200 OK) — если пересчёт оставил отказ:**
```json
{
  "claim_id": "claim-abc123",
  "old_verdict": "denial",
  "new_verdict": "denial",
  "old_amount_rub": 0,
  "new_amount_rub": 0,
  "clause_id": "EXCLUSION-7",
  "citation": "П. 3.4"
}
```

**Поля:**

| Поле | Тип | UI |
|---|---|---|
| `claim_id` | `str` | Для обновления state |
| `old_verdict` | `str` | Что было: `"denial"` / `"payout"` |
| `new_verdict` | `str` | Что стало |
| `old_amount_rub` | `int` | Было (0 при denial) |
| `new_amount_rub` | `int` | Стало |
| `clause_id` | `str` | Новый пункт правил (может совпадать с old) |
| `citation` | `str` | `П. 2.4` |

#### Состояния

| Ситуация | HTTP | UI |
|---|---|---|
| Успех | 200 | Diff «Было → Стало» |
| Claim не найден | 404 `CLAIM_NOT_FOUND` | «Заявление не найдено» |
| Полис не `issued` | 422 `VALIDATION_ERROR` | «Оспаривание недоступно» |
| Неизвестный `risk_code` | 422 `VALIDATION_ERROR` | «Неверный код риска» |
| Некорректный `damage_amount` | 422 `VALIDATION_ERROR` | «Сумма должна быть числом» |
| `calculate_payout` вернул error | 422 `VALIDATION_ERROR` | Техническая — generic |

**Fallback на стороне shop:** **нет**. Appeal — чисто детерминированный расчёт через `calculate_payout`. Агент **не вызывается**. Если полис невалидный — 422.

**⚠️ После успешного appeal** — кэш claim нужно инвалидировать:
```
GET /api/v1/claims/{claim_id}  → покажет new_verdict, new_amount_rub
```
Frontend должен **перезапросить** claim после appeal, чтобы показать актуальное состояние на экране заявления.

#### Когда вызывать

- По кнопке «Оспорить» на экране отказа (`possible_appeal: true`).
- Обычно пользователь указывает **новый `risk_code`** (например, увидел подсказку «если это было дома — THEFT_HOME») и **новую сумму**, если считает, что она была неверной.

#### UI-флоу

```
Экран заявления (denial):

  ┌── Что могло бы изменить ситуацию ────────┐
  │ Если кража произошла дома или в офисе —  │
  │ это уже другой случай (THEFT_HOME)...    │
  │ [ Оспорить ]                             │
  └──────────────────────────────────────────┘

  ── клик «Оспорить» ──

  ┌── Оспаривание заявления ─────────────────┐
  │                                          │
  │ Тип события:                             │
  │ ○ Кража на улице (THEFT_STREET)          │
  │ ● Кража из дома / офиса (THEFT_HOME)     │
  │                                          │
  │ Дата: [01.06.2026]                       │
  │ Сумма ущерба: [10 000]                   │
  │ Комментарий: [На самом деле дома]        │
  │                                          │
  │ [ Пересчитать ]                          │
  └──────────────────────────────────────────┘

  ── после submit ──

  ┌── Результат пересмотра ──────────────────┐
  │ Было:  ✗ Отказ         0 ₽              │
  │                      ↓                   │
  │ Стало: ✓ Выплата    7 500 ₽             │
  │                                          │
  │ П. 2.4: Кража устройства из места        │
  │ хранения (дом, офис)                     │
  └──────────────────────────────────────────┘
```

**Важно про UI:** если `old_verdict === new_verdict` (пересчёт не помог), показывать **нейтральный** результат, а не «успех». Пользователь должен понять, что оспаривание не изменило решение, а не что он «выиграл».

---

## 5. Сводная таблица endpoint'ов

| Фича | Endpoint | Method | Тело | Возможные ошибки |
|---|---|---|---|---|
| Value Narrative | `/api/v1/carts/{cart_id}/value-narrative` | POST | нет | 404, 422, **502** |
| Policy Receipt | `/api/v1/policies/{policy_id}/receipt` | GET | нет | 404, 422 (нет **502** — фолбэк) |
| Claim Assist | `/api/v1/claim-assist` | POST | `{policy_id, user_description, ...}` | 404, 422, **502** |
| Explain Denial | `/api/v1/claims/{claim_id}/explain` | POST | нет | 404, 422 (нет **502** — фолбэк) |
| Appeal | `/api/v1/claims/{claim_id}/appeal` | POST | `{risk_code, damage_amount, ...}` | 404, 422 |

**Где 502 — нужен fallback UI:**
- Value Narrative: показать generic-блок или скрыть
- Claim Assist: показать «сервис недоступен»

**Где 502 нет** (shop делает локальный fallback):
- Policy Receipt
- Explain Denial

---

## 6. Общие паттерны для UI

### 6.1 Скелетоны (loading states)

Все 5 endpoint'ов могут отвечать 1–3 секунды (LLM). Показывать skeleton на **каждый** блок, пока грузится:
- Value Narrative → 3 карточки-плейсхолдера в сетке сценариев + 2 строки в «исключениях».
- Policy Receipt → skeleton карточки.
- Claim Assist → spinner на кнопке + disabled форма.
- Explain Denial → skeleton 3 строк + 1 блок подсказки.
- Appeal → spinner на кнопке.

### 6.2 Кэширование

- **Value Narrative** — кэшировать по `cart_id` до изменения корзины. Инвалидировать после `POST /insurance-offer` (чтобы обновить `headline`).
- **Policy Receipt** — кэшировать по `policy_id` после первого успеха. Пока полис `issued`, receipt не меняется.
- **Explain Denial** — кэшировать по `claim_id`. Если `claim.verdict === "denial"`, ответ не меняется.
- **Claim Assist** — не кэшировать (пользователь может менять форму).
- **Appeal** — не кэшировать. После успеха — инвалидировать кэш `get_claim(claim_id)` и `explain_denial(claim_id)`.

### 6.3 Форматирование

- **Деньги:** `39500` → `39 500 ₽` (пробел-разделитель, знак рубля). Никаких копеек — все `_rub` поля целые.
- **Проценты** (только в `text` от LLM): `80%` — показывать как есть, если встретится в `text`.
- **Даты** `2026-06-01T12:00:00+05:00` → `1 июня 2026` (или `01.06.2026`).
- **Дедлайн полиса** `2027-01-01` → `1 января 2027`.
- **`clause_id`** (COVERAGE-1, EXCLUSION-7) — на фронте **не показывать**. Если нужен бейдж — брать из `citation` (П. 2.1) или из `clause_text` (в нём уже есть `П. X.Y:` в начале для части правил).

### 6.4 Маппинг `risk_code` → иконка/название

Где показываете `scenarios` — можно добавить иконки:
```ts
const RISK_ICONS: Record<string, string> = {
  FALL: "📱",        // или SVG
  LIQUID: "💧",
  MECHANICAL: "🔨",
  THEFT_HOME: "🏠",
  FIRE: "🔥",
  POWER_SURGE: "⚡",
};
```
Это — **дизайнерское решение**, но фронту удобно подготовить.

### 6.5 Единый обработчик ошибок

```ts
async function handleError(response: Response) {
  const err = await response.json();  // {code, message, details}
  switch (err.code) {
    case "AGENT_UNAVAILABLE":
      return showToast("Сервис временно недоступен, попробуйте позже");
    case "CART_NOT_FOUND":
    case "POLICY_NOT_FOUND":
    case "CLAIM_NOT_FOUND":
      return showToast(err.message);
    case "VALIDATION_ERROR":
      return showToast("Проверьте введённые данные");
    default:
      return showToast("Что-то пошло не так");
  }
}
```

---

## 7. Как тестировать локально

```bash
# 1. Запустить агент (нужен GIGACHAT_CREDENTIALS или AGENT_LLM=off для детерминированного)
uvicorn backend.agent.service:app --port 8001

# 2. Запустить магазин
AGENT_BASE_URL=http://localhost:8001 uvicorn backend.shop.main:create_app --factory --port 8000

# 3. Проверить Swagger магазина
open http://localhost:8000/docs
```

В Swagger будут все эндпоинты (10a, 13a, 15, 16, 17). Для ручного теста:

```bash
# Полный flow:
# 1. Корзина
curl -X POST http://localhost:8000/api/v1/carts | jq
# 2. Товар
curl -X POST http://localhost:8000/api/v1/carts/cart-XXX/items \
  -H "Content-Type: application/json" -d '{"product_id": "prod-001", "quantity": 1}'
# 3. Value Narrative
curl -X POST http://localhost:8000/api/v1/carts/cart-XXX/value-narrative | jq
# 4. Оффер
curl -X POST http://localhost:8000/api/v1/carts/cart-XXX/insurance-offer | jq
# 5. Checkout
curl -X POST http://localhost:8000/api/v1/checkout \
  -H "Idempotency-Key: test-1" \
  -H "Content-Type: application/json" \
  -d '{"cart_id":"cart-XXX","offer_id":"offer-YYY","insurance_decision":"accepted","customer":{"name":"Иван","contact":"ivan@example.com"}}' | jq
# 6. Policy Receipt
curl http://localhost:8000/api/v1/policies/policy-ZZZ/receipt | jq
# 7. Claim Assist
curl -X POST http://localhost:8000/api/v1/claim-assist \
  -H "Content-Type: application/json" \
  -d '{"policy_id":"policy-ZZZ","user_description":"уронил телефон"}' | jq
# 8. Demo claim → denial (для explain-denial)
curl -X POST http://localhost:8000/api/v1/demo/claim \
  -H "Content-Type: application/json" \
  -d '{"order_id":"order-AAA","risk_code":"THEFT_STREET","damage_amount":"10000"}' | jq
# 9. Explain Denial
curl -X POST http://localhost:8000/api/v1/claims/claim-BBB/explain | jq
# 10. Appeal
curl -X POST http://localhost:8000/api/v1/claims/claim-BBB/appeal \
  -H "Content-Type: application/json" \
  -d '{"risk_code":"THEFT_HOME","damage_amount":"10000"}' | jq
```

**Если не хочется запускать агент** — используй `AGENT_BASE_URL=asgi://stub`. В stub-режиме:
- Value Narrative, Policy Receipt, Claim Assist, Explain Denial → **502** (stub не реализует новые операции, `.get(path)` → `AgentUnavailable`)
- Appeal → **работает** (не использует агента)
- `recommend-policy`, `explain-coverage`, `issue-policy`, `check-coverage` — работают (есть в stub)

**Вывод:** для тестирования новых фич **нужен реальный агент** (хотя бы с `AGENT_LLM=off` — детерминированный режим). Или моки на фронте.

---

## 8. FAQ для фронта

**Q: Можно ли показывать Value Narrative, если корзина пуста?**
A: Нет — 422 `CART_IS_EMPTY`. Сначала добавьте товар.

**Q: Что делать, если Value Narrative вернул 502?**
A: Скрыть блок. Можно показать fallback: «Страховка защищает от падения, жидкости, кражи». Но это уже не контрактный текст, а ваш собственный.

**Q: Policy Receipt никогда не вернёт 502?**
A: Правильно. Shop делает локальный fallback при `AGENT_UNAVAILABLE`. 502 быть **не может**.

**Q: Могу ли я использовать `value_facts` из ответа Value Narrative для рендера?**
A: Не нужно — `narrative` уже содержит человекочитаемые тексты (`text`). `value_facts` — это сырые факты для агента. Единственное полезное поле — `coverage_period_days` (365).

**Q: Что показывать, если `assist.verdict === "denial"` в Claim Assist?**
A: Карточку «Не покрыт» с `clause_text` и `citation`. **Не путать с Explain Denial** — там отдельный endpoint для объяснения (с `what_could_change` и `possible_appeal`).

**Q: Можно ли объединить Claim Assist и Explain Denial в один экран?**
A: Да, по UX. Claim Assist возвращает `verdict: denial` и `clause_id` — можно сразу подгрузить Explain Denial (`POST /claims/{claim_id}/explain`) и показать «Почему отказ» + «Оспорить».

**Q: Сколько раз можно вызывать Appeal?**
A: Технически — сколько угодно. Каждый appeal пересчитывает claim и сохраняет `old_verdict` в `claim.appeal_history` (не в ответе, но в реестре). UI ограничений не накладывает.

**Q: Что показывать, если `old_verdict === new_verdict` в Appeal?**
A: Нейтральный результат: «По новым данным решение не изменилось: отказ». **Не** показывать «успех».

**Q: Как показывать `breakdown` в Claim Assist?**
A: Как таблицу «шаг / формула / значение». Если места мало — можно только `value` (итоговое) и `step` (человекочитаемое). `formula` — опционально, для технически подкованных пользователей.

**Q: Есть ли в ответе `request_id`?**
A: В **Shop API** — нет (кроме ошибок, там есть `code`/`message`). `request_id` есть на уровне Agent API (внутри) и в логах. Фронту не нужен.

**Q: Где взять `claim_id` для Explain Denial?**
A: Из ответа `POST /api/v1/demo/claim` (поле `claim_id`) или `GET /api/v1/policies/{id}/claims` (список).

**Q: Какой `risk_code` использовать в Appeal?**
A: Из `candidate_risk_codes` (если пользователь нажал «Оспорить» после Explain Denial) или из списка `RISK_CODES` (6 покрытых + 6 исключений). Обычно это `THEFT_HOME` при оспаривании `THEFT_STREET`.

**Q: Можно ли показывать `clause_id` (COVERAGE-1) пользователю?**
A: Нет. Пользователь видит `citation` (П. 2.1) и `clause_text`. `clause_id` — внутренний идентификатор для валидации.

**Q: Что если LLM вернул текст с числами, которых нет в `value_facts`?**
A: Агент сам это ловит (`validators.py`) и заменяет ответ на детерминированный шаблон. Frontend получит **валидный** ответ в любом случае. Разницы не видно.

---

## 9. Чек-лист перед сдачей фич

- [ ] Value Narrative рендерится на экране корзины, есть блок «Честные исключения»
- [ ] Skeleton для Value Narrative (пока грузится)
- [ ] Value Narrative обрабатывает 502 (скрывает/показывает fallback)
- [ ] Policy Receipt рендерится на экране «Спасибо за покупку» и на странице полиса
- [ ] Policy Receipt **не показывает** ошибку, если `source: "fallback"` (это валидный ответ)
- [ ] Claim Assist — форма, не чат
- [ ] Claim Assist обрабатывает `clarifying_question` с чипами
- [ ] Claim Assist обрабатывает 502 («Сервис недоступен»)
- [ ] Explain Denial рендерит `summary` + `what_could_change` + кнопку «Оспорить» (если `possible_appeal`)
- [ ] Appeal-модалка/форма, `old_verdict === new_verdict` → нейтральный результат
- [ ] Appeal-успех → инвалидация кэша `claim` и `explain-denial`
- [ ] Все деньги форматируются как `39 500 ₽`
- [ ] Даты форматируются из ISO 8601
- [ ] Единый обработчик ошибок для 404/422/502

---

## 10. Итог: что нового на фронте

1. **Value Narrative** — карточка «Что вы получаете» в корзине.
2. **Policy Receipt** — карточка «Ваш полис» после покупки.
3. **Claim Assist** — форма «Опишите, что случилось» → предварительный расчёт или уточнение.
4. **Explain Denial** — блок «Почему отказ» + подсказка + кнопка «Оспорить».
5. **Appeal** — форма оспаривания + diff «Было → Стало».

**Не чат.** Claim Assist — это **форма** с опциональным уточнением (чипы), а не многошаговый диалог. Если хочется стилизовать под чат — это **ваше решение на фронте**, но API stateless и рассчитан на 1–2 запроса.