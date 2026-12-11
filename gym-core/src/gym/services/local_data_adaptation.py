"""Pinned local research data with explicit, dated venue stress scenarios.

This writes only content-addressed research artifacts. It does not import quotes
into a native journal, authorize execution, fetch data, or model successful fills.
"""

import re
from datetime import timedelta
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)

from ..domain.market_models import fields
from ..domain.model import iso, strict_loads
from ..domain.rebalance_planner import LotRule
from ..domain.sim import CostModel
from ..domain.strategy import digest
from .local_data_calibration import load_study
from .local_data_files import MAX_BUNDLE_BYTES, canonical, publish_bundle, read_pinned
from .local_data_inputs import (
    MAX_ROWS,
    exact,
    integer,
    load_dataset,
    number,
    timestamp,
    validate_dataset_descriptor,
)

SCHEMA = "tradinggym-local-data-adaptation/1"
BUNDLE_SCHEMA = "tradinggym-local-data-bundle/1"
_ELIGIBILITY = {"live_execution": False, "funded": False, "promotion": False,
                "independent_fill_evidence": False, "historical_l2_reconstruction": False}
_LIMITATIONS = [
    "Original OHLCV and retained study inputs remain unchanged; no production fetch occurs",
    "OHLCV does not establish historical bid/ask, L2, queue state, venue permissions or successful fills",
    "Fee, lot and capacity terms are explicit dated scenario assumptions; no account discount is inferred",
    "Synthetic quotes are modeled one-level capacity envelopes, not historical order books",
    "Base-volume times close is only a completed-bar notional proxy when explicitly selected",
    "These research artifacts establish neither profitable strategy performance nor funded eligibility",
]
_MATH = Context(prec=120, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                capitals=1, clamp=0, flags=[], traps=[InvalidOperation, DivisionByZero, Overflow])


def _validate_request(request):
    fields(request, "schema datasets study scenarios synthetic_quotes calibration_application purpose")
    if len(canonical(request)) > 128 * 1024 or request["schema"] != SCHEMA:
        raise ValueError("unsupported or over-size local adaptation request")
    if type(request["synthetic_quotes"]) is not bool:
        raise ValueError("synthetic quote opt-in must be explicit boolean")
    if request["calibration_application"] not in ("CAUSAL_FROM_KNOWN_AT", "RETROSPECTIVE_SCENARIO"):
        raise ValueError("explicit supported calibration application required")
    if request["purpose"] not in ("RESEARCH_ONLY", "PAPER_EXECUTION_SCENARIO"):
        raise ValueError("local data cannot support a live executable claim")
    if request["purpose"] == "PAPER_EXECUTION_SCENARIO" and not request["synthetic_quotes"]:
        raise ValueError("paper execution scenario requires explicit synthetic quote opt-in")
    if type(request["datasets"]) is not list or not 1 <= len(request["datasets"]) <= 8:
        raise ValueError("one through eight explicit local datasets required")
    if type(request["scenarios"]) is not list or not 1 <= len(request["scenarios"]) <= 32:
        raise ValueError("one through 32 symbol-specific scenarios required")


def _fee(value):
    fields(value, "maker_rate taker_rate known_at basis")
    if value["basis"] != "DECLARED_SCENARIO":
        raise ValueError("fee terms require a declared scenario basis; account evidence is not inferred")
    maker, taker = (exact(value[key], key) for key in ("maker_rate", "taker_rate"))
    timestamp(value["known_at"])
    CostModel(fee_rate=taker, maker_fee_rate=maker)
    return {**value, "known_at": iso(timestamp(value["known_at"])), "fee_asset_convention": "RECEIVED_ASSET",
            "account_discount": "0", "account_tier_verified": False}


def _specification(value, required):
    if value is None:
        if required:
            raise ValueError("synthetic executable scenario requires explicit instrument specification")
        return None
    fields(value, "price_decimals qty_decimals min_qty min_notional known_at basis")
    if value["basis"] != "DECLARED_SCENARIO":
        raise ValueError("instrument terms require a declared scenario basis")
    integer(value["price_decimals"], "price decimals", 0, 18)
    integer(value["qty_decimals"], "quantity decimals", 0, 18)
    quantity = exact(value["min_qty"], "minimum quantity", positive=True)
    notional = exact(value["min_notional"], "minimum notional", positive=True)
    LotRule(value["qty_decimals"], quantity, notional)
    return {**value, "known_at": iso(timestamp(value["known_at"])), "venue_permission_verified": False}


