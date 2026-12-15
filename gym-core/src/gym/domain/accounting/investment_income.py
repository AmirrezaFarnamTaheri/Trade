"""Declared PAPER investment distributions with exact record-date entitlements."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from ..instruments.quanta import AssetScaleSpec
from ..model import iso, parse_ts

PREFIX = "investment-income:"
LEGACY_SCHEMA = "investment-income/1"
OWNERSHIP_SCHEMA = "investment-income/2"
KINDS = frozenset({"EQUITY_DIVIDEND", "ETF_DISTRIBUTION", "BOND_COUPON", "DEFI_REWARD", "TOKENIZED_DISTRIBUTION"})
_IDS = ("distribution_id", "kind", "terms_ref", "rights_ref")
_SCALES = ("security", "cash")
_INTS = ("units_quanta", "rate_numerator", "rate_denominator", "fee_quanta")
_TIMES = ("record_at", "known_at", "due_at")


def _identity(value):
    if type(value) is not str or not value or len(value) > 128 or value.strip() != value:
        raise ValueError("bounded income identity required")


def _time(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone-aware income observation required")
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class IncomeTerms:
    distribution_id: str
    kind: str
    security: AssetScaleSpec
    cash: AssetScaleSpec
    units_quanta: int
    rate_numerator: int
    rate_denominator: int
    fee_quanta: int
    record_at: datetime
    known_at: datetime
    due_at: datetime
    terms_ref: str
    rights_ref: str

    def __post_init__(self):
        for name in _IDS:
            _identity(getattr(self, name))
        if self.kind not in KINDS or ":" in self.distribution_id:
            raise ValueError("unsupported distribution type or identity")
        if (any(type(scale) is not AssetScaleSpec or scale.atomic_exponent > 18 for scale in (self.security, self.cash))
                or self.security.asset == self.cash.asset):
            raise ValueError("distribution requires distinct security and cash denominations")
        for name in _INTS:
            value = getattr(self, name)
            if type(value) is not int or not (0 if name == "fee_quanta" else 1) <= value <= 10**30:
                raise ValueError("distribution requires bounded exact integer quanta")
        for name in _TIMES:
            object.__setattr__(self, name, _time(getattr(self, name)))
        if not self.known_at <= self.record_at < self.due_at or not 0 < self.net_quanta <= self.gross_quanta <= 10**30:
            raise ValueError("invalid distribution chronology or net entitlement")

    @property
    def gross_quanta(self):
        return (self.units_quanta * self.rate_numerator * 10**self.cash.atomic_exponent
                // (self.rate_denominator * 10**self.security.atomic_exponent))

    @property
    def net_quanta(self):
        return self.gross_quanta - self.fee_quanta

    def body(self):
        return {**{key: getattr(self, key) for key in _IDS},
                **{key: str(getattr(self, key)) for key in _INTS},
                **{key: iso(getattr(self, key)) for key in _TIMES},
                **{key: [getattr(self, key).asset, getattr(self, key).atomic_exponent] for key in _SCALES}}

    @classmethod
    def from_body(cls, body):
        if type(body) is not dict or set(body) != set(_IDS + _INTS + _TIMES + _SCALES):
            raise ValueError("invalid income terms fields")
        result = cls(**{key: body[key] for key in _IDS}, **{key: int(body[key]) for key in _INTS},
                     **{key: parse_ts(body[key]) for key in _TIMES},
                     **{key: AssetScaleSpec(*body[key]) for key in _SCALES})
        if result.body() != body:
            raise ValueError("noncanonical income terms")
        return result


class IncomePhase(StrEnum):
    ACCRUE = "INVESTMENT_INCOME_ACCRUE"
    PAY = "INVESTMENT_INCOME_PAY"
    WRITE_OFF = "INVESTMENT_INCOME_WRITE_OFF"


@dataclass(frozen=True, slots=True)
class IncomeEvent:
    phase: IncomePhase
    terms: IncomeTerms
    evidence_ref: str
    known_at: datetime
    schema: str = OWNERSHIP_SCHEMA

    def __post_init__(self):
        if type(self.schema) is not str or self.schema not in (LEGACY_SCHEMA, OWNERSHIP_SCHEMA):
            raise ValueError("unsupported investment income event schema")
        if type(self.phase) is not IncomePhase or type(self.terms) is not IncomeTerms:
            raise ValueError("typed income phase and terms required")
        _identity(self.evidence_ref)
        object.__setattr__(self, "known_at", _time(self.known_at))
        minimum = self.terms.known_at if self.phase == IncomePhase.ACCRUE else self.terms.due_at
        if self.known_at < minimum:
            raise ValueError("income evidence precedes its applicable clock")

    @property
    def clearing_key(self):
        return PREFIX + self.terms.distribution_id

    @property
    def key(self):
        return self.clearing_key + (":accrue" if self.phase == IncomePhase.ACCRUE else ":close")

    def body(self):
        return {"schema": self.schema, "phase": self.phase.value, "terms": self.terms.body(),
                "evidence_ref": self.evidence_ref, "known_at": iso(self.known_at)}

    @classmethod
    def from_body(cls, body):
        if (type(body) is not dict or set(body) != {"schema", "phase", "terms", "evidence_ref", "known_at"}
                or body["schema"] not in (LEGACY_SCHEMA, OWNERSHIP_SCHEMA)):
            raise ValueError("invalid investment income event")
        result = cls(IncomePhase(body["phase"]), IncomeTerms.from_body(body["terms"]), body["evidence_ref"],
                     parse_ts(body["known_at"]), schema=body["schema"])
        if result.body() != body:
            raise ValueError("noncanonical investment income event")
        return result
