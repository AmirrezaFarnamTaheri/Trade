"""Persist bitemporal instrument contracts and field-level reference vintages."""

import json
from dataclasses import asdict
from hashlib import sha256

from ..domain.execution.venue_rules_codec import venue_rules_body
from ..domain.instruments.reality import InstrumentRealityBundle
from ..domain.model import EVENT_CLOCK_UNPROVEN, iso, parse_ts
from .instrument_timeline import decode_instrument_reality

_FIELDS = {
    "QUOTE_L1": ("bid", "ask", "mid"),
    "MARK_INDEX": ("mark", "index", "basis"),
    "FUNDING": ("funding",),
    "OPEN_INTEREST": ("open_interest",),
}


def _encode(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _stamp(value):
    if value.utcoffset() is None:
        raise ValueError("vintage time must include a timezone")
    return iso(value)


def record_instrument_reality(conn, bundle: InstrumentRealityBundle) -> str:
    body = asdict(bundle)
    if bundle.execution_rules is None:
        del body["execution_rules"]
    else:
        body["execution_rules"] = venue_rules_body(bundle.execution_rules)
    if bundle.public_spot_policy is None:
        del body["public_spot_policy"]
    first, last, known = iso(bundle.effective_from), iso(bundle.effective_to), iso(bundle.known_from)
    body.update(effective_from=first, effective_to=last, known_from=known)
    encoded = _encode(body)
    digest = sha256(encoded.encode("ascii")).hexdigest()
    conn.execute(
        "INSERT INTO instrument_reality_vintages(vintage_id,instrument_id,account_tier,market_status,denomination_epoch,"
        "effective_from,effective_to,known_from,bundle_json,bundle_sha256,source_ref) VALUES(?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(vintage_id) DO NOTHING",
        (digest, bundle.instrument_id, bundle.account_tier, bundle.market_status, bundle.denomination_epoch,
         first, last, known, encoded, digest, bundle.source_ref),
    )
    return digest


def instrument_reality_as_of(conn, instrument_id, tier, *, effective_at, known_at):
    effective, known = _stamp(effective_at), _stamp(known_at)
    rows = conn.execute(
        "SELECT bundle_json,bundle_sha256,known_from,effective_from,effective_to FROM instrument_reality_vintages "
        "WHERE instrument_id=? AND account_tier=? AND effective_from<=? AND (effective_to IS NULL OR effective_to>?) "
        "AND known_from<=? AND (superseded_known_at IS NULL OR superseded_known_at>?) "
        "ORDER BY known_from DESC,effective_from DESC LIMIT 2",
        (instrument_id, tier, effective, effective, known, known),
    ).fetchall()
    if not rows:
        return None
    if len(rows) == 2 and rows[0][2:4] == rows[1][2:4]:
        raise ValueError("ambiguous bitemporal instrument reality")
    raw, digest, documented_known, documented_effective, documented_end = rows[0]
    bundle = decode_instrument_reality(raw, digest, instrument_id, tier)
    if (iso(bundle.known_from), iso(bundle.effective_from), iso(bundle.effective_to)) != (
        documented_known, documented_effective, documented_end,
    ):
        raise ValueError("instrument reality clocks disagree with the archived bundle")
    return bundle


def record_bybit_reference(conn, observations, seg_ref, *, available_at=None):
    """Persist independent fields. Bybit's response clock is publication provenance."""
    if not isinstance(seg_ref, str) or not seg_ref:
        raise ValueError("a raw reference is required for global observations")
    rows = []
    for observation in observations:
        if observation["venue"] != "bybit":
            raise ValueError("unsupported global reference adapter")
        published, received = (parse_ts(observation[key]) for key in ("response_time", "ts_avail"))
        available = received if available_at is None else available_at
        if available.utcoffset() is None or not published <= received <= available:
            raise ValueError("global ticker publication, receipt and availability clocks are out of order")
        for group, keys in _FIELDS.items():
            if all(key in observation for key in keys):
                payload = {key: observation[key] for key in keys}
                rows.append(("bybit", observation["market"], observation["symbol"], group, iso(published),
                             iso(received), iso(available), EVENT_CLOCK_UNPROVEN, _encode(payload), seg_ref))
    conn.execute("SAVEPOINT global_reference_batch")
    try:
        conn.executemany(
            "INSERT INTO global_reference_observations(venue,market,symbol,field_group,ts_pub,ts_recv,"
            "ts_avail,clock_status,payload_json,seg_ref) VALUES(?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        conn.execute("RELEASE global_reference_batch")
    except BaseException:
        conn.execute("ROLLBACK TO global_reference_batch")
        conn.execute("RELEASE global_reference_batch")
        raise
    return len(rows)


def global_reference_as_of(conn, venue, market, symbol, field_group, decision_at):
    if field_group not in _FIELDS:
        raise ValueError("unknown global reference field group")
    row = conn.execute(
        "SELECT ts_event,ts_pub,ts_recv,ts_avail,clock_status,payload_json,seg_ref FROM global_reference_observations "
        "WHERE venue=? AND market=? AND symbol=? AND field_group=? AND ts_avail<=? ORDER BY ts_avail DESC,id DESC LIMIT 1",
        (venue, market, symbol, field_group, _stamp(decision_at)),
    ).fetchone()
    if row is None:
        return None
    keys = ("ts_event", "ts_pub", "ts_recv", "ts_avail", "clock_status", "fields", "seg_ref")
    return dict(zip(keys, (*row[:5], json.loads(row[5]), row[6]), strict=True))
