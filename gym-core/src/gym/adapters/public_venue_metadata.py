"""Append-only observations of the public metadata sources used by paper models."""

import json
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from hashlib import sha256

from ..domain.model import iso, parse_ts

MARKET_RULES = "MARKET_RULES"
FEE_SCHEDULE = "FEE_SCHEDULE"
_KINDS = frozenset((MARKET_RULES, FEE_SCHEDULE))
PUBLIC_METADATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS public_venue_metadata (
    venue_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('MARKET_RULES','FEE_SCHEDULE')),
    known_from TEXT NOT NULL, received_at TEXT NOT NULL, raw_ref TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
    body_json TEXT NOT NULL, observation_sha256 TEXT NOT NULL,
    PRIMARY KEY(venue_id,kind,known_from)
);
CREATE TRIGGER IF NOT EXISTS public_venue_metadata_update BEFORE UPDATE ON public_venue_metadata
    BEGIN SELECT RAISE(ABORT,'public metadata observations are immutable'); END;
CREATE TRIGGER IF NOT EXISTS public_venue_metadata_delete BEFORE DELETE ON public_venue_metadata
    BEGIN SELECT RAISE(ABORT,'public metadata observations are immutable'); END;
"""


@dataclass(frozen=True, slots=True)
class PublicVenueMetadata:
    known_from: datetime
    received_at: datetime
    raw_ref: str
    raw_sha256: str
    observation_sha256: str
    body: dict


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def record_public_venue_metadata(conn, venue, kind, *, received_at, known_from, raw_ref, raw, body):
    if (kind not in _KINDS or type(venue) is not str or not venue or type(raw_ref) is not str or not raw_ref
            or type(raw) is not str or not raw or type(body) is not dict or not body):
        raise ValueError("complete public metadata observation required")
    if received_at.utcoffset() is None or known_from.utcoffset() is None or known_from < received_at:
        raise ValueError("metadata knowledge cannot precede its receipt")
    known, received = iso(known_from), iso(received_at)
    raw_sha = sha256(raw.encode("utf-8")).hexdigest()
    encoded = _canonical(body)
    if len(encoded) > 2_000_000:
        raise ValueError("public metadata observation exceeds 2 MB")
    receipt = _receipt_digest(venue, kind, known, received, raw_ref, raw_sha, encoded)
    inserted = conn.execute(
        "INSERT INTO public_venue_metadata SELECT ?,?,?,?,?,?,?,? WHERE NOT EXISTS ("
        "SELECT 1 FROM public_venue_metadata WHERE venue_id=? AND kind=? AND known_from>?) "
        "ON CONFLICT(venue_id,kind,known_from) DO NOTHING",
        (venue, kind, known, received, raw_ref, raw_sha, encoded, receipt, venue, kind, known),
    ).rowcount
    if inserted:
        return receipt
    prior = conn.execute("SELECT observation_sha256 FROM public_venue_metadata WHERE (venue_id,kind,known_from)=(?,?,?)",
                         (venue, kind, known)).fetchone()
    if prior == (receipt,):
        return receipt
    raise ValueError("conflicting or out-of-order public metadata observation")


@lru_cache(maxsize=32)
def _receipt_digest(*values):
    return sha256(_canonical(values).encode("ascii")).hexdigest()


def public_venue_metadata_as_of(conn, venue, kind, *, known_at):
    if known_at.utcoffset() is None:
        raise ValueError("metadata knowledge cutoff must include timezone")
    if conn.execute("SELECT 1 FROM sqlite_schema WHERE name='public_venue_metadata'").fetchone() is None:
        return None
    row = conn.execute(
        "SELECT known_from,received_at,raw_ref,raw_sha256,body_json,observation_sha256 FROM public_venue_metadata "
        "WHERE venue_id=? AND kind=? AND known_from<=? ORDER BY known_from DESC LIMIT 1", (venue, kind, iso(known_at)),
    ).fetchone()
    if row is None:
        return None
    known, received, ref, raw_sha, body, receipt = row
    if _receipt_digest(venue, kind, known, received, ref, raw_sha, body) != receipt:
        raise ValueError("public metadata observation digest mismatch")
    return PublicVenueMetadata(parse_ts(known), parse_ts(received), ref, raw_sha, receipt, json.loads(body))
