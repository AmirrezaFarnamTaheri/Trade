"""Audit Q06–Q09/D01 regressions: synthetic evidence, never actual account claims."""
from __future__ import annotations

import copy
import importlib.util
import json
import sqlite3
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from gym.domain.model import iso
from gym.domain.timeframe_panel import (
    BarPoint,
    resample_1min_to_minutes,
    resample_hourly_to_bucket,
)
from gym.services.forward import champion_forward_journal as v1
from gym.services.forward import champion_forward_scorer as scorer_module
from gym.services.forward import champion_v2_journal as v2
from gym.services.forward.champion_forward_scorer import (
    _resolve_event_prices,
    score_champion_forward_journal,
)
from gym.services.forward.evidence_contract import (
    build_forward_contract,
    canonical_digest,
    event_contract_status,
    freeze_registration,
    paper_fee_policy,
    resolve_registered_fee,
)
from gym.services.forward.io_utils import (
    semantic_engine_digest,
    semantic_engine_manifest,
)
from gym.services.market_quality import (
    data_eligibility_preflight,
    symbol_quality_calendar,
    time_of_day_liquidity_profile,
)

AT = datetime(2026, 12, 8, 12, tzinfo=UTC)
MANIFEST = {"schema": "forward-engine-manifest/2", "fixture": "SYNTHETIC_TEST_ONLY"}


@pytest.fixture(autouse=True)
def synthetic_runtime_identity(monkeypatch):
    """All synthetic cohorts below bind this explicit test-only runtime fixture."""
    monkeypatch.setattr(scorer_module, "semantic_engine_digest", lambda: semantic_engine_digest(MANIFEST))


def contract(tmp_path, *, schema="champion-forward-journal/2", fee=100.0, **changes):
    args = dict(journal_schema=schema, model_sha="a" * 64, engine_digest=semantic_engine_digest(MANIFEST),
                slow_weight=0.7, ignition_weight=0.3, slow_universe=("BTCUSDT", "XAUTUSDT"),
                ignition_universe=("BTCUSDT",), all_symbols=("BTCUSDT", "XAUTUSDT"),
                gold_symbol="XAUTUSDT", db_path=tmp_path / "market.db", multi_venue_db=None, leg_fee_bps=fee)
    args.update(changes)
    return build_forward_contract(**args)


def book(at=AT, mid=100.0):
    return {"nobitex_mid": mid, "nobitex_bid": mid - 1, "nobitex_ask": mid + 1,
            "nobitex_bid_qty": 50, "nobitex_ask_qty": 50, "nobitex_ts": at.isoformat(),
            "nobitex_event_ts": at.isoformat(), "recommended_venue": "nobitex"}


def event(tmp_path, *, at=AT, weights=None, quotes=None, fee=100.0):
    frozen = contract(tmp_path, fee=fee)
    receipt = freeze_registration(tmp_path / "registration.json", contract=frozen, manifest=MANIFEST,
                                  now=AT, model_path=tmp_path / "model.json", model_meta={"fixture": True})
    return {"schema": frozen["journal_schema"], "as_of": at.isoformat(),
            "recorded_at": at.isoformat(), "capture_mode": "LIVE_CAPTURE",
            "slot_key": receipt["cohort_id"] + "|" + at.isoformat(),
            "engine_digest": frozen["engine_digest"], "gru_model_sha256": frozen["model_sha256"],
            "blended_weights": {"BTCUSDT": 0.5} if weights is None else weights,
            "live_quotes": {"BTCUSDT": book(at)} if quotes is None else quotes, **receipt}


def write_rows(tmp_path, rows):
    path = tmp_path / "paper.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def test_registered_fee_is_default_for_both_filled_legs_and_never_opens_database(tmp_path):
    rows = [event(tmp_path), event(tmp_path, at=AT + timedelta(hours=1), weights={})]
    journal = write_rows(tmp_path, rows)
    database = tmp_path / "market.db"
    database.write_text("Deliberately not SQLite: scoring must never open it.")
    scored = score_champion_forward_journal(journal, database, allow_mixed_cohorts=False)
    # Buy five units at 101: fee 5.05. Sell five at 99: fee 4.95.
    # Initial 1000 - 10 spread loss - 10 registered fee = 980.
    assert scored["paper_nav"] == 980.0
    assert scored["total_fees_usdt"] == 10.0 and scored["fills"] == 2
    assert scored["fee_assumptions_bps"] == [100.0]
    assert scored["fee_policy_status"] == "REGISTERED_PAPER_ASSUMPTION"
    assert scored["evidence_status"] == "RECORDED_CONTRACT_BOUND"
    assert scored["actual_account_fees_verified"] is False
    assert scored["qualified_for_inference"] is False and scored["e_process_is_valid_e_value"] is False
    assert scored["score_time_database_reads"] is False


