import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import timedelta

from aiohttp.test_utils import TestClient, TestServer

from gym.adapters.candle_reader import load_keyed_candles, opening_candle_volumes
from gym.adapters.store import MarketDB, SegmentWriter
from gym.api.server import make_app
from gym.domain.model import InstrumentId, iso, parse_ts
from gym.domain.strategy import digest
from gym.services.collector import Collector
from gym.services.research_actions import research_action
from gym.services.rules import RuleService
from tests.support import START


def seed_reference_market(db, *, include_contract=True):
    symbol = "BTCUSDT"
    start = (START - timedelta(days=150)).replace(hour=0)
    day = timedelta(days=1)
    with db.c:
        db.c.execute("BEGIN IMMEDIATE")
        if include_contract:
            db.upsert_instrument(InstrumentId.wallex(symbol), {}, {
                "stepSize": 8, "tickSize": 2, "minQty": "0.00000001", "minNotional": "1",
            }, "synthetic", start)
        for offset in range(100):
            at, price = start + offset * day, 100 + offset * 2
            bar = {"t": at, "o": price, "h": price + 1, "l": price - 1, "c": price, "v": 1000}
            db.upsert_candles(symbol, "1d", [bar], at + day)
            db.upsert_candles(symbol, "1h", [bar], at + timedelta(hours=1))
    return iso(start + 100 * day)


def test_later_candle_corrections_preserve_dated_reference_replay_and_scenario(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c):
        cutoff = seed_reference_market(db)
        known_at = parse_ts(cutoff)
        day = known_at - timedelta(days=2)
        request = {"as_of": cutoff, "lookback_days": 10, "opening_liquidity_bps": 5000,
                   "opening_price_gap": {"at": iso(day), "drop_bps": 1500}}
        original = research_action(tmp_path, "reference-decision-audit", request, store="demo")
        revision = {"t": day, "o": 600, "h": 610, "l": 590, "c": 605, "v": 9000}
        for resolution in ("1h", "1d"):
            db.upsert_candles("BTCUSDT", resolution, [revision], known_at + timedelta(seconds=1))
        repeated = research_action(tmp_path, "reference-decision-audit", request, store="demo")

        old_volume = dict(opening_candle_volumes(db.c, "BTCUSDT", knowledge_as_of=known_at))
        latest_volume = dict(opening_candle_volumes(db.c, "BTCUSDT"))
        assert old_volume[iso(day)] == "1000" and latest_volume[iso(day)] == "9000"
        before = load_keyed_candles(db.c, "BTCUSDT", "1d", as_of=known_at, knowledge_as_of=known_at)
        latest = load_keyed_candles(db.c, "BTCUSDT", "1d", as_of=known_at)
        assert next(bar.close for bar in before if bar.ts_start == day) == 296
        assert next(bar.close for bar in latest if bar.ts_start == day) == 605
        assert original["audit"]["input_knowledge_cutoff"] == cutoff
        assert original["scenario"]["opening_liquidity_bps"] == 5000
        assert original["scenario"]["opening_price_gap"] == request["opening_price_gap"]
        assert repeated == original


