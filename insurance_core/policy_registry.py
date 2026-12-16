# -*- coding: utf-8 -*-
"""Реестр полисов: создание, хранение и чтение условий (SQLite).

Реестр — граница между сервисом полисов Backend-1 и claims-контуром:
  * при создании полиса сохраняется снимок CoverageRule (terms_version),
    поэтому последующие изменения базы правил не меняют условия полиса;
  * из записи собирается PolicySnapshot для калькулятора;
  * заявления и решения по ним сохраняются в claims.

Деньги в реестре — целые рубли (data-model.md); расчёт выплаты — Decimal
в insurance_core.payout_calculator.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator, Literal

from pydantic import BaseModel, Field, model_validator

from . import config
from .coverage_rules import CoverageRule, event_rules_from_coverage_rules
from .models import EventClaim, EventRule, FranchiseSpec, PayoutResult, PolicySnapshot, Step, WearSpec
from .payout_calculator import amount_to_rub
from .risk_codes import RISK_CODES, canonical_risk_code

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "claims.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS policies (
    id TEXT PRIMARY KEY,
    policy_number TEXT,
    order_id TEXT NOT NULL,
    insurance_product_id TEXT NOT NULL,
    status TEXT NOT NULL,
    premium INTEGER NOT NULL,
    coverage_amount INTEGER NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    insured_item_price INTEGER NOT NULL,
    purchased_at TEXT NOT NULL,
    franchise_type TEXT NOT NULL,
    franchise_value TEXT NOT NULL,
    wear_rate_per_month TEXT NOT NULL,
    wear_min_residual TEXT NOT NULL,
    external_operation_id TEXT,
    document_path TEXT,
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    issued_at TEXT
);

CREATE TABLE IF NOT EXISTS policy_terms (
    policy_id TEXT NOT NULL REFERENCES policies(id) ON DELETE CASCADE,
    clause_id TEXT NOT NULL,
    clause_text TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    risk_code TEXT,
    payout_percent INTEGER,
    max_payout INTEGER,
    citation TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    PRIMARY KEY (policy_id, clause_id)
);

CREATE TABLE IF NOT EXISTS claims (
    id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(id),
    risk_code TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    damage_amount TEXT NOT NULL,
    description TEXT,
    verdict TEXT NOT NULL,
    amount TEXT NOT NULL,
    reason_code TEXT,
    clause_code TEXT,
    clause_id TEXT,
    citation TEXT,
    clause_text TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    breakdown_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_claims_policy ON claims(policy_id, created_at);
CREATE INDEX IF NOT EXISTS idx_terms_policy ON policy_terms(policy_id);
"""