def test_legacy_missing_fees_cannot_silently_report_zero_fee_net_nav(tmp_path):
    row = {"schema": "champion-forward-journal/1", "slot_key": "old", "as_of": AT.isoformat(),
           "cohort_id": "old", "engine_digest": "old", "blended_weights": {"BTCUSDT": 0.5},
           "live_quotes": {"BTCUSDT": book()}}
    path = write_rows(tmp_path, [row])
    before = path.read_bytes()
    scored = score_champion_forward_journal(path, tmp_path / "none.db")
    assert scored["paper_nav"] is None and scored["total_fees_usdt"] is None
    assert scored["cash_usdt"] is None and scored["e_process"] is None
    assert scored["last_marked_nav_basis"] == "GROSS_ZERO_FEE_DIAGNOSTIC"
    explicit = score_champion_forward_journal(path, tmp_path / "none.db", leg_fee_bps=100.0)
    assert explicit["paper_nav"] == 989.95
    assert explicit["qualified_for_inference"] is False
    assert "LEGACY_CONTRACT_MISSING" in explicit["evidence_issues"]
    strict = score_champion_forward_journal(path, tmp_path / "none.db", allow_mixed_cohorts=False)
    assert strict["status"] == "EVIDENCE_UNQUALIFIED" and strict["paper_nav"] is None
    assert path.read_bytes() == before


def test_missing_held_position_marks_are_provisional_even_if_a_later_mark_recovers(tmp_path):
    rows = [event(tmp_path), event(tmp_path, at=AT + timedelta(days=1), quotes={}),
            event(tmp_path, at=AT + timedelta(days=2), weights={})]
    score = score_champion_forward_journal(write_rows(tmp_path, rows), tmp_path / "none.db")
    assert score["paper_nav"] is None and score["peak_nav"] is None and score["cum_ret_pct"] is None
    assert score["valuation_status"] == "PROVISIONAL_STALE_MARKS"
    assert score["accounting_status"] == "PROVISIONAL_ACCOUNTING"
    assert score["unvalued_holdings"] == ["BTCUSDT"]
    assert score["missing_mark_events"][0]["rebalance_skipped"] is True
    assert score["e_process"] is None and score["fills"] == 2


def test_score_is_invariant_to_later_mutable_candle_revision(tmp_path):
    rows = [event(tmp_path), event(tmp_path, at=AT + timedelta(days=1), quotes={})]
    journal = write_rows(tmp_path, rows)
    database = tmp_path / "market.db"
    with sqlite3.connect(database) as con:
        con.execute("CREATE TABLE venue_candles(close REAL)")
        con.execute("INSERT INTO venue_candles VALUES(100)")
    first = score_champion_forward_journal(journal, database)
    with sqlite3.connect(database) as con:
        con.execute("UPDATE venue_candles SET close=1000000")
    second = score_champion_forward_journal(journal, database)
    assert first == second and second["paper_nav"] is None
    assert _resolve_event_prices({}, {"BTCUSDT": [(AT - timedelta(days=90), 100.0)]}, AT) == {}


@pytest.mark.parametrize("age", [-1, 1801])
def test_mark_receipt_and_event_clocks_must_both_be_causal_and_fresh(age):
    q = book()
    q["nobitex_event_ts"] = (AT - timedelta(seconds=age)).isoformat()
    assert _resolve_event_prices({"live_quotes": {"BTCUSDT": q}}, {}, AT) == {}


@pytest.mark.parametrize("rate", [None, float("nan"), float("inf"), -1, 10000, "bad", True])
def test_new_fee_policy_rejects_missing_or_invalid_values(rate):
    with pytest.raises(ValueError):
        paper_fee_policy(rate)