def _scenario(value, studies, symbols, required):
    fields(value, "scenario_id venue symbol spread_multiplier depth_multiplier participation_rate max_order_quote max_price_age_seconds "
           "volume_cap fee specification")
    if type(value["scenario_id"]) is not str or re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value["scenario_id"]) is None:
        raise ValueError("bounded scenario identifier required")
    key = value["venue"], value["symbol"]
    if key not in studies or value["symbol"] not in symbols:
        raise ValueError("scenario requires matching per-symbol study and local dataset")
    spread = exact(value["spread_multiplier"], "spread multiplier", positive=True)
    depth = exact(value["depth_multiplier"], "depth multiplier")
    participation = exact(value["participation_rate"], "participation rate", positive=True)
    exact(value["max_order_quote"], "maximum order quote", positive=True)
    integer(value["max_price_age_seconds"], "maximum source price age", 0, 3600)
    if spread > 20 or depth > 1 or participation > 1:
        raise ValueError("stress bounds require spread <= 20, depth <= 1 and participation <= 1")
    if value["volume_cap"] not in ("NONE", "COMPLETED_BAR_PROXY"):
        raise ValueError("explicit volume-cap assumption required")
    study = studies[key]
    if exact(study["spread_bps"], "study spread") * spread >= 2000:
        raise ValueError("stressed spread must remain below native 20-percent quote quality bound")
    fee, specification = _fee(value["fee"]), _specification(value["specification"], required)
    known = max(timestamp(study["known_at"]), timestamp(fee["known_at"]),
                timestamp(specification["known_at"]) if specification else timestamp(study["known_at"]))
    model = CostModel(fee_rate=exact(fee["taker_rate"], "taker fee"),
                      maker_fee_rate=exact(fee["maker_rate"], "maker fee"), max_participation=participation)
    cost_terms = {"fee_rate": number(model.fee_rate), "maker_fee_rate": number(model.maker_fee),
                  "max_participation": number(model.max_participation), "fee_assumption": model.fee_assumption}
    body = {**value, "fee": fee, "specification": specification, "study": study,
            "known_at": iso(known), "cost_model": cost_terms}
    return {**body, "calibration_sha256": digest(body)}


def _capacity(bar, calibration, side, price):
    study = calibration["study"]
    depth = exact(study[side + "_depth_quote"], "side depth") * exact(calibration["depth_multiplier"], "depth multiplier")
    participation = exact(calibration["participation_rate"], "participation")
    limits = [depth * participation, exact(calibration["max_order_quote"], "max order quote")]
    volume_basis = "NOT_USED"
    base_limit = None
    if calibration["volume_cap"] == "COMPLETED_BAR_PROXY":
        if bar["quote_volume"] is not None:
            volume, volume_basis = exact(bar["quote_volume"], "quote volume"), "SOURCE_QUOTE_VOLUME"
        else:
            base_volume = exact(bar["base_volume"], "base volume")
            base_limit = base_volume * participation
            volume = base_volume * exact(bar["close"], "close")
            volume_basis = "BASE_VOLUME_TIMES_CLOSE_PROXY"
        limits.append(volume * participation)
    capacity = min(limits)
    spec = calibration["specification"]
    quantity = capacity / price
    if base_limit is not None:
        quantity = min(quantity, base_limit)
    quantity = quantity.quantize(Decimal(1).scaleb(-spec["qty_decimals"]), rounding=ROUND_FLOOR)
    legal = quantity >= exact(spec["min_qty"], "minimum quantity") and quantity * price >= exact(spec["min_notional"], "minimum notional")
    return {"depth_quote": number(depth), "capacity_quote": number(capacity), "quantity": number(quantity if legal else Decimal(0)),
            "lot_feasible": legal, "volume_basis": volume_basis}