class RegistryError(Exception):
    """Доменная ошибка реестра; API маппит её в HTTP-код."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


# ---------------------------------------------------------------------------
# Входные/выходные модели
# ---------------------------------------------------------------------------

class PolicyCreate(BaseModel):
    """Создание полиса с неизменяемым снимком условий."""

    id: str = Field(min_length=1)
    policy_number: str | None = None
    order_id: str = Field(min_length=1)
    insurance_product_id: str = Field(min_length=1)
    status: Literal["issuing", "issued", "failed"] = "issued"
    premium: int = Field(ge=0)
    coverage_amount: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    terms_version: str = Field(min_length=1)
    insured_item_price: int = Field(gt=0)
    purchased_at: date
    franchise: FranchiseSpec = Field(
        default_factory=lambda: FranchiseSpec(**config.DEFAULT_FRANCHISE)
    )
    wear: WearSpec = Field(default_factory=lambda: WearSpec(**config.DEFAULT_WEAR))
    terms: list[CoverageRule] = Field(min_length=1)
    external_operation_id: str | None = None
    document_path: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def _check_period(self):
        try:
            if self.ends_at <= self.starts_at:
                raise ValueError("ends_at must be after starts_at")
        except TypeError as exc:
            raise ValueError("starts_at и ends_at должны иметь одинаковую таймзону") from exc
        return self


class PolicyOut(BaseModel):
    id: str
    policy_number: str | None
    order_id: str
    insurance_product_id: str
    status: Literal["issuing", "issued", "failed"]
    premium: int
    coverage_amount: int
    starts_at: datetime
    ends_at: datetime
    terms_version: str
    insured_item_price: int
    purchased_at: date
    franchise: FranchiseSpec
    wear: WearSpec
    external_operation_id: str | None = None
    document_path: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    issued_at: datetime | None = None
    terms_count: int = 0


class PolicyConditions(BaseModel):
    policy_id: str
    terms_version: str
    terms: list[CoverageRule]


class ClaimCreate(BaseModel):
    policy_id: str = Field(min_length=1)
    risk_code: str = Field(min_length=1)
    occurred_at: datetime
    damage_amount: Decimal = Field(ge=0)
    description: str | None = None


class ClaimOut(BaseModel):
    id: str
    policy_id: str
    risk_code: str
    occurred_at: datetime
    damage_amount: Decimal
    description: str | None = None
    verdict: Literal["payout", "denial"]
    amount: Decimal
    amount_rub: int
    reason_code: str | None = None
    clause_code: str = ""
    clause_id: str = ""
    citation: str = ""
    clause_text: str
    terms_version: str
    breakdown: list[Step] = Field(default_factory=list)
    created_at: datetime


class ClaimList(BaseModel):
    policy_id: str
    items: list[ClaimOut]
    total: int


# ---------------------------------------------------------------------------
# Реестр
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PolicyRegistry:
    """SQLite-реестр полисов и заявлений."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path) if str(db_path) != ":memory:" else db_path
        self._memory_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            # Одно соединение на реестр: иначе каждая новая :memory:-база пуста.
            self._memory_conn = sqlite3.connect(":memory:")
            self._memory_conn.row_factory = sqlite3.Row
            self._memory_conn.execute("PRAGMA foreign_keys = ON")
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._memory_conn is not None:
            with self._memory_conn:
                yield self._memory_conn
            return
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # -- создание и чтение полиса -----------------------------------------

    def _validate_terms(self, data: PolicyCreate) -> None:
        seen: set[str] = set()
        for term in data.terms:
            if term.clause_id in seen:
                raise RegistryError(
                    "INVALID_TERMS",
                    f"Дублирующийся clause_id: {term.clause_id}",
                )
            seen.add(term.clause_id)
            if term.terms_version != data.terms_version:
                raise RegistryError(
                    "INVALID_TERMS",
                    f"{term.clause_id}: terms_version {term.terms_version!r} "
                    f"не совпадает с полисом {data.terms_version!r}",
                )
            if term.risk_code:
                code = canonical_risk_code(term.risk_code)
                if code not in RISK_CODES:
                    raise RegistryError(
                        "INVALID_TERMS",
                        f"{term.clause_id}: неизвестный risk_code {term.risk_code!r}",
                    )
        try:
            rules = event_rules_from_coverage_rules(data.terms)
        except ValueError as exc:
            raise RegistryError("INVALID_TERMS", str(exc)) from exc
        if not rules:
            raise RegistryError(
                "INVALID_TERMS",
                "В условиях полиса нет ни одного правила покрытия/исключения",
            )

    def create_policy(self, data: PolicyCreate) -> PolicyOut:
        self._validate_terms(data)
        now = _now()
        with self._connection() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO policies (
                        id, policy_number, order_id, insurance_product_id, status,
                        premium, coverage_amount, starts_at, ends_at, terms_version,
                        insured_item_price, purchased_at, franchise_type, franchise_value,
                        wear_rate_per_month, wear_min_residual, external_operation_id,
                        document_path, error_code, error_message, created_at, issued_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data.id, data.policy_number, data.order_id,
                        data.insurance_product_id, data.status, data.premium,
                        data.coverage_amount, data.starts_at.isoformat(),
                        data.ends_at.isoformat(), data.terms_version,
                        data.insured_item_price, data.purchased_at.isoformat(),
                        data.franchise.type, str(data.franchise.value),
                        str(data.wear.rate_per_month), str(data.wear.min_residual),
                        data.external_operation_id, data.document_path,
                        data.error_code, data.error_message, now,
                        now if data.status == "issued" else None,
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO policy_terms (
                        policy_id, clause_id, clause_text, rule_type, risk_code,
                        payout_percent, max_payout, citation, terms_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            data.id, term.clause_id, term.clause_text, term.rule_type,
                            canonical_risk_code(term.risk_code) if term.risk_code else None,
                            term.payout_percent, term.max_payout, term.citation,
                            term.terms_version,
                        )
                        for term in data.terms
                    ],
                )
            except sqlite3.IntegrityError as exc:
                raise RegistryError(
                    "POLICY_ALREADY_EXISTS",
                    f"Полис {data.id} уже существует",
                ) from exc
        policy = self.get_policy(data.id)
        assert policy is not None
        return policy

    def _policy_from_row(self, row: sqlite3.Row) -> PolicyOut:
        return PolicyOut(
            id=row["id"],
            policy_number=row["policy_number"],
            order_id=row["order_id"],
            insurance_product_id=row["insurance_product_id"],
            status=row["status"],
            premium=row["premium"],
            coverage_amount=row["coverage_amount"],
            starts_at=datetime.fromisoformat(row["starts_at"]),
            ends_at=datetime.fromisoformat(row["ends_at"]),
            terms_version=row["terms_version"],
            insured_item_price=row["insured_item_price"],
            purchased_at=date.fromisoformat(row["purchased_at"]),
            franchise=FranchiseSpec(type=row["franchise_type"], value=Decimal(row["franchise_value"])),
            wear=WearSpec(
                rate_per_month=Decimal(row["wear_rate_per_month"]),
                min_residual=Decimal(row["wear_min_residual"]),
            ),
            external_operation_id=row["external_operation_id"],
            document_path=row["document_path"],
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            issued_at=datetime.fromisoformat(row["issued_at"]) if row["issued_at"] else None,
            terms_count=row["terms_count"],
        )

    def get_policy(self, policy_id: str) -> PolicyOut | None:
        with self._connection() as conn:
            row = conn.execute(
                """
                SELECT p.*, (SELECT COUNT(*) FROM policy_terms t WHERE t.policy_id = p.id) AS terms_count
                FROM policies p WHERE p.id = ?
                """,
                (policy_id,),
            ).fetchone()
        return self._policy_from_row(row) if row else None

    def get_conditions(self, policy_id: str) -> PolicyConditions | None:
        with self._connection() as conn:
            policy = conn.execute(
                "SELECT terms_version FROM policies WHERE id = ?", (policy_id,)
            ).fetchone()
            if policy is None:
                return None
            rows = conn.execute(
                """
                SELECT clause_id, clause_text, rule_type, risk_code, payout_percent,
                       max_payout, citation, terms_version
                FROM policy_terms WHERE policy_id = ? ORDER BY clause_id
                """,
                (policy_id,),
            ).fetchall()
        return PolicyConditions(
            policy_id=policy_id,
            terms_version=policy["terms_version"],
            terms=[CoverageRule(**dict(row)) for row in rows],
        )

    def get_event_rules(self, policy_id: str) -> dict[str, EventRule] | None:
        conditions = self.get_conditions(policy_id)
        if conditions is None:
            return None
        return event_rules_from_coverage_rules(conditions.terms)

    def get_policy_snapshot(self, policy_id: str) -> PolicySnapshot | None:
        policy = self.get_policy(policy_id)
        if policy is None:
            return None
        return PolicySnapshot(
            policy_id=policy.id,
            item_price=Decimal(policy.insured_item_price),
            sum_insured=Decimal(policy.coverage_amount),
            purchase_date=policy.purchased_at,
            coverage_start=policy.starts_at.date(),
            coverage_end=policy.ends_at.date(),
            terms_version=policy.terms_version,
            franchise=policy.franchise,
            wear=policy.wear,
        )

    # -- заявления ---------------------------------------------------------

    def _claim_from_row(self, row: sqlite3.Row) -> ClaimOut:
        amount = Decimal(row["amount"])
        return ClaimOut(
            id=row["id"],
            policy_id=row["policy_id"],
            risk_code=row["risk_code"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
            damage_amount=Decimal(row["damage_amount"]),
            description=row["description"],
            verdict=row["verdict"],
            amount=amount,
            amount_rub=amount_to_rub(amount),
            reason_code=row["reason_code"],
            clause_code=row["clause_code"] or "",
            clause_id=row["clause_id"] or "",
            citation=row["citation"] or "",
            clause_text=row["clause_text"],
            terms_version=row["terms_version"],
            breakdown=[Step(**item) for item in json.loads(row["breakdown_json"])],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def save_claim(
        self,
        policy_id: str,
        event: EventClaim,
        result: PayoutResult,
        *,
        occurred_at: datetime,
        description: str | None = None,
    ) -> ClaimOut:
        if result.error is not None or result.verdict is None:
            raise RegistryError(
                "INVALID_CLAIM",
                f"Нельзя сохранить нерассчитанное заявление: {result.error}",
            )
        claim_id = f"claim-{uuid.uuid4().hex[:12]}"
        now = _now()
        breakdown_json = json.dumps(
            [step.model_dump(mode="json") for step in result.breakdown],
            ensure_ascii=False,
        )
        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO claims (
                    id, policy_id, risk_code, occurred_at, damage_amount, description,
                    verdict, amount, reason_code, clause_code, clause_id, citation,
                    clause_text, terms_version, breakdown_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id, policy_id, canonical_risk_code(event.event_code),
                    occurred_at.isoformat(), str(event.damage_amount), description,
                    result.verdict, str(result.amount), result.reason_code,
                    result.clause_code, result.clause_id, result.citation,
                    result.clause_text, result.terms_version, breakdown_json, now,
                ),
            )
        claim = self.get_claim(claim_id)
        assert claim is not None
        return claim

    def get_claim(self, claim_id: str) -> ClaimOut | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
        return self._claim_from_row(row) if row else None

    def update_claim(
        self,
        claim_id: str,
        *,
        verdict: str,
        amount: Decimal,
        reason_code: str | None = None,
        clause_code: str = "",
        clause_id: str = "",
        citation: str = "",
        clause_text: str = "",
        breakdown: list[Step] | None = None,
    ) -> ClaimOut:
        """Пересчитывает сохранённые поля заявления (оспаривание/повтор).

        Используется сервисом Claim Coaching: повторное заявление по новому
        risk_code заново считает вердикт и сумму и сохраняет их в реестре.
        """
        breakdown_json = json.dumps(
            [step.model_dump(mode="json") for step in (breakdown or [])],
            ensure_ascii=False,
        )
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE claims
                SET verdict = ?, amount = ?, reason_code = ?, clause_code = ?,
                    clause_id = ?, citation = ?, clause_text = ?, breakdown_json = ?
                WHERE id = ?
                """,
                (
                    verdict,
                    str(amount),
                    reason_code,
                    clause_code,
                    clause_id,
                    citation,
                    clause_text,
                    breakdown_json,
                    claim_id,
                ),
            )
            if cursor.rowcount == 0:
                raise RegistryError(
                    "CLAIM_NOT_FOUND", f"Заявление {claim_id} не найдено"
                )
        claim = self.get_claim(claim_id)
        assert claim is not None
        return claim

    def list_claims(self, policy_id: str) -> list[ClaimOut]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM claims WHERE policy_id = ? ORDER BY created_at DESC, id DESC",
                (policy_id,),
            ).fetchall()
        return [self._claim_from_row(row) for row in rows]
