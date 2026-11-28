"""Public lead-market observations saved with receipt-time availability."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from urllib.request import urlopen

from ..domain.model import iso

BYBIT_TICKERS = "https://api.bybit.com/v5/market/tickers?category="
SYMBOLS = frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT", "XAUTUSDT"})


def _number(row, key, *, positive=True):
    value = Decimal(row[key])
    if not value.is_finite() or (positive and value <= 0):
        raise ValueError(f"invalid {key}")
    return value


def normalize_bybit_tickers(payload, category, received):
    if category not in {"spot", "linear"} or payload["retCode"] != 0:
        raise ValueError("unsuccessful ticker response")
    result = payload["result"]
    if result["category"] != category or received.utcoffset() is None:
        raise ValueError("ticker category or receipt timezone invalid")
    source_time = datetime.fromtimestamp(payload["time"] / 1000, UTC)
    if source_time > received:
        raise ValueError("exchange response timestamp is ahead of receipt")
    return [_observation(row, category, source_time, received) for row in result["list"]
            if row["symbol"] in SYMBOLS]


def _observation(row, category, source_time, received):
    bid = _number(row, "bid1Price")
    ask = _number(row, "ask1Price")
    if bid > ask:
        raise ValueError("crossed reference ticker")
    fields = {"bid": str(bid), "ask": str(ask), "mid": str((bid + ask) / 2)}
    if category == "linear":
        mark = _number(row, "markPrice")
        index = _number(row, "indexPrice")
        interest = _number(row, "openInterest", positive=False)
        if interest < 0:
            raise ValueError("negative open interest")
        fields.update(mark=str(mark), index=str(index), basis=str(mark / index - 1),
                      funding=str(_number(row, "fundingRate", positive=False)),
                      open_interest=str(interest))
    return {"venue": "bybit", "market": category, "symbol": row["symbol"],
            "response_time": iso(source_time), "ts_avail": iso(received), **fields}


def collect_bybit_tickers(category):
    """Fetch one public snapshot. Nothing here creates orders or changes a market account."""
    if category not in {"spot", "linear"}:
        raise ValueError("unsupported reference market")
    with urlopen(BYBIT_TICKERS + category, timeout=8) as response:
        raw = response.read(2_000_001)
    received = datetime.now(UTC)
    if len(raw) > 2_000_000:
        raise ValueError("ticker payload exceeds byte budget")
    return normalize_bybit_tickers(json.loads(raw), category, received)