def _quote(bar, calibration, application):
    spec = calibration["specification"]
    close = exact(bar["close"], "close")
    spread = exact(calibration["study"]["spread_bps"], "spread") * exact(calibration["spread_multiplier"], "spread multiplier")
    tick = Decimal(1).scaleb(-spec["price_decimals"])
    bid = (close * (1 - spread / 20000)).quantize(tick, rounding=ROUND_FLOOR)
    ask = (close * (1 + spread / 20000)).quantize(tick, rounding=ROUND_CEILING)
    if not 0 < bid < ask or (ask - bid) * 2 > Decimal("0.2") * (ask + bid):
        raise ValueError("declared price precision cannot represent a qualified synthetic quote")
    bid_capacity, ask_capacity = (_capacity(bar, calibration, side, price) for side, price in (("bid", bid), ("ask", ask)))
    causal = application == "CAUSAL_FROM_KNOWN_AT"
    age = timestamp(bar["available_at"]) - timestamp(bar["period_end"])
    seconds = Decimal(age.days * 86400 + age.seconds) + Decimal(age.microseconds) / 1_000_000
    body = {"scenario_id": calibration["scenario_id"], "venue": calibration["venue"],
            "symbol": bar["symbol"], "base": bar["base"], "quote": bar["quote"],
            "modeled_at": bar["available_at"], "price_reference_at": bar["period_end"], "available_at": bar["available_at"],
            "price_age_seconds": number(seconds),
            "received_at": None, "event_at": None, "source_received_at": bar["received_at"],
            "availability_basis": "SYNTHETIC_AT_" + bar["availability_basis"], "observed": False, "synthetic": True,
            "calibration_causal": causal, "calibration_known_at": calibration["known_at"],
            "bid": number(bid), "ask": number(ask), "bid_qty": bid_capacity["quantity"], "ask_qty": ask_capacity["quantity"],
            "bid_capacity": bid_capacity, "ask_capacity": ask_capacity,
            "flags": ["SYNTHETIC_SCENARIO", "EVENT_CLOCK_UNPROVEN"] + ([] if causal else ["RETROSPECTIVE_CALIBRATION"]),
            "bar_sha256": bar["bar_sha256"], "source_sha256": bar["source_sha256"],
            "source_row_sha256": bar["source_row_sha256"], "calibration_sha256": calibration["calibration_sha256"]}
    return {**body, "quote_sha256": digest(body)}


def _quotes(bars, calibrations, request):
    quotes, omitted, stale = [], 0, 0
    if not request["synthetic_quotes"]:
        return quotes, omitted, stale
    for calibration in calibrations:
        for bar in bars:
            if bar["symbol"] != calibration["symbol"]:
                continue
            if bar["available_at"] is None:
                raise ValueError("synthetic quotes require a source or explicitly modeled availability clock")
            age = timestamp(bar["available_at"]) - timestamp(bar["period_end"])
            if age < timedelta(0):
                raise ValueError("synthetic quote availability cannot precede its price reference")
            if age > timedelta(seconds=calibration["max_price_age_seconds"]):
                stale += 1
                continue
            if (request["calibration_application"] == "CAUSAL_FROM_KNOWN_AT"
                    and timestamp(bar["available_at"]) < timestamp(calibration["known_at"])):
                omitted += 1
                continue
            if len(quotes) >= 100_000:
                raise ValueError("synthetic quote count exceeds its bound")
            quotes.append(_quote(bar, calibration, request["calibration_application"]))
    if request["purpose"] == "PAPER_EXECUTION_SCENARIO" and {row["scenario_id"] for row in quotes} != {
            row["scenario_id"] for row in calibrations}:
        raise ValueError("paper scenario has no usable causal and sufficiently recent modeled quotes")
    return sorted(quotes, key=lambda row: (row["available_at"], row["scenario_id"], row["price_reference_at"])), omitted, stale


