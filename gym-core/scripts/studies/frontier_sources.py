"""Event availability, hourly microstructure and delayed international daily features."""

import csv
import sqlite3
import zipfile
from contextlib import closing
from functools import lru_cache

import duckdb
import numpy as np
from campaign import ROOT
from opportunity_study import DATA, OUT, START, T, universe

BASE = ROOT / "frontier"
BASE.mkdir(parents=True, exist_ok=True)
US = 3600000000


def micro():
    ids = {v + ":" + s for v, s in universe()}
    with closing(
        sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        parts = db.execute(
            "select partition_id, table_name,instrument_id from market_history_partitions where observations>0 and table_name in ('book_top','trades') and starts_at<'2026-12-12'"
        ).fetchall()
    with duckdb.connect() as con:
        con.execute("set threads=2")
        con.execute("set memory_limit='1GB'")
        cols = ["instrument", "hour", "kind", "n", "spread", "pressure", "signed_flow"]
        with (OUT / "frontier-micro.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for table, expr, where in [
                (
                    "book_top",
                    "avg(2.0*(ask_int-bid_int)/(ask_int+bid_int)),avg((bid_qty_int-ask_qty_int)*1.0/(bid_qty_int+ask_qty_int)),NULL",
                    "ask_int>bid_int and bid_int>0 and bid_qty_int>0 and ask_qty_int>0 and coalesce(flags_text,'') not like '%STALE%'",
                ),
                (
                    "trades",
                    "NULL,NULL,sum(if(aggressor_text='BUY',qty_int,-qty_int))*1.0/sum(qty_int)",
                    "qty_int>0 and aggressor_text in ('BUY','SELL')",
                ),
            ]:
                paths = [
                    str(DATA / "live/market-history" / part / (table + ".parquet"))
                    for part, t, k in parts
                    if t == table and k in ids
                ]
                print(table, len(paths), flush=True)
                if not paths:
                    continue
                rows = con.execute(
                    f"""select instrument_id_text,ts_avail_int//{US}-{START}+1 as hour_id,'{table}',count(*),{expr}
                    from read_parquet(?) where {where} and ts_avail_int >= {START * US} and ts_avail_int < {(START + len(T) - 1) * US}
                    group by 1,2 order by 1,2""",
                    [paths],
                ).fetchall()
                w.writerows(rows)
                print(len(rows), flush=True)
            with closing(
                sqlite3.connect(
                    (DATA / "live/multi_venue_quotes.sqlite3").as_uri() + "?mode=ro",
                    uri=True,
                )
            ) as db:
                for (
                    s,
                    t,
                    n,
                    spread,
                    q,
                ) in db.execute(f"""select symbol,unixepoch(ts_avail)/3600-{START}+1,count(*),avg(spread_bps/10000.0),avg((bid_qty-ask_qty)*1.0/(bid_qty+ask_qty))
                    from venue_quotes where venue='nobitex' and bid_qty*1.0>0 and ask_qty*1.0>0 and ask*1.0>bid*1.0 and ts_avail<'2026-12-12' group by 1,2"""):
                    if "nobitex:" + s in ids and 0 <= t < len(T):
                        w.writerow(["nobitex:" + s, t, "quote", n, spread, q, None])


def micro_arrays():
    out = {}
    with (OUT / "frontier-micro.csv").open() as f:
        for row in csv.DictReader(f):
            k = row["instrument"]
            if k not in out:
                out[k] = np.full((len(T), 3), np.nan)
            a = out[k]
            t = int(row["hour"])
            if row["kind"] == "trades":
                a[t, 2] = float(row["signed_flow"])
            elif row["kind"] == "book_top" or not np.isfinite(a[t, 0]):
                a[t, :2] = [float(row["spread"]), float(row["pressure"])]
    return out


def available(close_time):
    # Allow an extra hour after the close for publication.
    micros = int(close_time)
    if micros < 10**14:
        micros *= 1000
    return micros // US + 2 - START


@lru_cache(None)
def international(symbol):
    base = symbol.removesuffix("TMN").removesuffix("USDT")
    result = np.full((len(T), 5), np.nan, dtype="f")
    if not base or not base.isalnum():
        return result
    for path in sorted(
        (DATA / "binance-public/1d").glob(f"{base}USDT-1d-202[56]-*.zip")
    ):
        if path.name[-11:-4] < "2025-12":
            continue
        with zipfile.ZipFile(path) as z:
            for r in csv.reader(z.read(z.namelist()[0]).decode().splitlines()):
                if not r[0].isdigit():
                    continue
                t = available(r[6])
                if t >= len(T) or t + 24 <= 0:
                    continue
                o, high, low, close, volume = map(float, r[1:6])
                if min(o, low, close, volume) <= 0:
                    continue
                result[max(0, t) : t + 24] = [
                    np.log(close / o),
                    np.log(high / low),
                    2 * float(r[9]) / volume - 1,
                    np.log1p(float(r[7])),
                    np.log1p(float(r[8])),
                ]
    return result


if __name__ == "__main__":
    micro()
