# -*- coding: utf-8 -*-
"""Стартовое наполнение БД (B1-08): 10 товаров, страховой продукт,
база правил CoverageRule по справочнику из 12 событий (docs/data-model.md).

Коды рисков в каталоге в сумме покрывают весь утверждённый справочник:
FALL, LIQUID, MECHANICAL, THEFT_HOME, FIRE, POWER_SURGE,
THEFT_STREET, LOSS, WEAR, SOFTWARE, NEGLIGENCE, INTENT.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import CoverageRule, InsuranceProduct, Product

INSURANCE_PRODUCT_ID = "device-protection"
TERMS_VERSION = "1.0.0"

# Утверждённый справочник 12 событий (docs/data-model.md § справочник).
RISK_CATALOG: dict[str, str] = {
    "FALL": "Падение устройства",
    "LIQUID": "Попадание жидкости",
    "MECHANICAL": "Механическое повреждение",
    "THEFT_HOME": "Кража из места хранения",
    "FIRE": "Пожар",
    "POWER_SURGE": "Скачок напряжения",
    "THEFT_STREET": "Кража вне места хранения",
    "LOSS": "Утеря устройства",
    "WEAR": "Естественный износ",
    "SOFTWARE": "Программные сбои",
    "NEGLIGENCE": "Небрежное обращение",
    "INTENT": "Умышленное повреждение",
}

COVERAGE_RULES_SEED = [
    # 6 покрытий
    (
        "rule-001",
        "COVERAGE-1",
        "Повреждение устройства в результате падения с высоты",
        "coverage",
        "FALL",
        80,
        50000,
        "П. 2.1",
    ),
    (
        "rule-002",
        "COVERAGE-2",
        "Повреждение в результате попадания жидкости",
        "coverage",
        "LIQUID",
        70,
        50000,
        "П. 2.2",
    ),
    (
        "rule-003",
        "COVERAGE-3",
        "Механическое повреждение корпуса или экрана",
        "coverage",
        "MECHANICAL",
        60,
        30000,
        "П. 2.3",
    ),
    (
        "rule-004",
        "COVERAGE-4",
        "Кража устройства из места хранения (дом, офис)",
        "coverage",
        "THEFT_HOME",
        100,
        50000,
        "П. 2.4",
    ),
    (
        "rule-005",
        "COVERAGE-5",
        "Повреждение в результате пожара",
        "coverage",
        "FIRE",
        100,
        50000,
        "П. 2.5",
    ),
    (
        "rule-006",
        "COVERAGE-6",
        "Выход из строя из-за скачка напряжения в сети",
        "coverage",
        "POWER_SURGE",
        75,
        40000,
        "П. 2.6",
    ),
    # 6 исключений
    (
        "rule-007",
        "EXCLUSION-7",
        "Кража вне места хранения (улица, транспорт) не покрывается",
        "exclusion",
        "THEFT_STREET",
        None,
        None,
        "П. 3.4",
    ),
    (
        "rule-008",
        "EXCLUSION-8",
        "Утеря устройства не является страховым случаем",
        "exclusion",
        "LOSS",
        None,
        None,
        "П. 3.5",
    ),
    (
        "rule-009",
        "EXCLUSION-9",
        "Естественный износ и амортизация не покрываются",
        "exclusion",
        "WEAR",
        None,
        None,
        "П. 3.6",
    ),
    (
        "rule-010",
        "EXCLUSION-10",
        "Программные сбои и вирусы не покрываются",
        "exclusion",
        "SOFTWARE",
        None,
        None,
        "П. 3.7",
    ),
    (
        "rule-011",
        "EXCLUSION-11",
        "Повреждение по причине небрежного обращения не покрывается",
        "exclusion",
        "NEGLIGENCE",
        None,
        None,
        "П. 3.8",
    ),
    (
        "rule-012",
        "EXCLUSION-12",
        "Умышленное повреждение застрахованным лицом не покрывается",
        "exclusion",
        "INTENT",
        None,
        None,
        "П. 3.9",
    ),
    # Общие лимиты
    (
        "rule-013",
        "LIMIT-1",
        "Сумма выплаты не превышает страховую сумму, указанную в полисе",
        "limit",
        None,
        None,
        None,
        "",
    ),
    (
        "rule-014",
        "EXCLUSION-0",
        "События до начала срока страхования не покрываются",
        "exclusion",
        None,
        None,
        None,
        "EXCLUSION-0",
    ),
]

PRODUCTS_SEED = [
    {
        "id": "prod-001",
        "name": "Смартфон Aurora X5",
        "category": "smartphones",
        "description": (
            "Флагманский смартфон с экраном 6,7 дюйма AMOLED 120 Гц, "
            "влагозащитой IP68 и тройной камерой 50 Мп."
        ),
        "price": 89990,
        "manufacturer": "Aurora",
        "model": "X5",
        "warranty_months": 12,
        "image_url": "/static/products/aurora-x5.png",
        "attributes": {
            "storage_gb": 256,
            "ram_gb": 12,
            "screen_size_inches": 6.7,
            "water_resistance": "IP68",
            "battery_mah": 5000,
        },
        "risk_factors": [
            "FALL",
            "LIQUID",
            "MECHANICAL",
            "THEFT_HOME",
            "THEFT_STREET",
            "LOSS",
            "NEGLIGENCE",
            "INTENT",
        ],
    },
    {
        "id": "prod-002",
        "name": "Ноутбук Vector Pro 14",
        "category": "laptops",
        "description": (
            "Ультрабук 14 дюймов 2.8K, процессор 10-ядерный, SSD 1 ТБ, масса "
            "1,2 кг, металлический корпус."
        ),
        "price": 129990,
        "manufacturer": "Vector",
        "model": "Pro 14",
        "warranty_months": 24,
        "image_url": "/static/products/vector-pro-14.png",
        "attributes": {
            "storage_gb": 1024,
            "ram_gb": 16,
            "screen_size_inches": 14.0,
            "weight_kg": 1.2,
            "cpu_cores": 10,
        },
        "risk_factors": [
            "FALL",
            "LIQUID",
            "MECHANICAL",
            "THEFT_HOME",
            "FIRE",
            "POWER_SURGE",
            "WEAR",
            "SOFTWARE",
            "NEGLIGENCE",
        ],
    },
    {
        "id": "prod-003",
        "name": "Планшет Orbit Tab S",
        "category": "tablets",
        "description": (
            "Планшет 11 дюймов с стилусом и клавиатурой в комплекте, 256 ГБ, "
            "подходит для учёбы и рисования."
        ),
        "price": 54990,
        "manufacturer": "Orbit",
        "model": "Tab S",
        "warranty_months": 12,
        "image_url": "/static/products/orbit-tab-s.png",
        "attributes": {
            "storage_gb": 256,
            "ram_gb": 8,
            "screen_size_inches": 11.0,
            "stylus_included": True,
        },
        "risk_factors": [
            "FALL",
            "LIQUID",
            "MECHANICAL",
            "THEFT_STREET",
            "LOSS",
        ],
    },
    {
        "id": "prod-004",
        "name": "Наушники Pulse Air",
        "category": "audio",
        "description": (
            "Полностью беспроводные наушники с активным шумоподавлением, 36 "
            "часов автономности, кейс с беспроводной зарядкой."
        ),
        "price": 19990,
        "manufacturer": "Pulse",
        "model": "Air",
        "warranty_months": 12,
        "image_url": "/static/products/pulse-air.png",
        "attributes": {
            "battery_hours": 36,
            "noise_cancelling": True,
            "bluetooth_version": "5.3",
            "water_resistance": "IPX4",
        },
        "risk_factors": ["FALL", "LIQUID", "THEFT_STREET", "LOSS", "WEAR"],
    },
    {
        "id": "prod-005",
        "name": "Смарт-часы Krona Fit 2",
        "category": "accessories",
        "description": (
            "Смарт-часы с GPS, пульсометром и мониторингом сна, защита 5 ATM, "
            "автономность до 14 дней."
        ),
        "price": 24990,
        "manufacturer": "Krona",
        "model": "Fit 2",
        "warranty_months": 12,
        "image_url": "/static/products/krona-fit-2.png",
        "attributes": {
            "battery_days": 14,
            "water_resistance": "5 ATM",
            "gps": True,
            "screen_size_inches": 1.4,
        },
        "risk_factors": ["FALL", "LIQUID", "MECHANICAL", "LOSS", "WEAR"],
    },
    {
        "id": "prod-006",
        "name": "Монитор Delta 27 IPS 165 Гц",
        "category": "accessories",
        "description": (
            "Игровой монитор 27 дюймов IPS, разрешение 2560×1440, 165 Гц, "
            "поддержка HDR400."
        ),
        "price": 27990,
        "manufacturer": "Delta",
        "model": "27 IPS 165",
        "warranty_months": 36,
        "image_url": "/static/products/delta-27.png",
        "attributes": {
            "screen_size_inches": 27.0,
            "resolution": "2560x1440",
            "refresh_rate_hz": 165,
            "panel": "IPS",
        },
        "risk_factors": ["FALL", "MECHANICAL", "FIRE", "POWER_SURGE"],
    },
    {
        "id": "prod-007",
        "name": "Источник бесперебойного питания VoltSafe 1000VA",
        "category": "accessories",
        "description": (
            "ИБП линейно-интерактивный 1000 ВА / 600 Вт, 4 розетки Schuko, "
            "защита от скачков напряжения."
        ),
        "price": 12990,
        "manufacturer": "VoltSafe",
        "model": "1000VA",
        "warranty_months": 24,
        "image_url": "/static/products/voltsafe-1000.png",
        "attributes": {
            "capacity_va": 1000,
            "power_w": 600,
            "outlets": 4,
            "avr": True,
        },
        "risk_factors": ["MECHANICAL", "FIRE", "POWER_SURGE", "WEAR"],
    },
    {
        "id": "prod-008",
        "name": "Камера моментальной печати Snapio Mini",
        "category": "accessories",
        "description": (
            "Компактная камера моментальной печати с автофокусом и печатью "
            "фото 54×86 мм за 90 секунд."
        ),
        "price": 14990,
        "manufacturer": "Snapio",
        "model": "Mini",
        "warranty_months": 12,
        "image_url": "/static/products/snapio-mini.png",
        "attributes": {
            "film_format": "54x86",
            "print_seconds": 90,
            "autofocus": True,
            "weight_g": 450,
        },
        "risk_factors": ["FALL", "MECHANICAL", "THEFT_STREET", "LOSS", "WEAR"],
    },
    {
        "id": "prod-009",
        "name": "Робот-пылесос Cleanbot V3",
        "category": "accessories",
        "description": (
            "Робот-пылесос с лидаром, самоочисткой, управлением через "
            "приложение и работой до 180 минут."
        ),
        "price": 42990,
        "manufacturer": "Cleanbot",
        "model": "V3",
        "warranty_months": 24,
        "image_url": "/static/products/cleanbot-v3.png",
        "attributes": {
            "suction_pa": 5500,
            "runtime_minutes": 180,
            "lidar": True,
            "self_emptying": True,
        },
        "risk_factors": [
            "FALL",
            "LIQUID",
            "MECHANICAL",
            "FIRE",
            "WEAR",
            "NEGLIGENCE",
        ],
    },
    {
        "id": "prod-010",
        "name": "Клавиатура Keysmith 75",
        "category": "accessories",
        "description": (
            "Механическая клавиатура 75%, горячая замена переключателей, RGB, "
            "алюминиевый корпус."
        ),
        "price": 8990,
        "manufacturer": "Keysmith",
        "model": "75",
        "warranty_months": 12,
        "image_url": "/static/products/keysmith-75.png",
        "attributes": {
            "layout": "75%",
            "hot_swappable": True,
            "rgb": True,
            "connection": ["usb-c", "bluetooth"],
        },
        "risk_factors": ["LIQUID", "MECHANICAL", "WEAR", "NEGLIGENCE"],
    },
]


def risk_factors_json(codes: list[str]) -> list[dict]:
    return [{"code": c, "description": RISK_CATALOG[c]} for c in codes]


def seed(session: Session, settings: Settings) -> None:
    """Идемпотентное наполнение: пропускает уже существующие записи."""
    if (
        session.scalar(
            select(InsuranceProduct).where(InsuranceProduct.id == INSURANCE_PRODUCT_ID)
        )
        is None
    ):
        session.add(
            InsuranceProduct(
                id=INSURANCE_PRODUCT_ID,
                name="Защита техники",
                description=(
                    "Покрытие случайных повреждений, пожара, скачков "
                    "напряжения и кражи из места хранения"
                ),
                applicable_categories=[
                    "smartphones",
                    "laptops",
                    "tablets",
                    "audio",
                    "accessories",
                ],
                premium_rule="PERCENT_OF_PRODUCT_PRICE",
                premium_percent=settings.premium_percent,
                coverage_amount=50000,
                coverage_period_days=365,
                terms_version=TERMS_VERSION,
                is_active=True,
            )
        )

    for (
        rid,
        clause_id,
        text,
        rtype,
        risk,
        pct,
        max_pay,
        citation,
    ) in COVERAGE_RULES_SEED:
        if session.scalar(select(CoverageRule).where(CoverageRule.id == rid)) is None:
            session.add(
                CoverageRule(
                    id=rid,
                    insurance_product_id=INSURANCE_PRODUCT_ID,
                    clause_id=clause_id,
                    clause_text=text,
                    rule_type=rtype,
                    risk_code=risk,
                    payout_percent=pct,
                    max_payout=max_pay,
                    citation=citation,
                    terms_version=TERMS_VERSION,
                )
            )

    for data in PRODUCTS_SEED:
        if session.scalar(select(Product).where(Product.id == data["id"])) is None:
            session.add(
                Product(
                    currency="RUB",
                    is_active=True,
                    attributes=data["attributes"],
                    risk_factors=risk_factors_json(data["risk_factors"]),
                    **{
                        k: v
                        for k, v in data.items()
                        if k not in ("attributes", "risk_factors")
                    },
                )
            )

    session.commit()
