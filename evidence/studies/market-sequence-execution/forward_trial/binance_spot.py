"""Read-only public Binance input capture for the weekly paper protocol."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from low_turnover import policies
from strategy_features import forward_scores

PUBLIC = "https://data-api.binance.vision"
DAY_MS = 86_400_000
HISTORY_START = datetime(2021, 1, 1, tzinfo=UTC)
FEE_RATE = "0.001"
FEE_SOURCE = "https://www.binance.com/en/fee/trading"
QUOTE_FETCH_LIMIT_MS = 2000


class MarketUnavailable(ValueError):
    def __init__(self, path, reason, status=None):
        super().__init__(f"{path}: {reason}")
        self.path, self.reason, self.status = path, reason, status


def public_get(path, **params):
    query = "?" + urlencode(params) if params else ""
    try:
        with urlopen(PUBLIC + path + query, timeout=8) as response:
            return json.load(response)
    except HTTPError as error:
        reason = "RESTRICTED_LOCATION" if error.code == 451 else "HTTP_ERROR"
        raise MarketUnavailable(path, reason, error.code) from error
    except (URLError, TimeoutError, OSError) as error:
        raise MarketUnavailable(path, type(error).__name__) from error


def positive(value):
    value = Decimal(str(value))
    if not value.is_finite() or value <= 0:
        raise ValueError("Expected finite positive market value")
    return value


def parse_market_rules(row):
    if (
        row["quoteAsset"] != "USDT"
        or row["status"] != "TRADING"
        or not row["isSpotTradingAllowed"]
    ):
        raise ValueError("Market is not open for USDT spot trading")
    if "MARKET" not in row["orderTypes"]:
        raise ValueError("Market order type is unavailable")
    filters = {item["filterType"]: item for item in row["filters"]}
    lot = filters["LOT_SIZE"]
    market = filters.get("MARKET_LOT_SIZE", {})
    steps = [positive(lot["stepSize"])]
    if Decimal(market.get("stepSize", "0")):
        steps.append(positive(market["stepSize"]))
    step = max(steps)
    if step > 1 or step != Decimal(1).scaleb(step.normalize().as_tuple().exponent):
        raise ValueError("Unsupported lot increment for precision-based planner")
    if any(step % candidate for candidate in steps):
        raise ValueError("Incompatible market lot increments")
    minima = [positive(lot["minQty"])]
    maxima = [positive(lot["maxQty"])]
    if Decimal(market.get("minQty", "0")):
        minima.append(positive(market["minQty"]))
    if Decimal(market.get("maxQty", "0")):
        maxima.append(positive(market["maxQty"]))
    minimum_notional, maximum_notional = Decimal(0), None
    old, new = filters.get("MIN_NOTIONAL", {}), filters.get("NOTIONAL", {})
    if old.get("applyToMarket"):
        minimum_notional = positive(old["minNotional"])
    if new.get("applyMinToMarket"):
        minimum_notional = max(minimum_notional, positive(new["minNotional"]))
    if new.get("applyMaxToMarket"):
        maximum_notional = positive(new["maxNotional"])
    if min(maxima) < max(minima) or (
        maximum_notional is not None and maximum_notional < minimum_notional
    ):
        raise ValueError("Inconsistent market quantity or notional limits")
    return {
        "qty_decimals": max(0, -step.normalize().as_tuple().exponent),
        "qty_step": str(step.normalize()),
        "min_qty": str(max(minima)),
        "max_qty": str(min(maxima)),
        "min_notional": str(minimum_notional),
        "max_notional": None if maximum_notional is None else str(maximum_notional),
        "price_tick": str(positive(filters["PRICE_FILTER"]["tickSize"])),
        "notional_filters": {
            name: filters[name]
            for name in ("MIN_NOTIONAL", "NOTIONAL")
            if name in filters
        },
    }


def read_market_rules(symbols, get):
    reply = get(
        "/api/v3/exchangeInfo", symbols=json.dumps(symbols, separators=(",", ":"))
    )
    rows = {row["symbol"]: row for row in reply["symbols"]}
    if len(reply["symbols"]) != len(symbols) or set(rows) != set(symbols):
        raise ValueError("Symbol rules do not match the declared universe")
    return {symbol: parse_market_rules(rows[symbol]) for symbol in symbols}


def closed_day_context(symbol, cutoff, get):
    cutoff_ms = int(cutoff.timestamp()) * 1000
    end = cutoff_ms // DAY_MS * DAY_MS
    start = int(HISTORY_START.timestamp()) * 1000
    closes = []
    for batch_start in range(start, end, 1000 * DAY_MS):
        batch_end = min(end, batch_start + 1000 * DAY_MS)
        expected = range(batch_start, batch_end, DAY_MS)
        bars = get(
            "/api/v3/klines",
            symbol=symbol,
            interval="1d",
            startTime=batch_start,
            endTime=batch_end - 1,
            limit=len(expected),
        )
        if [row[0] for row in bars] != list(expected):
            raise MarketUnavailable(
                "/api/v3/klines", f"MISSING_OR_UNORDERED_DAYS_{symbol}"
            )
        for row in bars:
            if row[6] != row[0] + DAY_MS - 1 or row[6] >= end or int(row[8]) < 1:
                raise ValueError(f"Unclosed or empty daily bar for {symbol}")
            closes.append(float(positive(row[4])))
    if len(closes) < 181:
        raise ValueError("Insufficient closed candles for the longest strategy")
    time = np.arange(start // 1000, end // 1000 + 1, DAY_MS // 1000)
    targets, _ = policies({"time": time, "recent": np.r_[np.nan, closes]})
    experts = [
        0.0,
        *(
            float(forward_scores(targets[name])[-1])
            for name in ("weekly_buffer", "weekly_consensus", "monthly_volatility")
        ),
    ]
    return {
        "closed_days": len(closes),
        "last_bar_closed_at": datetime.fromtimestamp(end / 1000, UTC).isoformat(),
        "last_close": str(closes[-1]),
        "experts": experts,
    }


def capture_books(symbols, get, clock, ticks):
    started = clock()
    before = ticks()
    rows = get(
        "/api/v3/ticker/bookTicker", symbols=json.dumps(symbols, separators=(",", ":"))
    )
    received = clock()
    elapsed_ms = int((ticks() - before) * 1000)
    if elapsed_ms > QUOTE_FETCH_LIMIT_MS or received < started:
        raise MarketUnavailable("/api/v3/ticker/bookTicker", "QUOTE_FETCH_TOO_SLOW")
    if len(rows) != len(symbols) or {row["symbol"] for row in rows} != set(symbols):
        raise ValueError("Book quotes do not match the declared universe")
    quotes = {}
    for row in rows:
        bid, ask = positive(row["bidPrice"]), positive(row["askPrice"])
        if bid >= ask:
            raise ValueError("Expected a positive spread")
        quotes[row["symbol"]] = {
            "bid": str(bid),
            "ask": str(ask),
            "bid_qty": str(positive(row["bidQty"])),
            "ask_qty": str(positive(row["askQty"])),
        }
    return {
        "request_started_at": started.isoformat(),
        "received_at": received.isoformat(),
        "roundtrip_ms": elapsed_ms,
        "exchange_event_time": None,
        "quotes": quotes,
    }


@dataclass(frozen=True)
class Capture:
    server_time: datetime
    rules: dict
    context: dict
    book: dict


def capture(
    symbols, *, get=public_get, clock=lambda: datetime.now(UTC), ticks=monotonic
):
    server = datetime.fromtimestamp(get("/api/v3/time")["serverTime"] / 1000, UTC)
    if abs(clock() - server) > timedelta(seconds=10):
        raise MarketUnavailable("/api/v3/time", "SERVER_CLOCK_OUTSIDE_TOLERANCE")
    rules = read_market_rules(symbols, get)
    context = {symbol: closed_day_context(symbol, server, get) for symbol in symbols}
    book = capture_books(symbols, get, clock, ticks)
    return Capture(server, rules, context, book)