def _build(request):
    bars, sources, symbols = [], [], set()
    for item in request["datasets"]:
        rows, source = load_dataset(item)
        if source["symbol"] in symbols:
            raise ValueError("one explicit local dataset per canonical symbol required")
        symbols.add(source["symbol"])
        bars.extend(rows)
        sources.append(source)
        if len(bars) > MAX_ROWS:
            raise ValueError("combined adapted bars exceed their row bound")
    studies, study_source = load_study(request["study"])
    calibrations = [_scenario(row, studies, symbols, request["synthetic_quotes"]) for row in request["scenarios"]]
    identifiers = [row["scenario_id"] for row in calibrations]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("duplicate scenario identity")
    if {row["symbol"] for row in calibrations} != symbols:
        raise ValueError("every dataset needs its own symbol-specific calibration scenario")
    bars.sort(key=lambda row: (row["symbol"], row["period_start"], row["available_at"] or ""))
    calibrations.sort(key=lambda row: row["scenario_id"])
    quotes, omitted, stale = _quotes(bars, calibrations, request)
    manifest = {"schema": BUNDLE_SCHEMA, "request": request, "request_sha256": digest(request), "sources": sources,
                "study_source": study_source, "calibration_application": request["calibration_application"],
                "synthetic_quotes": request["synthetic_quotes"], "purpose": request["purpose"],
                "diagnostics": {"bars": len(bars), "scenarios": len(calibrations), "quotes": len(quotes),
                                "pre_calibration_quotes_excluded": omitted, "stale_price_quotes_excluded": stale},
                "eligibility": _ELIGIBILITY, "limitations": _LIMITATIONS}
    return {"manifest": manifest, "bars": bars, "calibration": calibrations, "quotes": quotes}


def adapt_local_data(request, *, output_root):
    """Create an immutable pinned bundle; existing source files are never opened for writing."""
    request = strict_loads(canonical(request), "local adaptation request")
    _validate_request(request)
    with localcontext(_MATH):
        body = _build(request)
    path, pin = publish_bundle(output_root, body)
    return {"schema": "tradinggym-local-data-receipt/1", "manifest_path": str(path), "manifest_sha256": pin,
            **body["manifest"]["diagnostics"], "eligibility": dict(_ELIGIBILITY)}


def _verify_rows(rows, field):
    if type(rows) is not list or len(rows) > 100_000:
        raise ValueError("invalid or over-size research bundle rows")
    for row in rows:
        if type(row) is not dict or row.get(field) != digest({key: value for key, value in row.items() if key != field}):
            raise ValueError("adapted research row digest mismatch")


def _verify_bar_clock(bar, item):
    start, end = timestamp(bar["period_start"]), timestamp(bar["period_end"])
    received = timestamp(bar["received_at"]) if bar["received_at"] is not None else None
    available = timestamp(bar["available_at"]) if bar["available_at"] is not None else None
    if end - start != timedelta(seconds=item["period_seconds"]):
        raise ValueError("adapted bar period differs from its declared source")
    if item["format"] == "NATIVE_CANDLE_VINTAGES_SQLITE":
        basis = "RETAINED_NATIVE_FETCH_RECEIPT"
        valid = (received is not None and received == available and end <= received <= timestamp(item["through"])
                 and timestamp(item["start"]) <= start < timestamp(item["end"]))
    elif item["availability"]["mode"] == "SOURCE_RECEIPTS":
        basis = "SOURCE_DECLARED_RECEIPT"
        valid = received is not None and available is not None and end <= received <= available
    elif item["availability"]["mode"] == "MODELED_PERIOD_END":
        basis = "MODELED_PERIOD_END"
        valid = received is None and available == end + timedelta(seconds=item["availability"]["lag_seconds"])
    else:
        basis, valid = "RECEIPT_UNKNOWN", received is None and available is None
    if not valid or bar["availability_basis"] != basis:
        raise ValueError("adapted source clock differs from its declared availability policy")


