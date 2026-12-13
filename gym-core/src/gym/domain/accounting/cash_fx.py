"""Finite cash FX quotes and modeled settlement phases, independent of persistence."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum

from ..instruments.quanta import AssetScaleSpec
from ..model import iso, parse_ts

CASH_FX_PREFIX = "cash-fx:"
_INTEGER_FIELDS = ("source_quanta", "source_fee_quanta", "rate_numerator", "rate_denominator",
                   "destination_fee_quanta", "max_source_quanta")
_TIME_FIELDS = ("quote_observed_at", "quote_known_at", "quote_expires_at", "send_at", "arrive_at",
                "rights_expires_at")
_SCALE_FIELDS = ("source_scale", "destination_scale")
_IDENTITY_FIELDS = ("conversion_id", "quote_evidence_ref", "rights_evidence_ref")


def gross_destination_quanta(quote):
    numerator = quote.source_quanta * quote.rate_numerator * 10**quote.destination_scale.atomic_exponent
    denominator = quote.rate_denominator * 10**quote.source_scale.atomic_exponent
    return numerator // denominator


@dataclass(frozen=True, slots=True)
class CashFXTerms:
    """One finite, declared quote, with destination units per source unit.

    This is a simulated contract, not authenticated provider data or a grant of
    financial authority. Execution and settlement are separate journal events.
    """

    conversion_id: str
    source_scale: AssetScaleSpec
    destination_scale: AssetScaleSpec
    source_quanta: int
    source_fee_quanta: int
    rate_numerator: int
    rate_denominator: int
    destination_fee_quanta: int
    max_source_quanta: int
    quote_observed_at: datetime
    quote_known_at: datetime
    quote_expires_at: datetime
    send_at: datetime
    arrive_at: datetime
    rights_expires_at: datetime
    quote_evidence_ref: str
    rights_evidence_ref: str

    def __post_init__(self):
        for name in _IDENTITY_FIELDS:
            value = getattr(self, name)
            if type(value) is not str or not value.strip() or len(value) > 256 or value.strip() != value:
                raise ValueError(f"bounded {name} required")
        if (any(type(scale) is not AssetScaleSpec or scale.atomic_exponent > 18
                       for scale in (self.source_scale, self.destination_scale))
                or self.source_scale.asset == self.destination_scale.asset):
            raise ValueError("FX requires a bounded conversion identity and distinct bounded denominations")
        for name in _INTEGER_FIELDS:
            value = getattr(self, name)
            minimum = 0 if name in ("source_fee_quanta", "destination_fee_quanta") else 1
            if type(value) is not int or not minimum <= value <= 10**30:
                raise ValueError("FX quote requires bounded exact integer quanta")
        for name in _TIME_FIELDS:
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.utcoffset() is None:
                raise ValueError("timezone-aware FX time required")
            object.__setattr__(self, name, value.astimezone(UTC))
        if not self.quote_observed_at <= self.quote_known_at < self.quote_expires_at:
            raise ValueError("FX quote observation, availability and expiry are inconsistent")
        if self.arrive_at <= self.send_at:
            raise ValueError("FX settlement must follow departure")
        if not 0 < self.destination_credit_quanta <= 10**30:
            raise ValueError("FX destination proceeds after fees must be positive and bounded")

    @property
    def gross_destination_quanta(self):
        return gross_destination_quanta(self)

    @property
    def destination_credit_quanta(self):
        return self.gross_destination_quanta - self.destination_fee_quanta

    @property
    def source_debit_quanta(self):
        return self.source_quanta + self.source_fee_quanta

    def size_for_credit(self, target_credit_quanta, *, available_source_quanta, at):
        """Find the minimum source integer quantity for an exact finite quote target.

        Fixed fees and destination rounding are part of the native contract.
        This does not discover quotes or authorize their later execution.
        """
        if (type(target_credit_quanta) is not int or not 1 <= target_credit_quanta <= 10**30
                or type(available_source_quanta) is not int or not 0 <= available_source_quanta <= 10**31):
            raise ValueError("FX sizing requires bounded exact integer target and available source quanta")
        numerator = (target_credit_quanta + self.destination_fee_quanta) * self.rate_denominator * 10**self.source_scale.atomic_exponent
        denominator = self.rate_numerator * 10**self.destination_scale.atomic_exponent
        minimum = -(-numerator // denominator)
        if minimum > min(self.max_source_quanta, available_source_quanta - self.source_fee_quanta):
            raise ValueError("FX sizing exceeds finite quote capacity or available cash including fees")
        sized = replace(self, source_quanta=minimum)
        sized.validate_execution(at)
        return sized

    def size_within_cash_gaps(self, max_source_debit_quanta, max_destination_credit_quanta, *, available_source_quanta, at):
        """Maximize covered destination quanta without overshooting either cash gap."""
        if any(type(value) is not int or not 0 <= value <= 10**31 for value in (
                max_source_debit_quanta, max_destination_credit_quanta, available_source_quanta)):
            raise ValueError("FX cash gaps require bounded exact nonnegative quanta")
        self.validate_execution(at)
        debit = min(max_source_debit_quanta, available_source_quanta)
        target = min(max_destination_credit_quanta, 10**30)
        numerator = self.rate_numerator * 10**self.destination_scale.atomic_exponent
        denominator = self.rate_denominator * 10**self.source_scale.atomic_exponent
        # floor(q * numerator / denominator) must not exceed the gross ceiling.
        ceiling = ((target + self.destination_fee_quanta + 1) * denominator - 1) // numerator
        capacity = min(self.max_source_quanta, debit - self.source_fee_quanta, ceiling)
        if capacity <= 0 or target == 0:
            return None
        credit = capacity * numerator // denominator - self.destination_fee_quanta
        if credit <= 0:
            return None
        return self.size_for_credit(credit, available_source_quanta=debit, at=at)

    def validate_execution(self, at):
        if at != self.send_at:
            raise ValueError("FX execution must match its declared departure time")
        if not self.quote_known_at <= at < self.quote_expires_at:
            raise ValueError("FX quote is not known or has expired")
        if at >= self.rights_expires_at:
            raise ValueError("FX declared rights have expired")
        if self.source_quanta > self.max_source_quanta:
            raise ValueError("FX quote capacity exceeded")

    def body(self):
        return {
            **{name: getattr(self, name) for name in _IDENTITY_FIELDS},
            **{name: str(getattr(self, name)) for name in _INTEGER_FIELDS},
            **{name: iso(getattr(self, name)) for name in _TIME_FIELDS},
            **{name: [getattr(self, name).asset, getattr(self, name).atomic_exponent] for name in _SCALE_FIELDS},
        }

    @classmethod
    def from_body(cls, body):
        if type(body) is not dict or set(body) != set(_IDENTITY_FIELDS + _INTEGER_FIELDS + _TIME_FIELDS + _SCALE_FIELDS):
            raise ValueError("invalid FX quote fields")
        try:
            result = cls(
                **{name: body[name] for name in _IDENTITY_FIELDS},
                **{name: int(body[name]) for name in _INTEGER_FIELDS},
                **{name: parse_ts(body[name]) for name in _TIME_FIELDS},
                **{name: AssetScaleSpec(*body[name]) for name in _SCALE_FIELDS},
            )
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("invalid FX quote payload") from error
        if result.body() != body:
            raise ValueError("noncanonical FX quote payload")
        return result


class CashFXPhase(StrEnum):
    EXECUTE = "CASH_FX_EXECUTE"
    SETTLE = "CASH_FX_SETTLE"


@dataclass(frozen=True, slots=True)
class CashFXEvent:
    phase: CashFXPhase
    terms: CashFXTerms

    def __post_init__(self):
        if type(self.phase) is not CashFXPhase or type(self.terms) is not CashFXTerms:
            raise ValueError("typed cash FX phase and terms required")
        if len(self.terms.conversion_id) > 128 or self.terms.conversion_id.startswith(CASH_FX_PREFIX):
            raise ValueError("bounded canonical cash FX identity required")

    @property
    def clearing_key(self):
        return CASH_FX_PREFIX + self.terms.conversion_id

    @property
    def key(self):
        return self.clearing_key + (":execute" if self.phase == CashFXPhase.EXECUTE else ":settle")

    def body(self):
        return {"schema": "cash-fx/1", "phase": self.phase.value, "terms": self.terms.body()}

    @classmethod
    def from_body(cls, body):
        if type(body) is not dict or set(body) != {"schema", "phase", "terms"} or body["schema"] != "cash-fx/1":
            raise ValueError("unsupported cash FX event payload")
        return cls(CashFXPhase(body["phase"]), CashFXTerms.from_body(body["terms"]))
