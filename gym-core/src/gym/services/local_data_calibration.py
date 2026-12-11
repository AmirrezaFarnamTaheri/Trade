"""Dated symbol-specific study summaries; no account discount or fill authority."""

import json
from collections import defaultdict
from decimal import Decimal
from statistics import median

from ..domain.market_models import fields
from ..domain.model import iso
from ..domain.strategy import digest
from .local_data_files import read_pinned
from .local_data_inputs import csv_rows, exact, integer, number, timestamp


def _quote(symbol):
    if type(symbol) is str:
        for quote in ("USDT", "TMN"):
            if symbol.endswith(quote) and len(symbol) > len(quote):
                return quote
    raise ValueError("study symbol must have an explicit supported quote suffix")


def _routing_rows(raw, known):
    groups, seen = defaultdict(lambda: {"valid": [], "scheduled": 0}), set()
    for row in csv_rows(raw):
        required = {"at", "symbol", "strict", "venue", "ts_avail", "ts_event", "valid", "bid", "ask",
                    "spread_bp", "bid_depth", "ask_depth", "levels"}
        if set(row) != required or row["strict"] not in ("True", "False") or row["valid"] not in ("True", "False"):
            raise ValueError("invalid retained routing-study row")
        if row["strict"] == "False":
            continue  # Alternative receipt-only view of the same snapshot, never an additional sample.
        if row["venue"] not in ("wallex", "nobitex"):
            raise ValueError("unsupported study venue")
        at = timestamp(row["at"])
        if at > known:
            raise ValueError("study knowledge cannot precede a scheduled study slot")
        key = row["venue"], row["symbol"]
        _quote(row["symbol"])
        identity = (*key, iso(at))
        if identity in seen:
            raise ValueError("duplicate strict routing-study slot")
        seen.add(identity)
        groups[key]["scheduled"] += 1
        if row["valid"] == "True":
            groups[key]["valid"].append(_routing_observation(row, at))
    return {key: _routing_summary(key, group, known) for key, group in groups.items() if group["valid"]}


def _routing_observation(row, at):
    receipt, event = timestamp(row["ts_avail"]), timestamp(row["ts_event"])
    if any(not 0 <= (at - clock).total_seconds() <= 30 for clock in (receipt, event)):
        raise ValueError("strict routing-study row has an out-of-window clock")
    bid, ask = (exact(row[key], key, positive=True) for key in ("bid", "ask"))
    spread, bid_depth, ask_depth = (exact(row[key], key, positive=True) for key in ("spread_bp", "bid_depth", "ask_depth"))
    if not bid < ask or abs(spread - (ask - bid) * 20000 / (ask + bid)) > Decimal("0.000001"):
        raise ValueError("routing-study spread does not match its retained top prices")
    _check_levels(row["levels"], bid, ask, bid_depth, ask_depth)
    return {"at": iso(at), "received_at": iso(receipt), "event_at": iso(event), "spread": spread,
            "bid_depth": bid_depth, "ask_depth": ask_depth, "source_row_sha256": digest(row)}


def _check_levels(raw, bid, ask, bid_depth, ask_depth):
    try:
        levels = json.loads(raw, parse_float=str)
    except (ValueError, RecursionError) as error:
        raise ValueError("invalid retained study depth levels") from error
    if type(levels) is not list or len(levels) != 2:
        raise ValueError("retained depth requires two sides")
    for side, top, amount, descending in zip(levels, (bid, ask), (bid_depth, ask_depth), (True, False), strict=True):
        if type(side) is not list or not 1 <= len(side) <= 5:
            raise ValueError("retained depth requires one through five levels per side")
        parsed = []
        for pair in side:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError("invalid retained depth pair")
            parsed.append(tuple(exact(str(value), "retained depth", positive=True) for value in pair))
        prices = [pair[0] for pair in parsed]
        if prices[0] != top or prices != sorted(set(prices), reverse=descending):
            raise ValueError("retained depth top or level ordering mismatch")
        computed = sum(price * quantity for price, quantity in parsed)
        if abs(computed - amount) > max(Decimal("0.000000001"), amount * Decimal("0.000000000001")):
            raise ValueError("retained depth summary differs from its stored levels")


