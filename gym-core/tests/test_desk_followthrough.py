"""Independent failure fixtures for Desk evidence, export, clocks and pagination."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from gym.adapters.store import SegmentWriter
from gym.api import offline_reviews
from gym.api.server import make_app
from gym.domain.assisted_ticket import prepare_preview
from gym.domain.portfolio.meta_allocator import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
)
from gym.domain.strategy import digest
from gym.services.collector import Collector
from gym.services.forward.dashboard_charts_js import DASHBOARD_JS_STUDIES
from gym.services.forward.research_dashboard import _query_latest_venue_spreads
from gym.services.offline_review_journal import OfflineReviewJournal
from gym.services.rules import RuleService
from gym.services.trading.desk_projections import (
    build_operations_projection,
    build_strategies_projection,
    run_counterfactual_twins,
    sanitize_incident_bundle,
)
from tests.support import market_db, quote_history

NOW = datetime(2026, 11, 1, 8, 0, 10, tzinfo=UTC)


def test_catalog_modes_execute_and_unobserved_integration_is_not_verified():
    catalog = build_strategies_projection()
    assert set(catalog["meta_allocator_paradigms"]) == {mode.value for mode in AllocationParadigm}
    allocator = MetaAllocator(("a", "b"))
    streams = (SpecialistStreamRecord("a", (.01, -.01, .02)),
               SpecialistStreamRecord("b", (-.01, .02, .01)))
    for mode in catalog["meta_allocator_paradigms"]:
        result = allocator.allocate(streams=streams, qualified_engines={"a", "b"},
                                    available_engines={"a", "b"}, paradigm=AllocationParadigm(mode))
        assert result.paradigm.value == mode
    assert all(row["qualification"]["operational_integration"] == "IMPLEMENTED"
               and row["runtime_evidence"] is None and not row["eligible_for_custody_consideration"]
               for row in catalog["specialists"])
    margin = build_operations_projection(None, None)["hedged_margin"]
    assert margin["paper_readiness"] == "UNKNOWN" and margin["runtime_evidence"] is None
    assert margin["ws8a_paper_ready"] is None


def test_incident_export_omits_arbitrary_fields_and_cannot_self_assert_authority():
    payload = {
        "client_secret": "canary-A", "access_token": "canary-B",
        "nested": [{"X-API-Key": "canary-C", "refresh-token": "canary-D"}],
        "Authorization": "canary-E", "note": "canary-F unrecognizable free text",
        "canary-secret-in-field-name": "anything", "funded_authority": True,
        "custody_state": "ARMED", "schema": "trusted",
    }
    bundle = sanitize_incident_bundle(payload)
    serialized = json.dumps(bundle)
    assert "canary" not in serialized and "ARMED" not in serialized
    assert bundle["schema"] == "tradinggym-incident-bundle/2"
    assert bundle["funded_authority"] is False and bundle["free_text_included"] is False
    assert bundle["request_fields_omitted"] == len(payload)
    expected = {key: value for key, value in bundle.items() if key != "bundle_sha256"}
    assert bundle["bundle_sha256"] == digest(expected)


def test_twins_disclose_all_effective_assumptions_and_no_market_lineage():
    result = run_counterfactual_twins({})
    assert result["mode"] == "ILLUSTRATIVE_ARITHMETIC"
    assert result["evidence_status"] == "SYNTHETIC_ASSUMPTIONS"
    assert result["data_lineage"] is None and result["baseline_net_bps"] == 12
    assert result["assumptions"]["gross_edge_bps"] == 18
    assert result["assumptions"]["cost_bps"] == 6
    assert set(result["defaulted_inputs"]) == set(result["assumptions"]) | {"stress." + k for k in result["stress_inputs"]}
    changed = run_counterfactual_twins({"gross_edge_bps": 10, "risk_overlay_save_bps": 8})
    assert changed["assumptions"]["risk_overlay_save_bps"] == 8
    assert "risk_overlay_save_bps" not in changed["defaulted_inputs"]
    assert changed["assumptions_sha256"] != result["assumptions_sha256"]


@pytest.mark.parametrize("payload", [
    {"stress": []}, {"stress": {"venue_outage": "false"}},
    {"stress": {"delay_bars": 1.5}}, {"gross_edge_bps": True},
    {"cost_bps": float("nan")},
])
def test_twins_reject_ambiguous_or_nonfinite_inputs(payload):
    with pytest.raises((ValueError, TypeError)):
        run_counterfactual_twins(payload)


def _venue_db():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE venue_quotes(id INTEGER PRIMARY KEY,venue TEXT,symbol TEXT,bid TEXT,ask TEXT,spread_bps TEXT,ts_avail TEXT,ts_event TEXT)")
    return con


def _quotes(con, *, nbx_at=NOW, wlx_at=NOW, nbx_bid="99", nbx_ask="101", event=None):
    con.execute("DELETE FROM venue_quotes")
    for i, venue, bid, ask, at in [(1, "nobitex", nbx_bid, nbx_ask, nbx_at), (2, "wallex", "199", "201", wlx_at)]:
        con.execute("INSERT INTO venue_quotes VALUES(?,?,?,?,?,?,?,?)",
                    (i, venue, "BTCUSDT", bid, ask, "fake-unused-spread", at.isoformat(), event))


def test_venue_basis_requires_valid_comparable_receipt_times_and_preserves_clocks():
    with _venue_db() as con:
        _quotes(con)
        row, = _query_latest_venue_spreads(con, as_of=NOW)
        assert row["nbx_vs_wlx_basis_bps_exact"] == "-5000.00"
        assert row["comparison_status"] == "COMPARABLE_RECEIPT_TIMES"
        assert row["nbx_observation"]["available_at"] == NOW.isoformat()
        assert row["nbx_spread_bps"] == 200 and row["wlx_spread_bps"] == 100
        for kwargs, expected in [
            ({"nbx_at": NOW - timedelta(days=365)}, "STALE_RECEIPT"),
            ({"nbx_at": NOW + timedelta(seconds=1)}, "FUTURE_RECEIPT"),
            ({"nbx_bid": "NaN"}, "INVALID_QUOTE"),
            ({"nbx_bid": "102"}, "INVALID_QUOTE"),
            ({"event": (NOW - timedelta(days=1)).isoformat()}, "STALE_EVENT"),
        ]:
            _quotes(con, **kwargs)
            row, = _query_latest_venue_spreads(con, as_of=NOW)
            assert row["nbx_vs_wlx_basis_bps"] is None
            assert row["nbx_observation"]["status"] == expected
        _quotes(con, nbx_at=NOW - timedelta(seconds=31))
        row, = _query_latest_venue_spreads(con, as_of=NOW)
        assert row["comparison_status"] == "EXCESSIVE_SKEW"
        assert row["nbx_vs_wlx_basis_bps"] is None
        for exponent in [1000, 1000000]:
            _quotes(con, nbx_bid=f"1e{exponent}", nbx_ask=f"2e{exponent}")
            row, = _query_latest_venue_spreads(con, as_of=NOW)
            assert row["comparison_status"] == "UNUSABLE_QUOTE"
            assert row["nbx_vs_wlx_basis_bps"] is None


def _preview(sequence):
    return prepare_preview(
        symbol="BTCUSDT", side="BUY", intent="ENTRY", quantity="0.01",
        bid="100", ask="101", worst_price="103", fee_rate="0.002",
        operator_quote_cap="2", available_quote="2", available_base="0", minimum_quote="1",
        observed_at="2026-11-01T08:00:00Z", expires_at="2026-11-01T08:00:30Z",
        snapshot_seq=sequence, quote_age_ms=0)


def test_actual_api_paginates_501_canonical_previews_during_append_and_review(tmp_path, monkeypatch):
    monkeypatch.setattr(offline_reviews, "now_utc", lambda: NOW)
    path = tmp_path / "offline_reviews.db"
    fixtures = [_preview(i) for i in range(1, 502)]
    with OfflineReviewJournal(path) as journal:
        # Fast fixture setup, using genuine canonical calculator output. Production
        # API/journal verification, append, review and immutable triggers run below.
        journal.conn.executemany("INSERT INTO ticket_previews VALUES(?,?)", [
            (row["preview_sha256"], json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(",", ":")))
            for row in fixtures])
        journal.conn.commit()
        canonical_before = dict(journal.conn.execute("SELECT preview_sha256,canonical_json FROM ticket_previews"))
    db = market_db(tmp_path, quote_history(n=10))
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])

    async def check():
        async with TestClient(TestServer(make_app(col, RuleService(db), "tok", tmp_path / "runs"))) as client:
            route, headers = "/api/offline-ticket-reviews", {"X-Gym-Token": "tok"}
            assert (await client.get(route + "?limit=100")).status == 403
            assert (await client.get(route, headers={**headers, "Host": "evil.example"})).status == 403
            first = await (await client.get(route + "?limit=100", headers=headers)).json()
            assert first["tickets"][0]["preview_sha256"] == fixtures[-1]["preview_sha256"]
            assert first["truncated"] and first["next_cursor"] and first["total_tickets"] == 501
            later = _preview(502)
            assert (await client.post(route, headers=headers, json={"action": "record", "value": later})).status == 200
            assert (await client.post(route, headers=headers, json={"action": "review", "value": {
                "preview_sha256": fixtures[-1]["preview_sha256"], "decision": "ACKNOWLEDGE"}})).status == 200
            seen = [row["preview_sha256"] for row in first["tickets"]]
            cursor = first["next_cursor"]
            while cursor:
                page = await (await client.get(route, headers=headers, params={"limit": "100", "cursor": cursor})).json()
                assert page["total_tickets"] == 501 and page["funded_authority"] is False
                seen.extend(row["preview_sha256"] for row in page["tickets"])
                cursor = page["next_cursor"]
            assert seen == [row["preview_sha256"] for row in reversed(fixtures)]
            fresh = await (await client.get(route + "?limit=100", headers=headers)).json()
            assert fresh["total_tickets"] == 502 and fresh["tickets"][0]["preview_sha256"] == later["preview_sha256"]
            assert fresh["tickets"][1]["state"] == "ACKNOWLEDGED_OFFLINE"
            assert fresh["tickets"][1]["tier1_approval"] is False
            assert fresh["reviews"][0]["reviewed_at"] == NOW.isoformat()
            for cursor in ["1:2", "0:1", "1:-1", "oops", "9999999999999999999:1"]:
                assert (await client.get(route, headers=headers, params={"cursor": cursor})).status == 400
    try:
        asyncio.run(check())
        with OfflineReviewJournal(path, read_only=True) as journal:
            canonical_after = dict(journal.conn.execute("SELECT preview_sha256,canonical_json FROM ticket_previews"))
            assert all(canonical_after[key] == raw for key, raw in canonical_before.items())
            assert len(journal.review_events()) == 1
    finally:
        db.c.close()


def test_real_desk_and_queue_javascript_localizes_populated_results_and_keeps_drafts():
    node = os.environ.get("CODEX_PRIMARY_RUNTIME_NODE") or shutil.which("node")
    if not node:
        pytest.skip("Node runtime unavailable")
    payload = {"strategies": build_strategies_projection(), "operations": build_operations_projection(None, None),
               "dashboard_js": DASHBOARD_JS_STUDIES,
               "twins": run_counterfactual_twins({}),
               "overview": {"custody_authority": "DISARMED", "custody_mode": "PASSIVE_OBSERVE",
                            "markets_qualified": 0, "markets_observed": 0, "usdttmn_mid": None}}
    script = Path(__file__).with_name("desk_followthrough_contract.cjs")
    result = subprocess.run([node, str(script)], input=json.dumps(payload), text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
