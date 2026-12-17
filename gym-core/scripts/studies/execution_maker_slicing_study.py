"""Execution Microstructure Study: Child Slicing ($100/$250/$500 vs Sweep) & Maker Limit vs Taker."""
from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gym.research.studies.loaders import parse_depth_levels, walk_book_vwap

REPO_ROOT = Path(__file__).resolve().parents[3]
QUOTES_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "execution-maker-slicing-study.md"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "XAUTUSDT", "SOLUSDT", "XRPUSDT")


def _load_books(con: sqlite3.Connection, venue: str, symbol: str, limit: int = 3500) -> list[dict]:
    rows = con.execute(
        "SELECT bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes "
        "WHERE venue=? AND symbol=? ORDER BY id DESC LIMIT ?",
        (venue, symbol, limit),
    ).fetchall()
    books: list[dict] = []
    for b_s, a_s, bq_s, aq_s, dj in reversed(rows):
        fb, fa = float(b_s or 0), float(a_s or 0)
        if fb <= 0 or fa < fb:
            continue
        bids, asks = parse_depth_levels(dj, fb, fa, float(bq_s or 0), float(aq_s or 0), is_nobitex=(venue == "nobitex"))
        books.append({"bid": fb, "ask": fa, "mid": 0.5 * (fb + fa), "bids": bids, "asks": asks})
    return books


def _slicing_stats(books: list[dict]) -> tuple[list[str], str]:
    size_rows: list[str] = []
    for sz in (100.0, 250.0, 500.0, 1000.0, 3000.0):
        rts = []
        for bk in books:
            bv = walk_book_vwap(bk["bids"], sz)
            av = walk_book_vwap(bk["asks"], sz)
            if bv is not None and av is not None and bv > 0:
                rts.append(((av / bv) - 1.0) * 10000.0 + 26.0)
        fill_pct = 100.0 * len(rts) / max(len(books), 1)
        med = f"`{np.median(rts):.1f} bps`" if rts else "`N/A`"
        p90 = f"`{np.percentile(rts, 90):.1f} bps`" if rts else "`N/A`"
        size_rows.append(f"`${int(sz)}` | `{fill_pct:.1f}%` | {med} | {p90}")

    # Compare $3,000 single sweep vs 6x$500 and 12x$250 consecutive 1-min slices (ask vs arrival mid)
    sw_bps, s500_bps, s250_bps = [], [], []
    step = 15
    for i in range(0, max(len(books) - 12, 0), step):
        mid0 = books[i]["mid"]
        av_sw = walk_book_vwap(books[i]["asks"], 3000.0)
        if av_sw is not None:
            sw_bps.append((av_sw / mid0 - 1.0) * 10000.0 + 13.0)
        sl5 = [walk_book_vwap(books[i + k]["asks"], 500.0) for k in range(6)]
        if all(x is not None for x in sl5):
            s500_bps.append((float(np.mean(sl5)) / mid0 - 1.0) * 10000.0 + 13.0)
        sl12 = [walk_book_vwap(books[i + k]["asks"], 250.0) for k in range(12)]
        if all(x is not None for x in sl12):
            s250_bps.append((float(np.mean(sl12)) / mid0 - 1.0) * 10000.0 + 13.0)
    twap_summary = (
        f"Sweep `$3k`: `{np.median(sw_bps):.1f} bps` (`{len(sw_bps)}` windows) | "
        f"`6x$500`: `{np.median(s500_bps):.1f} bps` (`{len(s500_bps)}` windows) | "
        f"`12x$250`: `{np.median(s250_bps):.1f} bps` (`{len(s250_bps)}` windows)"
        if sw_bps and s500_bps and s250_bps
        else "Insufficient $3k sweep depth"
    )
    return size_rows, twap_summary


