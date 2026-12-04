"""Tests for Wave 4: 8-section Desk API projections, 5 Counterfactual Twins, Stress Lab & Scrubbed Incident Bundles."""

import asyncio

from aiohttp.test_utils import TestClient, TestServer

from gym.adapters.store import MarketDB, SegmentWriter
from gym.api.server import make_app
from gym.services.collector import Collector
from gym.services.rules import RuleService
from gym.services.trading.desk_projections import (
    TWIN_MODES,
    run_counterfactual_twins,
    sanitize_incident_bundle,
)


def test_counterfactual_twins_and_secret_scrubbing():
    twins = run_counterfactual_twins({
        "gross_edge_bps": 22.0,
        "cost_bps": 6.0,
        "stress": {
            "fee_multiplier": 2.0,
            "spread_multiplier": 1.5,
            "fill_prob_multiplier": 0.75,
            "delay_bars": 2,
            "crash_shock_bps": -1000,
            "usdt_depeg_bps": -300,
            "venue_outage": True,
        },
    })
    assert not twins["funded_authority"] and twins["read_only"]
    assert set(twins["twins_net_bps"]) == set(TWIN_MODES)
    assert twins["stressed_net_bps"] < twins["baseline_net_bps"]
    assert twins["method"] == "ARITHMETIC_SCENARIO"
    assert any("not observed fills" in note for note in twins["assumptions"])


def test_strategies_projection_lists_the_implemented_allocators_only():
    from gym.services.trading.desk_projections import build_strategies_projection

    projection = build_strategies_projection()
    implementations = {impl["paradigm"]: impl for impl in projection["meta_allocator_implementations"]}

    assert set(implementations) == set(projection["meta_allocator_paradigms"])
    assert set(implementations) == {"STATIC_EQUAL", "EQUAL_RISK_CONTRIBUTION", "BLACK_LITTERMAN_UNCERTAINTY",
                                    "OPPORTUNITY_CONDITIONED"}
    assert implementations["BLACK_LITTERMAN_UNCERTAINTY"]["model_fidelity"] == "HEURISTIC"
    assert implementations["BLACK_LITTERMAN_UNCERTAINTY"]["implementation"] == "HEURISTIC_CONFIDENCE_TILT"
    assert implementations["STATIC_EQUAL"]["model_fidelity"] == "EXACT"
    assert "HRP" in projection["unimplemented_allocator_labels"]
    assert projection["covariance_alignment"]["method"] == "POSITIONAL_PREFIX"
    assert not projection["funded_authority"]

    scrubbed = sanitize_incident_bundle({
        "api_key": "live-secret-key",
        "headers": {"Authorization": "Bearer supersecret999"},
        "nested": ["ok", {"passphrase": "horse-battery-staple"}],
        "msg": "leaked sk-1234567890abcdef token",
    })
    assert scrubbed["api_key"] == "[REDACTED]"
    assert scrubbed["headers"]["Authorization"] == "[REDACTED]"
    assert scrubbed["nested"][1]["passphrase"] == "[REDACTED]"
    assert "1234567890abcdef" not in scrubbed["msg"]
    assert not scrubbed["funded_authority"]
    assert len(scrubbed["bundle_sha256"]) == 64


def test_desk_endpoints_require_token_and_return_read_only_sections(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    seg = SegmentWriter(tmp_path / "raw", db)
    col = Collector(db, seg, ["BTCUSDT"], demo=True)
    headers = {"X-Gym-Token": "tok-desk"}

    async def check():
        async with TestClient(TestServer(make_app(col, RuleService(db), "tok-desk", tmp_path / "runs"))) as client:
            assert (await client.get("/api/desk/overview")).status == 403
            for path in ("/api/desk/overview", "/api/desk/strategies", "/api/desk/execution", "/api/desk/operations"):
                resp = await client.get(path, headers=headers)
                assert resp.status == 200
                data = await resp.json()
                assert data["funded_authority"] is False
                if path == "/api/desk/operations":
                    assert data["schema"] == "desk-operations/1"
                    margin = data["hedged_margin"]
                    assert margin["ws8a_paper_ready"] == margin["tmn_borrow_stress_paper_ready"] is True
                    assert margin["ws8b_margin_authority_enabled"] == margin["margin_authority_enabled"] is False

            twins_resp = await client.post("/api/desk/twins", headers=headers, json={"stress": {"fee_multiplier": 2.0}})
            assert twins_resp.status == 200
            twins_data = await twins_resp.json()
            assert set(twins_data["twins_net_bps"]) == set(TWIN_MODES)

            inc_resp = await client.post(
                "/api/desk/incident-bundle",
                headers=headers,
                json={"token": "must-not-leak", "note": "safe"},
            )
            assert inc_resp.status == 200
            inc_data = await inc_resp.json()
            assert inc_data["token"] == "[REDACTED]"
            assert inc_data["note"] == "safe"

    asyncio.run(check())
