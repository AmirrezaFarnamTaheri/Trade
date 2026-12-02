"""Quote-side subminute holding-period replay across afternoon and evening blocks."""
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from flow import run as flow
from candle_study import OUT,ROOT


def main():
    with (OUT/"intraday_spans.csv").open() as f:
        selected={r["date"] for r in csv.DictReader(f) if r["selected"]=="1"}
    db=sqlite3.connect(f"file:{(ROOT/'data/live/market.db').as_posix()}?mode=ro",uri=True)
    db.execute("begin")
    rows=[];stats=Counter();digest=hashlib.sha256()
    dense=[];dense_stats=Counter();dense_digest=hashlib.sha256()
    flow.HORIZONS=(5,15,30)
    for day in range(2,26):
        for hour in (12,18):
            ts=datetime(2026,11,day,hour,tzinfo=UTC).timestamp()
            for symbol in flow.MARKETS:
                rows.extend(flow.read_session(db,symbol,ts,stats,digest))
                if flow.iso(ts)[:10] in selected:
                    dense.extend(flow.read_session(db,symbol,ts,dense_stats,dense_digest,decision_step=5))
    db.close()
    results=[]
    for group in ("all","selected","remaining"):
        block=[r for r in rows if group=="all" or (r["day"] in selected)==(group=="selected")]
        for h in flow.HORIZONS:
            for signal in flow.SIGNALS:
                results.append(dict(group=group,**flow.evaluate(block,h,signal)))
    dense_results=[flow.evaluate(dense,h,s) for h in flow.HORIZONS for s in flow.SIGNALS]
    (OUT/"seconds.json").write_text(json.dumps(dict(stats=stats,digest=digest.hexdigest(),results=results,
        dense_stats=dense_stats,dense_results=dense_results,dense_digest=dense_digest.hexdigest()),indent=2))


if __name__=="__main__":main()