def test_full_config_changes_identity_without_weight_rounding(tmp_path):
    first = contract(tmp_path, slow_weight=0.69999)
    nearby = contract(tmp_path, slow_weight=0.69998)
    variants = [nearby, contract(tmp_path, gold_symbol="PAXGUSDT"), contract(tmp_path, fee=13),
                contract(tmp_path, db_path=tmp_path / "other.db"),
                contract(tmp_path, multi_venue_db=tmp_path / "quotes.db")]
    assert all(canonical_digest(first) != canonical_digest(other) for other in variants)
    assert v1.compute_cohort_id("old-api", "m", "e", 0.69999, 0.3) != v1.compute_cohort_id("old-api", "m", "e", 0.69998, 0.3)
    assert canonical_digest(contract(tmp_path, slow_weight=0, fee=0)) == canonical_digest(contract(tmp_path, slow_weight=-0.0, fee=-0.0))


def test_registration_cannot_be_changed_or_legacy_upgraded(tmp_path):
    path = tmp_path / "registration.json"
    with pytest.raises(ValueError, match="explicitly supplied"):
        resolve_registered_fee(path, None)
    frozen = contract(tmp_path)
    freeze_registration(path, contract=frozen, manifest=MANIFEST, now=AT,
                        model_path=tmp_path / "model", model_meta={})
    original = path.read_bytes()
    assert resolve_registered_fee(path, None) == 100.0
    changed = contract(tmp_path, gold_symbol="PAXGUSDT")
    with pytest.raises(ValueError, match="frozen registration mismatch"):
        freeze_registration(path, contract=changed, manifest=MANIFEST, now=AT,
                            model_path=tmp_path / "model", model_meta={})
    assert path.read_bytes() == original
    path.write_text('{"schema":"prospective-champion-registration/1"}\n')
    legacy = path.read_bytes()
    with pytest.raises(ValueError, match="legacy registration"):
        v1.record_champion_ensemble_journal(tmp_path / "db", tmp_path / "journal.jsonl", tmp_path / "model",
                                          registration_path=path, leg_fee_bps=13)
    assert path.read_bytes() == legacy and not (tmp_path / "model").exists()


def test_contract_tampering_and_unregistered_fee_override_cannot_pass_strict_scoring(tmp_path):
    row = event(tmp_path)
    altered = copy.deepcopy(row)
    altered["forward_contract"]["fee_policy"]["leg_fee_bps"] = "0"
    assert event_contract_status(altered) == "CONTRACT_IDENTITY_MISMATCH"
    result = score_champion_forward_journal(write_rows(tmp_path, [altered]), tmp_path / "db", allow_mixed_cohorts=False)
    assert result["paper_nav"] is None and result["status"] == "EVIDENCE_UNQUALIFIED"
    result = score_champion_forward_journal(write_rows(tmp_path, [row]), tmp_path / "db",
                                          leg_fee_bps=0, allow_mixed_cohorts=False)
    assert result["paper_nav"] is None and "REGISTERED_FEE_OVERRIDE" in result["evidence_issues"]


def test_strict_score_refuses_execution_under_a_different_engine(tmp_path, monkeypatch):
    path = write_rows(tmp_path, [event(tmp_path)])
    monkeypatch.setattr(scorer_module, "semantic_engine_digest", lambda: "f" * 64)
    scored = score_champion_forward_journal(path, tmp_path / "db", allow_mixed_cohorts=False)
    assert scored["status"] == "EVIDENCE_UNQUALIFIED" and scored["paper_nav"] is None
    assert "SCORER_ENGINE_MISMATCH" in scored["evidence_issues"]


def test_cohort_filtering_precedes_dedup_and_prior_state_is_isolated(tmp_path):
    row = event(tmp_path)
    row["slow_weights"] = {"BTCUSDT": 0.2}
    row["ignition_triggers"] = [{"pred_path_pnl": 0.1}]
    old = {**row, "cohort_id": "other", "slow_weights": {"BTCUSDT": 0.9},
           "blended_weights": {"BTCUSDT": 0.9}, "ignition_triggers": [{"pred_path_pnl": 99.0}]}
    path = write_rows(tmp_path, [old, row])
    result = score_champion_forward_journal(path, tmp_path / "db", cohort_id=row["cohort_id"], allow_mixed_cohorts=False)
    assert result["unique_slots"] == 1 and result["paper_nav"] == 989.95
    assert result["compatible_records"] == result["incompatible_records"] == 1
    assert v1._load_last_journal_state(path, row["cohort_id"])[1] == {"BTCUSDT": 0.2}
    assert v2._load_v2_state(path, row["cohort_id"])[1:] == ({"BTCUSDT": 0.5}, [0.1])


