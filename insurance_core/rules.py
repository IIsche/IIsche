# -*- coding: utf-8 -*-
"""Загрузчик базы правил: xlsx -> EventRule и коммитимый JSON-экспорт.

Источник: docs/rule_base.xlsx, лист «Лист1». Колонки:
№ | Код события | Название события | Покрывается? | Цитата из правил |
Процент выплаты | Максимальная сумма (руб.)

Коды событий приводятся к утверждённым risk_code (docs/data-model.md).
Числа конвертируются через Decimal(str(value)), без float.
"""

import json
import re
from decimal import Decimal
from pathlib import Path

from . import config
from .models import EventRule
from .risk_codes import canonical_risk_code, clause_for

MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent
DEFAULT_XLSX_PATH = PROJECT_ROOT / "docs" / "rule_base.xlsx"
DEFAULT_EXPORT_PATH = MODULE_DIR / "rules_export.json"

_CLAUSE_RE = re.compile(r"П\.\s*(\d+(?:\.\d+)*)\s*:")


def _parse_clause(text: str) -> str:
    m = _CLAUSE_RE.search(text)
    return m.group(1) if m else ""


def _rule_from_row(row) -> EventRule | None:
    raw_code = row[1]
    if raw_code is None or not str(raw_code).strip():
        return None
    code = canonical_risk_code(str(raw_code))
    clause_code = _parse_clause(str(row[4]))
    clause_id, citation = clause_for(code)
    return EventRule(
        code=code,
        name=str(row[2]).strip(),
        covered=str(row[3]).strip().lower() == "да",
        payout_ratio=Decimal(str(row[5])),
        max_amount=Decimal(str(row[6])),
        clause_code=clause_code,
        clause_id=clause_id,
        citation=citation or (f"П. {clause_code}" if clause_code else ""),
        clause_text=str(row[4]).strip(),
        terms_version=config.DEFAULT_TERMS_VERSION,
    )


def load_rules_from_xlsx(
    path: str | Path = DEFAULT_XLSX_PATH,
) -> dict[str, EventRule]:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True)
    ws = wb.worksheets[0]
    rules: dict[str, EventRule] = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        rule = _rule_from_row(row)
        if rule is not None:
            rules[rule.code] = rule
    return rules


def export_rules(
    xlsx_path: str | Path = DEFAULT_XLSX_PATH,
    json_path: str | Path = DEFAULT_EXPORT_PATH,
) -> Path:
    rules = load_rules_from_xlsx(xlsx_path)
    payload = [
        {
            "code": r.code,
            "name": r.name,
            "covered": r.covered,
            "payout_ratio": str(r.payout_ratio),
            "max_amount": str(r.max_amount),
            "clause_code": r.clause_code,
            "clause_id": r.clause_id,
            "citation": r.citation,
            "clause_text": r.clause_text,
            "terms_version": r.terms_version,
        }
        for r in rules.values()
    ]
    out = Path(json_path)
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return out


def load_rules_from_json(
    path: str | Path = DEFAULT_EXPORT_PATH,
) -> dict[str, EventRule]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    rules: dict[str, EventRule] = {}
    for item in payload:
        rule = EventRule(**item)
        rules[rule.code] = rule
    return rules


def load_rules() -> dict[str, EventRule]:
    """Правила для расчёта: коммитимый экспорт (воспроизводимость тестов)."""
    return load_rules_from_json()