def _maker_vs_taker(books: list[dict], size_usdt: float, wait_bars: int, maker_bps: float, taker_bps: float) -> dict[str, float]:
    taker_costs, maker_costs, drifts = [], [], []
    filled = 0
    total = 0
    for i in range(0, max(len(books) - wait_bars - 1, 0), 3):
        b0 = books[i]
        av0 = walk_book_vwap(b0["asks"], size_usdt)
        if av0 is None:
            continue
        total += 1
        mid0 = b0["mid"]
        taker_c = (av0 / mid0 - 1.0) * 10000.0 + taker_bps
        taker_costs.append(taker_c)

        limit_px = b0["bid"]
        hit = any(books[j]["ask"] <= limit_px for j in range(i + 1, i + wait_bars + 1))
        if hit:
            filled += 1
            maker_costs.append((limit_px / mid0 - 1.0) * 10000.0 + maker_bps)
        else:
            b_end = books[i + wait_bars]
            av_end = walk_book_vwap(b_end["asks"], size_usdt) or b_end["ask"]
            m_end = (av_end / mid0 - 1.0) * 10000.0 + taker_bps
            maker_costs.append(m_end)
            drifts.append(m_end - taker_c)
    return {
        "n": float(total),
        "fill_pct": 100.0 * filled / max(total, 1),
        "taker_bps": float(np.mean(taker_costs)) if taker_costs else float("nan"),
        "maker_bps": float(np.mean(maker_costs)) if maker_costs else float("nan"),
        "unfilled_drift_bps": float(np.mean(drifts)) if drifts else 0.0,
    }


def main() -> None:
    lines = [
        "# Execution Microstructure Study: Child Slicing & Maker-vs-Taker Shortfall",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        "**Source:** `data/live/multi_venue_quotes.sqlite3` (last `3,500` consecutive ~60s L5 orderbooks per market)",
        "",
        "## 1. L5 Orderbook Capacity & `$3,000` Sweep vs TWAP Child Slicing",
        "",
        "| Market | Size | Two-Sided Fit | Median RT (`26 bps` fee) | p90 RT |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    twap_notes: list[str] = []
    maker_rows: list[str] = []

    with closing(sqlite3.connect(f"file:{QUOTES_DB}?mode=ro", uri=True)) as con:
        for venue in ("nobitex", "wallex"):
            for sym in SYMBOLS:
                books = _load_books(con, venue, sym, limit=3500)
                if len(books) < 50:
                    continue
                s_rows, twap = _slicing_stats(books)
                for sr in s_rows:
                    lines.append(f"| `{venue}:{sym}` | {sr} |")
                twap_notes.append(f"- **`{venue}:{sym}`** ({len(books)} books): {twap}")

                for wait_m in (5, 15, 30):
                    st_std = _maker_vs_taker(books, 250.0, wait_m, maker_bps=10.0, taker_bps=13.0)
                    st_disc = _maker_vs_taker(books, 250.0, wait_m, maker_bps=7.0, taker_bps=9.0)
                    save_std = st_std["taker_bps"] - st_std["maker_bps"]
                    save_disc = st_disc["taker_bps"] - st_disc["maker_bps"]
                    maker_rows.append(
                        f"| `{venue}:{sym}` | `{wait_m}m` | `{st_std['fill_pct']:.1f}%` | "
                        f"`{st_std['taker_bps']:.1f}` | `{st_std['maker_bps']:.1f}` (`{save_std:+.1f}`) | "
                        f"`{st_disc['maker_bps']:.1f}` (`{save_disc:+.1f}`) | `{st_std['unfilled_drift_bps']:+.1f}` |",
                    )

    lines.extend(["", "### One-Way `$3,000` Sweep vs Child Slicing (`13 bps` taker fee vs arrival mid)", *twap_notes, ""])
    lines.extend([
        "## 2. Passive Maker Limit (`bid_0`) + Taker Fallback vs Immediate Taker (`$250` BUY, one-way bps vs arrival mid)",
        "",
        "| Market | Wait | Fill Rate | Taker (`13bps`) | Maker+FB Std (`10/13`, `Save`) | Maker+FB Disc (`7/9`, `Save`) | Unfilled Adverse Drift |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        *maker_rows,
    ])
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
