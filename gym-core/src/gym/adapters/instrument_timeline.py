"""Pinned bitemporal instrument terms for replays after the read snapshot closes."""

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from ..domain.execution.venue_rules_codec import venue_rules_from_body
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.instruments.reality import InstrumentRealityBundle, PublicSpotPolicy
from ..domain.model import iso, parse_ts


@dataclass(frozen=True, slots=True)
class InstrumentRealitySelection:
    declared: bool
    bundle: InstrumentRealityBundle | None = None
    digest: str | None = None


@dataclass(frozen=True, slots=True)
class _RealityRow:
    effective_from: str
    effective_to: str | None
    known_from: str
    superseded_known_at: str | None
    body: str
    digest: str

    def covers(self, effective, known):
        return ((self.effective_to is None or effective < self.effective_to)
                and (self.superseded_known_at is None or known < self.superseded_known_at))

    @property
    def order(self):
        return self.known_from, self.effective_from

    def decode(self, instrument_id, account_tier):
        body = decode_instrument_reality(self.body, self.digest, instrument_id, account_tier)
        keys = iso(body.effective_from), iso(body.effective_to), iso(body.known_from)
        if keys != (self.effective_from, self.effective_to, self.known_from):
            raise ValueError("instrument reality clocks disagree with the archived bundle")
        return body


def decode_instrument_reality(raw, digest, instrument_id, account_tier):
    if sha256(raw.encode("ascii")).hexdigest() != digest:
        raise ValueError("instrument reality digest mismatch")
    body = json.loads(raw)
    if body["instrument_id"] != instrument_id or body["account_tier"] != account_tier:
        raise ValueError("instrument reality scope mismatch")
    for key in ("effective_from", "effective_to", "known_from"):
        body[key] = parse_ts(body[key]) if body[key] is not None else None
    for key in ("base", "quote"):
        body[key] = AssetScaleSpec(**body[key])
    if "execution_rules" in body:
        body["execution_rules"] = venue_rules_from_body(body["execution_rules"])
    if "public_spot_policy" in body:
        body["public_spot_policy"] = PublicSpotPolicy(**body["public_spot_policy"])
    return InstrumentRealityBundle(**body)


@dataclass(frozen=True, slots=True)
class InstrumentRealityTimeline:
    instrument_id: str
    account_tier: str
    _rows: tuple[_RealityRow, ...]

    @classmethod
    def capture(cls, conn, instrument_id, account_tier):
        present = conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='instrument_reality_vintages'",
        ).fetchone()
        if not present:
            return cls(instrument_id, account_tier, ())
        rows = conn.execute(
            "SELECT effective_from,effective_to,known_from,superseded_known_at,bundle_json,bundle_sha256 "
            "FROM instrument_reality_vintages WHERE instrument_id=? AND account_tier=? "
            "ORDER BY known_from DESC,effective_from DESC",
            (instrument_id, account_tier),
        )
        return cls(instrument_id, account_tier, tuple(_RealityRow(*row) for row in rows))

    def select(self, *, effective_at: datetime, known_at: datetime):
        if effective_at.utcoffset() is None or known_at.utcoffset() is None:
            raise ValueError("vintage time must include a timezone")
        effective, known = iso(effective_at), iso(known_at)
        declared = False
        selected = None
        for row in self._rows:
            if row.effective_from > effective or row.known_from > known:
                continue
            declared = True
            if not row.covers(effective, known):
                continue
            if selected is not None:
                if selected.order == row.order:
                    raise ValueError("ambiguous bitemporal instrument reality")
                break
            selected = row
        if selected is None:
            return InstrumentRealitySelection(declared)
        return InstrumentRealitySelection(
            True, selected.decode(self.instrument_id, self.account_tier), selected.digest,
        )