def _verify_bars(bars, request, sources):
    if not bars or len(bars) > MAX_ROWS or len(sources) != len(request["datasets"]):
        raise ValueError("adapted source/row count mismatch")
    inputs = {}
    for item, source in zip(request["datasets"], sources, strict=True):
        divisor = validate_dataset_descriptor(item)
        symbol = item["symbol"]
        if symbol in inputs or any(source[key] != item[key] for key in (
                "sha256", "format", "symbol", "source_price_unit", "quote", "volume_unit")):
            raise ValueError("adapted source identity differs from its declared input")
        if source["price_divisor"] != number(divisor) or source["rows"] != sum(row["symbol"] == symbol for row in bars):
            raise ValueError("adapted source units or counts differ from declared input")
        inputs[symbol] = item, divisor
    seen = set()
    for bar in bars:
        item, divisor = inputs[bar["symbol"]]
        if any(bar[key] != item[key] for key in ("source_venue", "symbol", "base", "quote", "source_price_unit", "volume_unit")):
            raise ValueError("adapted bar subject or units differ from its source")
        if bar["source_sha256"] != item["sha256"] or bar["price_divisor"] != number(divisor):
            raise ValueError("adapted bar source pin or denomination mismatch")
        _verify_bar_clock(bar, item)
        prices = {key: exact(bar[key], key, positive=True) for key in ("open", "high", "low", "close")}
        if not prices["low"] <= min(prices["open"], prices["close"]) <= max(prices["open"], prices["close"]) <= prices["high"]:
            raise ValueError("invalid adapted OHLC range")
        chosen, absent = ("base_volume", "quote_volume") if item["volume_unit"] == "BASE" else ("quote_volume", "base_volume")
        exact(bar[chosen], "adapted volume")
        if bar[absent] is not None:
            raise ValueError("adaptation cannot invent an unobserved volume denomination")
        key = bar["symbol"], bar["period_start"], bar["available_at"]
        if key in seen:
            raise ValueError("duplicate adapted candle vintage")
        seen.add(key)


def _verify_calibrations(calibrations, request, source):
    declared = request["study"]
    if any(source[key] != declared[key] for key in ("sha256", "format")) or source["known_at"] != iso(timestamp(declared["known_at"])):
        raise ValueError("study source identity or knowledge mismatch")
    studies = {}
    for row in calibrations:
        study = row["study"]
        key = study["venue"], study["symbol"]
        if study["known_at"] != source["known_at"] or study["raw_frame_attested"] is not False:
            raise ValueError("study clock or raw-frame authority mismatch")
        if key in studies and studies[key] != study:
            raise ValueError("conflicting copies of retained study summary")
        studies[key] = study
    symbols = {item["symbol"] for item in request["datasets"]}
    expected = [_scenario(row, studies, symbols, request["synthetic_quotes"]) for row in request["scenarios"]]
    expected.sort(key=lambda row: row["scenario_id"])
    if expected != calibrations:
        raise ValueError("adapted calibration differs from declared fee, specification or cost model")


def load_adapted_local_data(manifest_path, manifest_sha256):
    """Verify the out-of-band content pin and internal derivations, without reopening original data."""
    _, raw = read_pinned(manifest_path, manifest_sha256, MAX_BUNDLE_BYTES)
    body = strict_loads(raw, "adapted local data")
    fields(body, "manifest bars calibration quotes")
    manifest = body["manifest"]
    fields(manifest, "schema request request_sha256 sources study_source calibration_application synthetic_quotes purpose "
           "diagnostics eligibility limitations")
    if manifest["schema"] != BUNDLE_SCHEMA or manifest["eligibility"] != _ELIGIBILITY or manifest["limitations"] != _LIMITATIONS:
        raise ValueError("unsupported or authority-changing local data bundle")
    request = manifest["request"]
    _validate_request(request)
    if manifest["request_sha256"] != digest(request) or any(manifest[key] != request[key] for key in (
            "calibration_application", "synthetic_quotes", "purpose")):
        raise ValueError("adaptation manifest/request identity mismatch")
    for key, field in (("bars", "bar_sha256"), ("calibration", "calibration_sha256"), ("quotes", "quote_sha256")):
        _verify_rows(body[key], field)
    with localcontext(_MATH):
        _verify_bars(body["bars"], request, manifest["sources"])
        _verify_calibrations(body["calibration"], request, manifest["study_source"])
        quotes, omitted, stale = _quotes(body["bars"], body["calibration"], request)
    if quotes != body["quotes"] or manifest["diagnostics"] != {
            "bars": len(body["bars"]), "scenarios": len(body["calibration"]), "quotes": len(quotes),
            "pre_calibration_quotes_excluded": omitted, "stale_price_quotes_excluded": stale}:
        raise ValueError("adapted scenario derivation or diagnostics mismatch")
    return body
