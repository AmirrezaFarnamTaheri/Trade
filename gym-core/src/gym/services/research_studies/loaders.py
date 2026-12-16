"""Read-only OHLCV, funding, and L5 order-book loaders for offline research studies."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from datetime import UTC, datetime
from pathlib import Path


def ts_to_date(stamp_raw: str) -> str:
    val = int(stamp_raw)
    sec = val / 1e6 if val > 1e14 else val / 1e3
    return datetime.fromtimestamp(sec, UTC).strftime("%Y-%m-%d")


def load_binance_ohlcv(binance_dir: Path, sym: str) -> dict[str, tuple[float, float, float, float, float]]:
    """Return {YYYY-MM-DD: (open, high, low, close, volume)} from binance-public/1d zips."""
    out: dict[str, tuple[float, float, float, float, float]] = {}
    for zpath in sorted((binance_dir / "1d").glob(f"{sym}-1d-*.zip")):
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                for row in csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    fo, fh, fl, fc, fv = float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])
                    if fo > 0 and fh >= fl > 0 and fc > 0:
                        out[ts_to_date(row[0])] = (fo, fh, fl, fc, fv)
    return out


def load_binance_funding(binance_dir: Path, sym: str) -> dict[str, float]:
    """Return {YYYY-MM-DD: daily_sum_funding_rate} from binance-public/funding zips."""
    daily: dict[str, float] = {}
    for zpath in sorted((binance_dir / "funding").glob(f"{sym}-fundingRate-*.zip")):
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                for row in csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    d = ts_to_date(row[0])
                    daily[d] = daily.get(d, 0.0) + float(row[-1])
    return daily


def load_wallex_ohlcv(con: sqlite3.Connection, sym: str) -> dict[str, tuple[float, float, float, float, float]]:
    """Return {YYYY-MM-DD: (open, high, low, close, volume)} for Wallex 1d candles."""
    rows = con.execute(
        "SELECT t, o, h, l, c, v FROM venue_candles WHERE instrument_id=? AND resolution='1d' "
        "AND o IS NOT NULL AND h IS NOT NULL AND l IS NOT NULL AND c IS NOT NULL ORDER BY t",
        ("wallex:" + sym,),
    ).fetchall()
    out: dict[str, tuple[float, float, float, float, float]] = {}
    for t_s, o_s, h_s, l_s, c_s, v_s in rows:
        fo, fh, fl, fc = float(o_s), float(h_s), float(l_s), float(c_s)
        fv = float(v_s) if v_s is not None else 0.0
        if fo > 0 and fh >= fl > 0 and fc > 0:
            out[t_s[:10]] = (fo, fh, fl, fc, fv)
    return out


def parse_depth_levels(
    depth_json: str | None,
    bid: float,
    ask: float,
    bid_qty: float,
    ask_qty: float,
    *,
    is_nobitex: bool,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Parse L5 depth JSON into sorted (bids_desc, asks_asc) with top-of-book fallback."""
    fb_bids = [(bid, bid_qty)] if bid_qty > 0 else []
    fb_asks = [(ask, ask_qty)] if ask_qty > 0 else []
    if not depth_json:
        return fb_bids, fb_asks
    try:
        raw = json.loads(depth_json)
    except (ValueError, TypeError):
        return fb_bids, fb_asks
    if isinstance(raw, list) and len(raw) == 2:
        rb, ra = raw[0] or [], raw[1] or []
    elif isinstance(raw, dict):
        key_b, key_a = ("bids", "asks") if is_nobitex else ("bid", "ask")
        rb = raw.get(key_b) or raw.get("bids") or []
        ra = raw.get(key_a) or raw.get("asks") or []
    else:
        return fb_bids, fb_asks
    def _lvl(x: object) -> tuple[float, float]:
        return (float(x["price"]), float(x["quantity"])) if isinstance(x, dict) else (float(x[0]), float(x[1]))

    bids = [p for p in (_lvl(x) for x in rb) if p[0] > 0 and p[1] > 0]
    asks = [p for p in (_lvl(x) for x in ra) if p[0] > 0 and p[1] > 0]
    bids.sort(key=lambda x: x[0], reverse=True)
    asks.sort(key=lambda x: x[0])
    return (bids or fb_bids), (asks or fb_asks)


def walk_book_vwap(levels: list[tuple[float, float]], target_usdt: float) -> float | None:
    """Walk orderbook levels for target_usdt; return VWAP or None if depth is insufficient."""
    rem = target_usdt
    base = 0.0
    for px, qty in levels:
        if px <= 0 or qty <= 0:
            continue
        lvl_u = px * qty
        if lvl_u >= rem:
            base += rem / px
            rem = 0.0
            break
        base += qty
        rem -= lvl_u
    return (target_usdt / base) if (rem <= 1e-6 and base > 0) else None
