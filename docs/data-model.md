# Утверждённая схема данных

Кейс «Страховка в один клик» · Backend-1 · версия 1.0
Статус: на утверждение тимлиду, фронтенду, разработчику агента и ответственному за страховые события.

## Общие соглашения

- Деньги хранятся в рублях, целые числа (int). Валюта — отдельным полем `currency`.
- Идентификаторы — строки (`prod-001`, `cart-001` и т. д.).
- Даты — ISO 8601 с часовым поясом.
- Перечисления фиксируются словарями ниже; новые значения добавляются только через согласование.

## Справочник рисков и правил покрытия (база правил)

Источник: утверждённая таблица правил страхования. Каждое событие имеет код, признак покрытия, цитату из правил, процент выплаты и максимальную сумму.

| № | Код события (risk_code) | Название | Покрывается? | Цитата из правил | Процент выплаты | Макс. сумма (руб.) |
|---|---|---|---|---|---|---|
| 1 | FALL | Падение устройства | Да | П. 2.1: Повреждение устройства в результате падения с высоты | 80% | 50000 |
| 2 | LIQUID | Попадание жидкости | Да | П. 2.2: Повреждение в результате попадания жидкости | 70% | 50000 |
| 3 | MECHANICAL | Механическое повреждение | Да | П. 2.3: Механическое повреждение корпуса или экрана | 60% | 30000 |
| 4 | THEFT_HOME | Кража из места хранения | Да | П. 2.4: Кража устройства из места хранения (дом, офис) | 100% | 50000 |
| 5 | FIRE | Пожар | Да | П. 2.5: Повреждение в результате пожара | 100% | 50000 |
| 6 | POWER_SURGE | Скачок напряжения | Да | П. 2.6: Выход из строя из-за скачка напряжения в сети | 75% | 40000 |
| 7 | THEFT_STREET | Кража вне места хранения | Нет | П. 3.4: Кража вне места хранения (улица, транспорт) не покрывается | 0% | 0 |
| 8 | LOSS | Утеря устройства | Нет | П. 3.5: Утеря устройства не является страховым случаем | 0% | 0 |
| 9 | WEAR | Естественный износ | Нет | П. 3.6: Естественный износ и амортизация не покрываются | 0% | 0 |
| 10 | SOFTWARE | Программные сбои | Нет | П. 3.7: Программные сбои и вирусы не покрываются | 0% | 0 |
| 11 | NEGLIGENCE | Небрежное обращение | Нет | П. 3.8: Повреждение по причине небрежного обращения не покрывается | 0% | 0 |
| 12 | INTENT | Умышленное повреждение | Нет | П. 3.9: Умышленное повреждение застрахованным лицом не покрывается | 0% | 0 |

Правила с `Покрывается = Нет` хранятся как `rule_type = exclusion` — агент и будущий claims-контур обязаны давать отказ с цитатой конкретного пункта.

---

## 1. Product — товар магазина

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | Уникальный идентификатор, например `prod-001` |
| name | string | да | Название товара |
| category | string | да | Категория (`smartphones`, `laptops`, `tablets`, `audio`, `accessories`) |
| description | string | да | Описание |
| price | integer | да | Цена в рублях, целое число, > 0 |
| currency | string | да | ISO 4217, по умолчанию `RUB` |
| manufacturer | string \| null | нет | Производитель |
| model | string \| null | нет | Модель |
| warranty_months | integer \| null | нет | Гарантия в месяцах |
| image_url | string \| null | нет | Ссылка на изображение |
| attributes | json | да | Специфичные характеристики |
| risk_factors | json | да | Список рисков по справочнику выше |
| is_active | boolean | да | Участвует в каталоге |

Пример `attributes`:

```json
{ "storage_gb": 256, "screen_size_inches": 6.7, "water_resistance": "IP68" }
```

Пример `risk_factors` (только коды из справочника):

```json
[
  { "code": "FALL", "description": "Падение устройства" },
  { "code": "LIQUID", "description": "Попадание жидкости" },
  { "code": "MECHANICAL", "description": "Механическое повреждение" }
]
```

