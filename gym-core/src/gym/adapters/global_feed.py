"""Public lead-market tickers with separate response and receipt clocks."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from urllib.request import urlopen

from ..domain.model import iso

BYBIT_TICKERS = "https://api.bybit.com/v5/market/tickers"
BYBIT_MARKETS = ("spot", "linear")
MAX_TICKER_BYTES = 2_000_000
SYMBOLS = frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT", "XAUTUSDT"})


def _number(row, key, *, positive=True):
    raw = row[key]
    if type(raw) is not str or len(raw) > 64:
        raise ValueError(f"invalid {key}")
    value = Decimal(raw)
    if not value.is_finite() or (positive and value <= 0):
        raise ValueError(f"invalid {key}")
    return value


def normalize_bybit_tickers(payload, category, received):
    if category not in BYBIT_MARKETS or type(payload["retCode"]) is not int or payload["retCode"] != 0:
        raise ValueError("unsuccessful ticker response")
    result = payload["result"]
    if result["category"] != category or received.utcoffset() is None:
        raise ValueError("ticker category or receipt timezone invalid")
    stamp = payload["time"]
    if type(stamp) is not int or stamp <= 0:
        raise ValueError("invalid ticker response clock")
    source_time = datetime.fromtimestamp(stamp // 1000, UTC).replace(microsecond=stamp % 1000 * 1000)
    if source_time > received:
        raise ValueError("exchange response timestamp is ahead of receipt")
    seen, observations = set(), []
    for row in result["list"]:
        symbol = row["symbol"]
        if symbol not in SYMBOLS:
            continue
        if symbol in seen:
            raise ValueError("duplicate ticker for a monitored symbol")
        seen.add(symbol)
        fields = _ticker_fields(row, category)
        if fields:
            observations.append({"venue": "bybit", "market": category, "symbol": symbol,
                                 "response_time": iso(source_time), "ts_avail": iso(received), **fields})
    return observations


def _quote(row):
    bid, ask = _number(row, "bid1Price"), _number(row, "ask1Price")
    if bid > ask:
        raise ValueError("crossed reference ticker")
    return {"bid": str(bid), "ask": str(ask), "mid": str((bid + ask) / 2)}


def _mark(row):
    mark, index = _number(row, "markPrice"), _number(row, "indexPrice")
    return {"mark": str(mark), "index": str(index), "basis": str(mark / index - 1)}


def _funding(row):
    return {"funding": str(_number(row, "fundingRate", positive=False))}


def _interest(row):
    reported = _number(row, "openInterest", positive=False)
    if reported < 0:
        raise ValueError("negative open interest")
    return {"open_interest": str(reported)}


def _ticker_fields(row, category):
    fields = {}
    groups = (_quote,)
    if category == "linear":
        groups += (_mark, _funding, _interest)
    for parse in groups:
        try:
            fields.update(parse(row))
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue
    return fields


async def bybit_ticker_text(session, category):
    if category not in BYBIT_MARKETS:
        raise ValueError("unsupported reference market")
    raw = bytearray()
    async with session.get(BYBIT_TICKERS, params={"category": category}, allow_redirects=False) as response:
        response.raise_for_status()
        if response.status != 200:
            raise ValueError(f"unexpected Bybit ticker response status {response.status}")
        async for chunk in response.content.iter_chunked(65_536):
            raw.extend(chunk)
            if len(raw) > MAX_TICKER_BYTES:
                raise ValueError("ticker payload exceeds byte budget")
    return raw.decode("utf-8")


def collect_bybit_tickers(category):
    """Fetch one public snapshot. Nothing here creates orders or changes a market account."""
    if category not in BYBIT_MARKETS:
        raise ValueError("unsupported reference market")
    with urlopen(f"{BYBIT_TICKERS}?category={category}", timeout=8) as response:
        raw = response.read(MAX_TICKER_BYTES + 1)
    received = datetime.now(UTC)
    if len(raw) > MAX_TICKER_BYTES:
        raise ValueError("ticker payload exceeds byte budget")
    return normalize_bybit_tickers(json.loads(raw), category, received)