def test_reference_desk_projects_queued_simulation_and_detects_frame_mismatch(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    cutoff = seed_reference_market(db)
    seg = SegmentWriter(tmp_path / "raw", db)
    col = Collector(db, seg, ["BTCUSDT"], demo=True)

    async def calculate(root, action, value, *, store, background):
        assert background
        return await asyncio.to_thread(research_action, root, action, value, store=store)

    monkeypatch.setattr("gym.services.research_jobs.calculate", calculate)

    async def check():
        token = {"X-Gym-Token": "tok"}
        jobs = tmp_path / "research-jobs.sqlite3"
        prefix = "/api/desk/reference/"
        async with TestClient(TestServer(make_app(col, RuleService(db), "tok", tmp_path / "runs"))) as client:
            assert (await client.get(prefix + "a" * 32)).status == 403
            assert (await client.get(prefix + "a" * 32, headers=token)).status == 404
            assert not jobs.exists()
            submitted = await client.post("/api/research/jobs", headers=token, json={
                "action": "reference-decision-audit",
                "value": {"as_of": cutoff, "lookback_days": 10, "opening_liquidity_bps": 0},
            })
            assert submitted.status == 202
            job = await submitted.json()
            endpoint = prefix + job["id"]

            async def completed():
                while True:
                    response = await client.get(endpoint, headers=token)
                    assert response.status == 200
                    state = await response.json()
                    if state["job_state"] not in {"QUEUED", "RUNNING"}:
                        return state
                    await asyncio.sleep(0.1)

            summary = await asyncio.wait_for(completed(), timeout=45)
            assert summary["job_state"] == "COMPLETED" and summary["read_only"]
            assert summary["funded_authority"] is False and summary["frames"], summary
            assert summary["scenario"]["opening_liquidity_bps"] == 0
            assert summary["scenario"]["stressed"]["metrics"]["fills"] == 0
            assert [day["baseline_frame_id"] for day in summary["scenario"]["decisions"]] == [
                row["frame_id"] for row in summary["frames"]
            ]
            frame_id = summary["frames"][-1]["frame_id"]
            frame_url = endpoint + "/frames/" + frame_id
            response = await client.get(frame_url, headers=token)
            assert response.status == 200
            frame = (await response.json())["frame"]
            assert frame["frame_id"] == frame_id and frame["journal_head"] == summary["ledger_head"]
            assert frame["decision_frame"]["header"]["ts_decision_ns"].isdigit()
            assert response.headers["Cache-Control"] == "no-store"
            account = await client.get(endpoint + "/account", headers=token)
            assert account.status == 200
            assert (await account.json())["account"]["head"] == summary["ledger_head"]
            assert (await client.get(endpoint + "/frames/" + "f" * 64, headers=token)).status == 404
            incident_url = frame_url + "/incident"
            assert (await client.get(incident_url)).status == 403
            hidden = "SYNTHETIC_PRIVATE_MATERIAL"
            with closing(sqlite3.connect(jobs)) as sql, sql:
                saved = json.loads(sql.execute("SELECT outcome_json FROM research_jobs WHERE id=?", (job["id"],)).fetchone()[0])
                saved["store"] = hidden
                saved["audit"]["transitions"][-1]["intents"] = [
                    {"status": "SETTLED", "risk": {"reason": "WITHIN_LIMITS", "debug": hidden}},
                    {"status": hidden, "risk": {"reason": hidden}, "client_order_id": hidden},
                ]
                sql.execute("UPDATE research_jobs SET outcome_json=? WHERE id=?", (json.dumps(saved), job["id"]))
            response = await client.get(incident_url, headers=token)
            assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
            assert hidden not in await response.text()
            bundle = (await response.json())["bundle"]
            assert bundle["decision"]["frame_id"] == frame_id and bundle["decision"]["at"] == frame["at"]
            assert bundle["journal_head"] == frame["journal_head"]
            assert bundle["order_outcomes"] == {"SETTLED": 1, "UNCLASSIFIED": 1}
            assert bundle["risk_outcomes"] == {"WITHIN_LIMITS": 1, "UNCLASSIFIED": 1}
            assert bundle.pop("bundle_sha256") == digest(bundle)
            with closing(sqlite3.connect(jobs)) as sql, sql:
                saved["audit"]["transitions"][-1]["decision_frame"]["header"]["ingestion_watermark_seq"] += 1
                sql.execute("UPDATE research_jobs SET outcome_json=? WHERE id=?", (json.dumps(saved), job["id"]))
            assert (await client.get(frame_url, headers=token)).status == 503
            assert (await client.get(incident_url, headers=token)).status == 503

    try:
        asyncio.run(check())
    finally:
        seg.close()
        db.c.close()