Ограничения: `price > 0`; коды `risk_factors` строго из справочника рисков.

## 2. InsuranceProduct — страховой продукт

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | Например `device-protection` |
| name | string | да | Название |
| description | string | да | Описание |
| applicable_categories | json (string[]) | да | Категории товаров, к которым применим |
| premium_rule | string | да | Код детерминированного правила расчёта премии (`PERCENT_OF_PRODUCT_PRICE`). Считает backend, не агент |
| premium_percent | integer | да | Процент от цены товара (например, 3 = 3%) |
| coverage_amount | integer | да | Максимальная страховая сумма в рублях |
| coverage_period_days | integer | да | Период покрытия в днях |
| terms_version | string | да | Версия условий, semver (`1.0.0`) |
| is_active | boolean | да | Доступен для продажи |

Пример:

```json
{
  "id": "device-protection",
  "name": "Защита техники",
  "description": "Покрытие случайных повреждений и кражи из места хранения",
  "applicable_categories": ["smartphones", "laptops", "tablets"],
  "premium_rule": "PERCENT_OF_PRODUCT_PRICE",
  "premium_percent": 3,
  "coverage_amount": 50000,
  "coverage_period_days": 365,
  "terms_version": "1.0.0",
  "is_active": true
}
```

## 3. CoverageRule — условие страхования

Хранит покрытия, лимиты и исключения как отдельные записи. Именно эти пункты цитируются при отказе в будущем claims-контуре.

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | Например `rule-001` |
| insurance_product_id | string | да | Ссылка на InsuranceProduct |
| clause_id | string | да | Номер пункта (`COVERAGE-1`, `LIMIT-1`, `EXCLUSION-7`) |
| clause_text | string | да | Дословный текст пункта |
| rule_type | enum | да | `coverage` \| `limit` \| `exclusion` |
| risk_code | string \| null | нет | Код события из справочника (`FALL`, `THEFT_HOME`, …); null для общих лимитов |
| payout_percent | integer \| null | нет | Процент выплаты по событию (80, 70, 60, 100, 75); null у исключений и лимитов |
| max_payout | integer \| null | нет | Максимальная сумма выплаты по событию в рублях |
| citation | string | да | Ссылка на пункт правил (например, «П. 2.1») |
| terms_version | string | да | Версия условий |

Стартовое наполнение полностью повторяет справочник рисков: события 1–6 — `coverage` с процентами и максимумами; события 7–12 — `exclusion`; плюс общие лимиты (`LIMIT-1`: выплата не превышает страховую сумму полиса; `EXCLUSION-0`: события до начала срока страхования не покрываются).

Версионирование: опубликованная версия условий (terms_version) неизменна. При любом изменении текста, процентов или сумм создаётся новая версия условий (`1.0.1`, `1.1.0` и т. д.), а старая сохраняется в базе без изменений — полисы, выпущенные по старой версии, навсегда ссылаются на свои исходные условия через `terms_version`.

## 4. Cart — корзина

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| status | enum | да | `active` \| `checked_out` |
| created_at | datetime | да | |
| updated_at | datetime | да | |

Корзина после оформления не используется повторно.

## 5. CartItem — позиция корзины

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| cart_id | string | да | Ссылка на Cart |
| product_id | string | да | Ссылка на Product |
| quantity | integer | да | > 0 |
| unit_price | integer | да | Цена на момент добавления |

Ограничения: один товар не дублируется в рамках корзины (при повторном добавлении quantity увеличивается); цена фиксируется в CartItem как снимок при добавлении и при checkout используется именно она — итог не пересчитывается по текущей цене каталога, чтобы цена для пользователя была предсказуемой.

## 6. InsuranceOffer — страховое предложение

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| cart_id | string | да | |
| insurance_product_id | string | да | |
| cart_snapshot_hash | string | да | Хэш состава корзины; меняется при изменении — оффер устаревает |
| premium | integer | да | Премия в рублях, рассчитана backend |
| coverage_amount | integer | да | Страховая сумма |
| terms_version | string | да | |
| status | enum | да | `offered` \| `accepted` \| `declined` \| `expired` |
| created_at | datetime | да | |
| expires_at | datetime | да | |