def _routing_summary(key, group, known):
    rows = group["valid"]
    venue, symbol = key
    return {"venue": venue, "symbol": symbol, "quote": _quote(symbol), "source_kind": "RETAINED_STRICT_TOP5_SUMMARY",
            "spread_bps": number(median(row["spread"] for row in rows)),
            "bid_depth_quote": number(median(row["bid_depth"] for row in rows)),
            "ask_depth_quote": number(median(row["ask_depth"] for row in rows)),
            "samples": len(rows), "scheduled_slots": group["scheduled"], "known_at": iso(known),
            "first_observed_at": min(row["at"] for row in rows), "last_observed_at": max(row["at"] for row in rows),
            "last_received_at": max(row["received_at"] for row in rows),
            "event_clock_basis": "LEGACY_EVENT_RECEIPT_ALIAS_UNPROVEN" if venue == "wallex" else "RETAINED_REPORTED_EVENT_TIME",
            "raw_frame_attested": False, "sample_rows_sha256": digest([row["source_row_sha256"] for row in rows]),
            "limitations": ["Strict and receipt-only views are not independent samples",
                            "Retained CSV summaries lack original raw-frame attestation",
                            "Displayed top-five depth is neither guaranteed fills nor persistent capacity"]}


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate study JSON field")
        value[key] = item
    return value


def _aggregate_rows(raw, known):
    def reject(_):
        raise ValueError("study JSON numbers must be finite")

    try:
        body = json.loads(raw, parse_float=str, parse_constant=reject, object_pairs_hook=_unique)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("invalid retained execution-study JSON") from error
    if type(body) is not dict or type(body.get("symbols")) is not list or not 1 <= len(body["symbols"]) <= 64:
        raise ValueError("execution-study symbols are missing or exceed their bound")
    generated = timestamp(body.get("generated_at"))
    if known < generated:
        raise ValueError("study knowledge cannot precede its generation time")
    result = {}
    for row in body["symbols"]:
        symbol = row.get("symbol") if type(row) is dict else None
        quote = _quote(symbol)
        count = integer(row.get("matched_pairs"), "matched study pairs", 1, 1_000_000)
        for venue in ("wallex", "nobitex"):
            key = venue, symbol
            if key in result:
                raise ValueError("duplicate execution-study symbol")
            spread = exact(str(row.get(venue + "_median_spread_bps")), "study spread", positive=True)
            depth = exact(str(row.get(venue + "_median_depth_quote")), "study depth", positive=True)
            result[key] = {"venue": venue, "symbol": symbol, "quote": quote, "source_kind": "RETAINED_AGGREGATE_SUMMARY",
                           "spread_bps": number(spread), "bid_depth_quote": number(depth), "ask_depth_quote": number(depth),
                           "samples": count, "scheduled_slots": None, "known_at": iso(known),
                           "first_observed_at": None, "last_observed_at": None, "last_received_at": None,
                           "generated_at": iso(generated), "event_clock_basis": "NOT_RETAINED_IN_AGGREGATE",
                           "raw_frame_attested": False, "sample_rows_sha256": digest(row),
                           "limitations": ["Aggregate median depth is applied symmetrically as a scenario assumption",
                                           "No per-snapshot or raw-frame history can be reconstructed",
                                           "All-in costs, savings and assumed account discounts are excluded"]}
    return result


def load_study(item):
    fields(item, "path sha256 format known_at")
    known = timestamp(item["known_at"])
    path, raw = read_pinned(item["path"], item["sha256"])
    if item["format"] == "VENUE_ROUTING_BOOKS_CSV":
        result = _routing_rows(raw, known)
    elif item["format"] == "VENUE_EXECUTION_COST_JSON":
        result = _aggregate_rows(raw, known)
    else:
        raise ValueError("unsupported retained venue study format")
    if not result:
        raise ValueError("study contains no usable symbol-specific measurements")
    return result, {"path": str(path), "sha256": item["sha256"], "bytes": len(raw), "format": item["format"],
                    "known_at": iso(known), "raw_frame_attested": False}