def test_manifest_covers_omitted_transitive_sources_runners_locks_and_runtime():
    manifest = semantic_engine_manifest()
    required = ["src/gym/services/forward/forward_helpers.py", "src/gym/adapters/candle_reader.py",
                "src/gym/services/forward/evidence_contract.py", "scripts/record_champion_journal.py",
                "scripts/record_champion_v2_journal.py", "pyproject.toml", "uv.lock"]
    assert all(path in manifest["files"] for path in required)
    original = semantic_engine_digest(manifest)
    changed = copy.deepcopy(manifest)
    changed["files"][required[0]] = "0" * 64
    assert semantic_engine_digest(changed) != original
    changed = copy.deepcopy(manifest)
    changed["dependencies"]["numpy"] = "different-runtime"
    assert semantic_engine_digest(changed) != original


def mock_writer(monkeypatch, tmp_path, module):
    model = tmp_path / "model.json"
    model.write_text("synthetic frozen model fixture")
    monkeypatch.setattr(module.EnsembleGRU, "load_json", lambda _: (None, {}))
    monkeypatch.setattr(module, "semantic_engine_manifest", lambda: MANIFEST)
    monkeypatch.setattr(module, "open_readonly_market_db", lambda _: sqlite3.connect(":memory:"))
    monkeypatch.setattr(module, "load_keyed_candles", lambda *a, **k: [])
    monkeypatch.setattr(module, "compute_slow_sleeves", lambda *a, **k: {})
    if module is v2:
        monkeypatch.setattr(module, "load_stitched_1h_panel", lambda *a, **k: {})
    return model


def test_writer_freezes_full_configuration_before_any_append_and_rejects_changed_gold(tmp_path, monkeypatch):
    model = mock_writer(monkeypatch, tmp_path, v1)
    args = (tmp_path / "db", tmp_path / "journal.jsonl", model)
    reg = tmp_path / "registration.json"
    assert v1.record_champion_ensemble_journal(*args, registration_path=reg, leg_fee_bps=13, as_of=AT)["status"] == "INSUFFICIENT_CANDLES"
    original = reg.read_bytes()
    with pytest.raises(ValueError, match="frozen registration mismatch"):
        v1.record_champion_ensemble_journal(*args, registration_path=reg, gold_symbol="PAXGUSDT", as_of=AT)
    assert reg.read_bytes() == original and not args[1].exists()


def test_v2_governor_refuses_unavailable_prior_accounting(tmp_path, monkeypatch):
    model = mock_writer(monkeypatch, tmp_path, v2)
    path, reg = tmp_path / "v2.jsonl", tmp_path / "registration.json"
    args = (tmp_path / "db", path, model)
    assert v2.record_champion_v2_journal(*args, registration_path=reg, leg_fee_bps=13, as_of=AT)["status"] == "INSUFFICIENT_CANDLES"
    registration = json.loads(reg.read_text())
    frozen = registration["forward_contract"]
    receipt = freeze_registration(reg, contract=frozen, manifest=MANIFEST, now=AT, model_path=model, model_meta={})
    first = {"schema": frozen["journal_schema"], "as_of": AT.isoformat(), "slot_key": "first",
             "recorded_at": AT.isoformat(), "capture_mode": "LIVE_CAPTURE",
             "engine_digest": frozen["engine_digest"], "gru_model_sha256": frozen["model_sha256"],
             "blended_weights": {"BTCUSDT": 0.5}, "live_quotes": {"BTCUSDT": book()}, **receipt}
    second = {**first, "as_of": (AT + timedelta(hours=1)).isoformat(),
              "recorded_at": (AT + timedelta(hours=1)).isoformat(), "slot_key": "second", "live_quotes": {}}
    path.write_text(json.dumps(first) + "\n" + json.dumps(second) + "\n")
    before = path.read_bytes()
    def forbidden(*a, **k):
        raise AssertionError("an unavailable governor must stop before reading new market data")
    monkeypatch.setattr(v2, "open_readonly_market_db", forbidden)
    result = v2.record_champion_v2_journal(*args, registration_path=reg, as_of=AT + timedelta(hours=2))
    assert result["status"] == "PRIOR_ACCOUNTING_UNAVAILABLE"
    assert result["valuation_status"] == "PROVISIONAL_STALE_MARKS" and path.read_bytes() == before