## 7. Order — заказ

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| cart_id | string | да | |
| status | enum | да | `created` \| `completed` \| `failed` |
| items_total | integer | да | |
| policy_total | integer | да | 0, если полис не оформлялся |
| grand_total | integer | да | |
| customer_name | string | да | |
| customer_contact | string | да | |
| idempotency_key | string | да | Уникален; защита от повторного checkout |
| created_at | datetime | да | |

## 8. OrderItem — снимок состава заказа

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| order_id | string | да | |
| product_id | string | да | |
| product_name | string | да | Фиксируется на момент покупки |
| unit_price | integer | да | Фиксируется на момент покупки |
| quantity | integer | да | |
| line_total | integer | да | |

## 9. Policy — полис

| Поле | Тип | Обязательное | Описание |
|---|---|---|---|
| id | string | да | |
| policy_number | string \| null | нет | `POL-2026-XXXXXX`, заполняется при выпуске |
| order_id | string | да | |
| insurance_product_id | string | да | |
| status | enum | да | `issuing` \| `issued` \| `failed` |
| premium | integer | да | |
| coverage_amount | integer | да | |
| starts_at | datetime | да | |
| ends_at | datetime | да | |
| terms_version | string | да | |
| external_operation_id | string | да | operation_id операции выпуска у агента |
| document_path | string \| null | нет | Путь к DOCX-полису, если включён в MVP |
| error_code | string \| null | нет | |
| error_message | string \| null | нет | |
| created_at | datetime | да | |
| issued_at | datetime \| null | нет | |

Полис содержит все поля, необходимые будущему claims-контуру: риски и выплаты доступны через InsuranceProduct → CoverageRule по `terms_version`.

## Связи

```
Cart 1 ─── n CartItem
Product 1 ─── n CartItem

Cart 1 ─── 0..1 InsuranceOffer
InsuranceProduct 1 ─── n CoverageRule

Order 1 ─── n OrderItem
Order 1 ─── 0..1 Policy
InsuranceProduct 1 ─── n Policy
```

## Допустимые переходы статусов

Корзина: `active → checked_out`
Оффер: `offered → accepted`, `offered → declined`, `offered → expired`
Полис: `issuing → issued`, `issuing → failed`
Заказ: `created → completed`, `created → failed`

Запрещённые переходы (явно фиксируются): `issued → issuing`, `checked_out → active`, `accepted → offered`, `failed → issuing`, `expired → accepted`.

## Транзакционность

Атомарно выполняются:
1. Создание Order и OrderItem.
2. Создание заказа и записи Policy (при принятом оффере).
3. Перевод корзины в `checked_out`.
4. Сохранение результата выпуска полиса (номер, issued_at, либо error_code/error_message).

## Что фиксируется на момент заказа

- Название и цена каждого товара (OrderItem) — защита от изменения каталога.
- premium и coverage_amount оффера — защита от изменения прайса страховки.
- terms_version — чтобы знать, какая редакция условий действует на полис.

## Что предназначено для будущего claims-контура

- CoverageRule (risk_code, payout_percent, max_payout, citation) — единый источник для решений по событиям и обязательных цитат при отказе.
- Поля Policy: policy_number, период (starts_at/ends_at), terms_version.
- Модель ClaimEvent (будущая): id, policy_id, risk_code, occurred_at, description, decision, citation_clause_id — добавляется отдельной задачей, интерфейсы уже совместимы.

## Критерий готовности

- Каждая сущность имеет понятное назначение; типы и обязательность определены.
- Статусы и переходы описаны, включая запрещённые.
- Понятно, что фиксируется на момент покупки.
- Разработчик агента подтвердил достаточность входных данных.
- Ответственный за claims-контур подтвердил совместимость модели Policy и CoverageRule со справочником из 12 событий.
- Документ в репозитории (`docs/data-model.md`).
