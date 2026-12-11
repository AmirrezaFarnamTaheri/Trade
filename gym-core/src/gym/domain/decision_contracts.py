"""Explicit temporal and mandate context for unprivileged research proposals.

These records describe inputs and planned clocks. They do not authenticate an
owner, certify a calendar, settle money or replace native authority checks.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from .market_models import fields, instant

CLOCK_NAMES = ("observation", "lookback", "forecast", "decision", "execution", "holding", "settlement", "rebalance")
PURPOSES = frozenset({"STRATEGIC", "TACTICAL", "EXECUTION", "PROTECTED_HEDGE", "LIQUIDITY", "RESEARCH"})


def identifier(value, name):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,159}", value) is None:
        raise ValueError(f"invalid {name}")
    return value


def digest_ref(value, name):
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise ValueError(f"invalid {name} digest")
    return value


def aware(value):
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("a timezone-aware datetime is required")
    return value.astimezone(UTC)


def _reason(value):
    if type(value) is not str or not value.strip() or len(value) > 1024:
        raise ValueError("an explicit bounded timing rule or reason is required")


@dataclass(frozen=True, slots=True)
class PlannedClock:
    name: str
    mode: str
    start: datetime | None
    end: datetime | None
    rule: str

    def __post_init__(self):
        if (type(self.name) is not str or self.name not in CLOCK_NAMES or type(self.mode) is not str
                or self.mode not in {"INTERVAL", "EVENT", "NOT_APPLICABLE", "UNKNOWN"}):
            raise ValueError("unsupported clock name or mode")
        _reason(self.rule)
        if self.mode == "INTERVAL":
            if aware(self.start) > aware(self.end):
                raise ValueError("clock interval is inverted")
        elif self.mode == "EVENT":
            aware(self.start)
            if self.end is not None:
                raise ValueError("event clock has an explicit trigger, not an assumed deadline")
        elif self.start is not None or self.end is not None:
            raise ValueError("unknown/not-applicable clocks must not invent timestamps")
        # Direct typed callers can supply one ZoneInfo object across a DST fold.
        # Normalize stored values so every later comparison uses actual instants.
        if self.start is not None:
            object.__setattr__(self, "start", aware(self.start))
        if self.end is not None:
            object.__setattr__(self, "end", aware(self.end))

    def to_dict(self):
        return {"name": self.name, "mode": self.mode, "start": aware(self.start).isoformat() if self.start else None,
                "end": aware(self.end).isoformat() if self.end else None, "rule": self.rule}


@dataclass(frozen=True, slots=True)
class DecisionTiming:
    decision_at: datetime
    availability_cutoff: datetime
    knowledge_basis: str
    calendar_id: str
    calendar_version: str
    clocks: tuple[PlannedClock, ...]

    def __post_init__(self):
        object.__setattr__(self, "decision_at", aware(self.decision_at))
        object.__setattr__(self, "availability_cutoff", aware(self.availability_cutoff))
        if self.availability_cutoff > self.decision_at:
            raise ValueError("information is unavailable at the decision")
        if type(self.knowledge_basis) is not str or self.knowledge_basis not in {"ACTUAL_RECEIPT", "PUBLIC_RECONSTRUCTION"}:
            raise ValueError("knowledge basis must be explicit")
        identifier(self.calendar_id, "calendar")
        identifier(self.calendar_version, "calendar version")
        if (type(self.clocks) is not tuple or len(self.clocks) != 8
                or any(type(c) is not PlannedClock for c in self.clocks)
                or tuple(c.name for c in self.clocks) != CLOCK_NAMES):
            raise ValueError("declare all eight clocks exactly once in canonical order")
        self._validate_boundaries()

    def _validate_boundaries(self):
        for name in ("observation", "lookback"):
            c = self.clock(name)
            if c.mode == "EVENT" or (c.end is not None and c.end > self.availability_cutoff):
                raise ValueError("observation/lookback must close at the causal information cut")
        decision = self.clock("decision")
        if decision.mode != "INTERVAL" or decision.start != self.decision_at or decision.end != self.decision_at:
            raise ValueError("the decision clock must identify this exact decision")
        for name in ("forecast", "execution", "holding", "settlement", "rebalance"):
            c = self.clock(name)
            if c.start is not None and c.start < self.decision_at:
                raise ValueError("a planned future clock cannot start before the decision")
        forecast = self.clock("forecast")
        if forecast.mode == "INTERVAL" and forecast.start == forecast.end:
            raise ValueError("forecast interval must have positive elapsed duration")
        settlement, execution = self.clock("settlement"), self.clock("execution")
        if settlement.start is not None and execution.start is not None and settlement.start < execution.start:
            raise ValueError("planned settlement cannot precede execution")

    def clock(self, name):
        return self.clocks[CLOCK_NAMES.index(name)]

    @property
    def unresolved(self):
        return tuple(c.name for c in self.clocks if c.mode == "UNKNOWN")

    def validate_availability(self, available_at):
        for stamp in available_at:
            if aware(stamp) > self.availability_cutoff:
                raise ValueError("source was available only after the declared information cut")

    def validate_execution(self, decided_at, expires_at):
        c = self.clock("execution")
        if aware(decided_at) != self.decision_at or c.mode != "INTERVAL" or c.end != aware(expires_at):
            raise ValueError("intent decision/expiry does not match the temporal contract")

    def validate_horizon(self, horizon_seconds):
        c = self.clock("forecast")
        if type(horizon_seconds) is not int or horizon_seconds <= 0 or c.mode != "INTERVAL":
            raise ValueError("a typed forecast requires a declared elapsed-seconds horizon")
        delta = c.end - c.start
        if delta.microseconds or delta.days * 86400 + delta.seconds != horizon_seconds:
            raise ValueError("forecast horizon differs from declared elapsed time")

    def to_dict(self):
        return {"decision_at": aware(self.decision_at).isoformat(),
                "availability_cutoff": aware(self.availability_cutoff).isoformat(),
                "knowledge_basis": self.knowledge_basis, "calendar_id": self.calendar_id,
                "calendar_version": self.calendar_version, "clocks": [c.to_dict() for c in self.clocks]}


@dataclass(frozen=True, slots=True)
class DecisionContext:
    owner_id: str
    mandate_id: str
    purpose: str
    venue_id: str
    account_id: str
    instrument_id: str
    snapshot_id: str
    financial_state_seq: int
    financial_state_sha256: str
    evidence_sha256s: tuple[str, ...]
    timing: DecisionTiming

    def __post_init__(self):
        for name in ("owner_id", "mandate_id", "venue_id", "account_id", "instrument_id", "snapshot_id"):
            identifier(getattr(self, name), name)
        if type(self.purpose) is not str or self.purpose not in PURPOSES:
            raise ValueError("explicit supported decision purpose required")
        if type(self.financial_state_seq) is not int or not 0 <= self.financial_state_seq < 2**63:
            raise ValueError("financial state sequence must be an exact nonnegative integer")
        digest_ref(self.financial_state_sha256, "financial state")
        if type(self.evidence_sha256s) is not tuple or not 1 <= len(self.evidence_sha256s) <= 64:
            raise ValueError("unique immutable evidence references required")
        for value in self.evidence_sha256s:
            digest_ref(value, "evidence")
        if len(set(self.evidence_sha256s)) != len(self.evidence_sha256s):
            raise ValueError("duplicate evidence reference")
        if type(self.timing) is not DecisionTiming:
            raise ValueError("typed temporal contract required")

    def validate_scope(self, snapshot_id, instrument_id, venue_id=None, account_id=None):
        if self.timing.unresolved:
            raise ValueError("unresolved clocks cannot bind a new typed proposal")
        if self.snapshot_id != snapshot_id or self.instrument_id != instrument_id:
            raise ValueError("proposal snapshot/instrument does not match context")
        if venue_id is not None and (self.venue_id != venue_id or self.account_id != account_id):
            raise ValueError("proposal account/venue does not match context")

    def validate_snapshot(self, snapshot, expires_at):
        self.validate_scope(snapshot.id, snapshot.symbol)
        self.timing.validate_execution(snapshot.as_of, expires_at)
        if snapshot.bar.symbol != snapshot.symbol:
            raise ValueError("primary bar instrument does not match the proposal snapshot")
        bars = (snapshot.bar, *snapshot.context_bars)
        if any(bar.forming or aware(bar.start) > aware(bar.end) or aware(bar.end) > aware(bar.avail)
               or aware(bar.end) > aware(snapshot.as_of) for bar in bars):
            raise ValueError("only closed observed bars may enter the temporal contract")
        available = [bar.avail for bar in bars]
        if snapshot.bid is not None or snapshot.ask is not None:
            available.append(snapshot.quote_time)
        if snapshot.reference is not None:
            available.append(snapshot.reference.ts_avail)
        available.extend(quote.ts_avail for quote in snapshot.auxiliary_quotes)
        self.timing.validate_availability(available)

    def to_dict(self):
        return {"schema": "decision-context/1", "owner_id": self.owner_id, "mandate_id": self.mandate_id,
                "purpose": self.purpose, "venue_id": self.venue_id, "account_id": self.account_id,
                "instrument_id": self.instrument_id, "snapshot_id": self.snapshot_id,
                "financial_state_seq": self.financial_state_seq, "financial_state_sha256": self.financial_state_sha256,
                "evidence_sha256s": list(self.evidence_sha256s), "timing": self.timing.to_dict()}

    @property
    def sha256(self):
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        return hashlib.sha256(raw).hexdigest()


def decision_context_from_body(body):
    fields(body, "schema owner_id mandate_id purpose venue_id account_id instrument_id snapshot_id financial_state_seq "
           "financial_state_sha256 evidence_sha256s timing")
    if body["schema"] != "decision-context/1" or type(body["evidence_sha256s"]) is not list:
        raise ValueError("unsupported context schema/evidence list")
    t = body["timing"]
    fields(t, "decision_at availability_cutoff knowledge_basis calendar_id calendar_version clocks")
    if type(t["clocks"]) is not list or len(t["clocks"]) != 8:
        raise ValueError("all eight clocks are required")
    clocks = []
    for c in t["clocks"]:
        fields(c, "name mode start end rule")
        clocks.append(PlannedClock(c["name"], c["mode"], instant(c["start"]) if c["start"] is not None else None,
                                   instant(c["end"]) if c["end"] is not None else None, c["rule"]))
    timing = DecisionTiming(instant(t["decision_at"]), instant(t["availability_cutoff"]), t["knowledge_basis"],
                            t["calendar_id"], t["calendar_version"], tuple(clocks))
    return DecisionContext(*(body[name] for name in ("owner_id", "mandate_id", "purpose", "venue_id", "account_id",
                           "instrument_id", "snapshot_id", "financial_state_seq", "financial_state_sha256")),
                           tuple(body["evidence_sha256s"]), timing)


def assess_decision_context(body):
    context = decision_context_from_body(body)
    return {"schema": "decision-context-assessment/1", "context_sha256": context.sha256,
            "status": "UNKNOWN_CLOCKS" if context.timing.unresolved else "DECLARED_CLOCKS_CONSISTENT",
            "unresolved_clocks": list(context.timing.unresolved), "knowledge_basis": context.timing.knowledge_basis,
            "source_authenticity": "UNVERIFIED", "owner_authorization": "UNVERIFIED",
            "calendar_qualification": "UNVERIFIED", "realized_execution_or_settlement": False,
            "funded_authority": False, "order_submitted": False}