@pytest.mark.parametrize("module", [v1, v2])
def test_real_writer_emits_bound_fee_contract_and_idempotent_cohort_slot(tmp_path, monkeypatch, module):
    model = mock_writer(monkeypatch, tmp_path, module)
    signal_at = AT - timedelta(days=1)
    signal = SimpleNamespace(eligible_for_entry=True, s1_trend=0.1, s5_defensive_gold=None, yang_zhang_vol=0.02)
    monkeypatch.setattr(module, "compute_slow_sleeves", lambda *a, **k: {signal_at: {"BTCUSDT": signal}})
    monkeypatch.setattr(module, "extract_daily_breadth", lambda *a, **k: {signal_at.date().isoformat(): 0.5})
    monkeypatch.setattr(module, "build_dated_returns_index", lambda *a, **k: {})
    monkeypatch.setattr(module, "build_shrunk_horizon_cov", lambda *a, **k: ((0.1,),))
    monkeypatch.setattr(module, "_latest_live_quotes", lambda _c, _db, symbols, *, as_of:
                        {symbol: book(as_of) for symbol in symbols})
    if module is v1:
        monkeypatch.setattr(module, "solve_s1_s5_admm_weights", lambda *a, **k: (0.5,))
        monkeypatch.setattr(module, "load_stitched_2h_panel", lambda *a, **k: {})
        monkeypatch.setattr(module, "_score_live_2h_ignition", lambda *a, **k: (signal_at, [], {}))
        writer = module.record_champion_ensemble_journal
    else:
        monkeypatch.setattr(module.EnsembleGRU, "load_json", lambda _: (None, {"seed_conformal_scores": [0.1, 0.2]}))
        monkeypatch.setattr(module, "compute_second_order_trend_map", lambda *a, **k: {})
        monkeypatch.setattr(module, "compute_defensive_metals_reserve", lambda *a, **k: {})
        monkeypatch.setattr(module, "solve_convex_portfolio", lambda *a, **k: SimpleNamespace(weights=(0.5,)))
        def rank_trigger(_panel, _breadth, _model, score_rank_history, *_a, **_k):
            assert score_rank_history == [0.1, 0.2]
            return signal_at, [], {}
        monkeypatch.setattr(module, "_score_phase_v2_triggers", rank_trigger)
        writer = module.record_champion_v2_journal
    path, reg = tmp_path / "new-cohort.jsonl", tmp_path / "new-registration.json"
    result = writer(tmp_path / "db", path, model, registration_path=reg, leg_fee_bps=13)
    assert result["status"] == "RECORDED" and result["slot_key"].startswith(result["cohort_id"] + "|")
    assert result["forward_contract"]["fee_policy"]["leg_fee_bps"] == "13"
    assert event_contract_status(result) == "RECORDED_CONTRACT_BOUND"
    if module is v2:
        assert result["score_rank_history_source"] == "LEGACY_RAW_FORECAST_SCORE_HISTORY"
        assert result["score_rank_status"] == "RAW_FORECAST_PERCENTILE_HEURISTIC_NO_COVERAGE_GUARANTEE"
        assert set(result["live_quotes"]) == set(result["forward_contract"]["configuration"]["all_symbols"])
    original = path.read_bytes()
    assert writer(tmp_path / "db", path, model, registration_path=reg)["status"] == "ALREADY_RECORDED"
    assert path.read_bytes() == original
    scored = score_champion_forward_journal(path, tmp_path / "db", cohort_id=result["cohort_id"], allow_mixed_cohorts=False)
    assert scored["accounting_status"] == "COMPLETE_PAPER_ACCOUNTING" and scored["total_fees_usdt"] > 0


def test_caller_supplied_historical_cutoff_cannot_become_prospective_evidence(tmp_path):
    row = event(tmp_path)
    row["capture_mode"] = "CALLER_SUPPLIED_AS_OF"
    result = score_champion_forward_journal(write_rows(tmp_path, [row]), tmp_path / "db", allow_mixed_cohorts=False)
    assert result["status"] == "EVIDENCE_UNQUALIFIED" and result["paper_nav"] is None
    assert "NON_PROSPECTIVE_AS_OF_CAPTURE" in result["evidence_issues"]


