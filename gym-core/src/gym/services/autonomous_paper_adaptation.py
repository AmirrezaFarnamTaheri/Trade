"""Explicit modeled-data projection for the existing native portfolio replay.

The immutable input snapshot also retains the complete verified adaptation bundle.
Only its causal synthetic quote scenario enters the replay's native read API.
"""

from contextlib import closing
from datetime import timedelta
from decimal import Decimal

from ..adapters.store import MarketDB
from ..domain.market_models import instant
from ..domain.model import EVENT_CLOCK_UNPROVEN, BookTop, InstrumentId, QualityLimits
from .local_data_adaptation import load_adapted_local_data
from .local_data_files import MAX_BUNDLE_BYTES, read_pinned


def _calibration_index(bundle):
    manifest = bundle["manifest"]
    if (manifest["calibration_application"] != "CAUSAL_FROM_KNOWN_AT"
            or manifest["purpose"] != "PAPER_EXECUTION_SCENARIO" or not manifest["synthetic_quotes"]):
        raise ValueError("autonomous replay requires an explicit causal synthetic paper scenario")
    result = {}
    for row in bundle["calibration"]:
        key = row["venue"], row["symbol"]
        if key in result:
            raise ValueError("ambiguous adapted scenarios for the same venue and symbol")
        if row["fee"]["fee_asset_convention"] != "RECEIVED_ASSET" or row["specification"] is None:
            raise ValueError("adapted paper scenario requires received-asset fees and explicit instrument terms")
        result[key] = row
    return result


def _instruments(database, bundle, calibrations):
    subjects = {row["symbol"]: (row["base"], row["quote"]) for row in bundle["bars"]}
    for (venue, symbol), row in calibrations.items():
        base, quote = subjects[symbol]
        if row["study"]["quote"] != quote:
            raise ValueError("adapted study and local prices use different quote currencies")
        spec = row["specification"]
        terms = {"stepSize": spec["qty_decimals"], "priceDecimals": spec["price_decimals"],
                 "minQty": spec["min_qty"], "minNotional": spec["min_notional"],
                 "basis": "DECLARED_SCENARIO", "calibration_sha256": row["calibration_sha256"]}
        database.upsert_instrument(InstrumentId(venue, symbol, base, quote), {}, terms,
                                   "ADAPTED_SYNTHETIC_SCENARIO", instant(spec["known_at"]))


def _quotes(database, bundle):
    seen, stale = set(), 0
    for row in bundle["quotes"]:
        available, reference = instant(row["available_at"]), instant(row["price_reference_at"])
        identity = row["venue"], row["symbol"], available
        if identity in seen:
            raise ValueError("adapted quotes collide at one native market availability instant")
        seen.add(identity)
        age = available - reference
        if age < timedelta(0) or not row["calibration_causal"] or instant(row["calibration_known_at"]) > available:
            raise ValueError("adapted quote has noncausal price or calibration clocks")
        flags = set(row["flags"])
        if age > timedelta(seconds=QualityLimits().stale_s):
            flags.update(("STALE", "SOURCE_PRICE_STALE"))
            stale += 1
        top = BookTop(row["symbol"], available, *(Decimal(row[field]) for field in
            ("bid", "ask", "bid_qty", "ask_qty")), frozenset(flags),
            ts_event=None, ts_recv=None, clock_status=EVENT_CLOCK_UNPROVEN)
        database.add_book_top(top, "adapted-quote:" + row["quote_sha256"], venue=row["venue"])
    return stale


def project_adapted_market(location, destination):
    bundle = load_adapted_local_data(location["path"], location["manifest_sha256"])
    _, raw = read_pinned(location["path"], location["manifest_sha256"], MAX_BUNDLE_BYTES)
    calibrations = _calibration_index(bundle)
    database = MarketDB(destination)
    with closing(database.c) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE autonomous_adapted_bundle (sha256 TEXT PRIMARY KEY, body BLOB NOT NULL)")
        connection.execute("INSERT INTO autonomous_adapted_bundle VALUES (?,?)", (location["manifest_sha256"], raw))
        _instruments(database, bundle, calibrations)
        stale = _quotes(database, bundle)
        connection.commit()
    return {"clock_basis": "EXPLICIT_MODELED_AVAILABILITY", "observed_data_authenticated": False,
        "quote_model": "SYNTHETIC_ONE_LEVEL_CAPACITY_ENVELOPE", "feature_price_basis": "SYNTHETIC_QUOTE_MID_BARS",
        "observed_execution_evidence": False, "observed_event_or_quote_receipt_clock": False,
        "adapted_bundle_retained_in_snapshot": True, "adaptation_manifest": bundle["manifest"],
        "calibration": bundle["calibration"], "projected_quotes": len(bundle["quotes"]),
        "source_price_stale_quotes": stale, "max_source_price_age_seconds": QualityLimits().stale_s,
        "execution_participation": "NATIVE_CAP_ADDITIONAL_TO_ALREADY_CAPPED_SCENARIO_DEPTH",
        "fee_convention": "RECEIVED_ASSET", "calibration_application": "CAUSAL_FROM_KNOWN_AT"}


def validate_adapted_costs(source, request):
    if source["location"]["kind"] != "ADAPTED_LOCAL_DATA":
        return
    calibrations = {(row["venue"], row["symbol"]): row for row in source["calibration"]}
    for account in request["accounts"]:
        for symbol in account["symbols"]:
            row = calibrations.get((account["venue"], symbol))
            if row is None:
                raise ValueError("adapted bundle does not cover every declared account market")
            if Decimal(row["fee"]["taker_rate"]) != Decimal(account["cost"]["fee_rate"]):
                raise ValueError("native replay fee rate must match the pinned adapted scenario taker rate")