@pytest.mark.parametrize("runner,module_name,writer_name", [
    ("record_champion_journal.py", "v1_cli", "record_champion_ensemble_journal"),
    ("record_champion_v2_journal.py", "v2_cli", "record_champion_v2_journal"),
])
def test_cli_carries_explicit_fee_and_scores_only_registered_cohort(tmp_path, monkeypatch, capsys, runner, module_name, writer_name):
    runner_path = Path(__file__).resolve().parents[1] / "scripts" / runner
    spec = importlib.util.spec_from_file_location(module_name, runner_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model, path = tmp_path / "model", tmp_path / "paper.jsonl"
    model.write_text("synthetic pre-frozen fixture")
    def writer(_db, journal, _model, **kwargs):
        assert kwargs["leg_fee_bps"] == 100.0
        row = event(tmp_path)
        old = {**row, "cohort_id": "legacy-other-cohort", "slot_key": "legacy"}
        journal.write_text(json.dumps(old) + "\n" + json.dumps(row) + "\n")
        return {"status": "RECORDED", **row}
    monkeypatch.setattr(module, writer_name, writer)
    score_out = tmp_path / "score.json"
    monkeypatch.setattr(sys, "argv", [runner, "--model", str(model), "--journal", str(path),
                                     "--registration", str(tmp_path / "registration.json"),
                                     "--score-out", str(score_out), "--leg-fee-bps", "100"])
    assert module.main() == 0
    scored = json.loads(score_out.read_text())
    assert scored["paper_nav"] == 989.95 and scored["incompatible_records"] == 1
    assert scored["fee_assumptions_bps"] == [100.0]
    capsys.readouterr()


def minute_bars(count=60):
    return [BarPoint("BTCUSDT", AT + timedelta(minutes=i), AT + timedelta(minutes=i + 1),
                     100, 101, 99, 100, 1, "SYNTHETIC", True, 1, 0, True, "FRESH")
            for i in range(count)]


@pytest.mark.parametrize("defect", ["missing_five", "missing_one", "duplicate", "child_incomplete", "child_not_closed", "child_late"])
def test_stitched_hour_requires_every_distinct_closed_complete_child(defect):
    bars = minute_bars()
    if defect == "missing_five":
        bars = bars[:55]
    elif defect == "missing_one":
        bars = bars[:-1]
    elif defect == "duplicate":
        bars[-1] = bars[-2]
    elif defect == "child_incomplete":
        bars[0] = replace(bars[0], clock_complete=False)
    elif defect == "child_not_closed":
        bars[0] = replace(bars[0], ts_avail=bars[0].ts_start)
    else:
        bars[0] = replace(bars[0], ts_avail=AT + timedelta(hours=2))
    hour = v1._resample_1min_to_1h(bars)[0]
    assert not hour.clock_complete and not hour.entry_eligible
    second = v1._resample_1min_to_1h(minute_bars())[0]
    second = replace(second, ts_start=AT + timedelta(hours=1), ts_avail=AT + timedelta(hours=2))
    parent = resample_hourly_to_bucket([hour, second], 2)[0]
    assert not parent.clock_complete and not parent.entry_eligible


def test_hour_and_minute_bucket_counts_cannot_hide_duplicates():
    valid = v1._resample_1min_to_1h(minute_bars())[0]
    assert valid.clock_complete and valid.entry_eligible
    duplicate_hours = resample_hourly_to_bucket([valid, valid], 2)[0]
    assert not duplicate_hours.clock_complete and not duplicate_hours.entry_eligible
    one_missing = resample_1min_to_minutes(minute_bars(4), 5)[0]
    assert not one_missing.clock_complete and not one_missing.entry_eligible


@pytest.fixture
def diagnostics_db():
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE book_top(instrument_id TEXT,ts_avail TEXT,flags TEXT,bid TEXT,ask TEXT,bid_qty TEXT,ask_qty TEXT);
        CREATE TABLE trades(instrument_id TEXT,ts_avail TEXT);
        CREATE TABLE quality_events(instrument_id TEXT,ts TEXT,flag TEXT);
        CREATE TABLE instrument_specs(instrument_id TEXT,valid_from TEXT,valid_to TEXT,spec TEXT,source TEXT);
    """)
    spec = {"stepSize": 4, "minQty": "0.0001", "minNotional": "1", "isMarketTypeEnable": True}
    con.execute("INSERT INTO instrument_specs VALUES(?,?,?,?,?)",
                ("wallex:BTCUSDT", iso(AT - timedelta(hours=2)), None, json.dumps(spec), "SYNTHETIC"))
    try:
        yield SimpleNamespace(c=con)
    finally:
        con.close()


def add_quote(db, at):
    db.c.execute("INSERT INTO book_top VALUES(?,?,?,?,?,?,?)", ("wallex:BTCUSDT", iso(at), "", "99", "101", "1", "1"))


def test_future_quotes_trades_anomalies_and_liquidity_do_not_enter_diagnostics(diagnostics_db):
    db = diagnostics_db
    for i in range(1, 21):
        add_quote(db, AT + timedelta(minutes=i))
    db.c.execute("INSERT INTO trades VALUES(?,?)", ("wallex:BTCUSDT", iso(AT + timedelta(seconds=1))))
    db.c.execute("INSERT INTO quality_events VALUES(?,?,?)", ("wallex:BTCUSDT", iso(AT + timedelta(seconds=1)), "GAP"))
    cal = symbol_quality_calendar(db, "BTCUSDT", days=1, now=AT)
    assert cal["freshness_status"] == "UNKNOWN" and cal["latest_quote_age_seconds"] is None
    assert cal["calendar"][0]["quotes"] == cal["calendar"][0]["trades"] == 0
    assert cal["calendar"][0]["anomalies"] == {}
    assert time_of_day_liquidity_profile(db, "BTCUSDT", days=1, now=AT)["total_qualified_quotes"] == 0
    preflight = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT)
    assert preflight["status"] == "BLOCKED" and "INSUFFICIENT_HISTORY" in preflight["blockers"]
    assert preflight["bar_coverage_established"] is False


@pytest.mark.parametrize("valid_to", [AT - timedelta(hours=1), AT])
def test_expired_rule_vintage_is_not_active_at_cutoff(diagnostics_db, valid_to):
    db = diagnostics_db
    for i in range(20):
        add_quote(db, AT - timedelta(seconds=i))
    db.c.execute("UPDATE instrument_specs SET valid_to=?", (iso(valid_to),))
    result = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT)
    assert result["status"] == "BLOCKED" and result["as_of_vintage_count"] == 0
    assert "NO_AS_OF_LISTING_OR_SPEC" in result["blockers"]


def test_overlapping_active_rules_are_ambiguous_and_positive_quote_count_is_explicit(diagnostics_db):
    db = diagnostics_db
    for i in range(20):
        add_quote(db, AT - timedelta(seconds=i))
    good = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT)
    assert good["status"] == "ELIGIBLE" and good["coverage_unit"] == "OBSERVED_QUOTES_NOT_BARS"
    assert good["qualification_scope"] == "OBSERVED_QUOTE_DIAGNOSTIC_ONLY"
    db.c.execute("INSERT INTO instrument_specs SELECT instrument_id,?,NULL,spec,source FROM instrument_specs", (iso(AT),))
    bad = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT)
    assert "AMBIGUOUS_AS_OF_RULE_VINTAGE" in bad["blockers"]
    with pytest.raises(ValueError, match="positive observed-quote count"):
        data_eligibility_preflight(db, "BTCUSDT", min_bars=0, now=AT)


def test_future_append_cannot_rewrite_prior_diagnostics_and_clock_rollback_is_explicit(diagnostics_db):
    db = diagnostics_db
    for i in range(20):
        add_quote(db, AT - timedelta(seconds=i))
    first = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT)
    calendar = symbol_quality_calendar(db, "BTCUSDT", days=1, now=AT)
    add_quote(db, AT + timedelta(seconds=1))
    db.c.execute("INSERT INTO quality_events VALUES(?,?,?)", ("wallex:BTCUSDT", iso(AT + timedelta(seconds=1)), "GAP"))
    assert data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT) == first
    assert symbol_quality_calendar(db, "BTCUSDT", days=1, now=AT) == calendar
    rolled_back = data_eligibility_preflight(db, "BTCUSDT", days=1, now=AT - timedelta(days=1))
    assert rolled_back["status"] == "BLOCKED" and rolled_back["total_quotes"] == 0
    assert "QUOTE_FRESHNESS_UNKNOWN" in rolled_back["blockers"]
