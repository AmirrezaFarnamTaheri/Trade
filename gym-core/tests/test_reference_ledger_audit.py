import json
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

from gym.adapters.store import MarketDB
from gym.cli import main
from gym.domain.model import InstrumentId
from gym.services.trading.reference_audit import (
    FrozenReferenceTrace,
    ReferenceAuditLedger,
    compare_reference_ledgers,
)
from tests.support import START


def test_reference_ledger_audit_roundtrips_fills_and_fifo_basis(tmp_path):
    cash = Decimal("100")
    legacy = FrozenReferenceTrace(cash)
    journal = ReferenceAuditLedger(cash, path=tmp_path / "financial.db")
    for offset, price, target in ((0, "10.03", ".6"), (1, "9.75", ".8"), (2, "12.05", ".2"), (3, "12.01", "0")):
        for ledger in (legacy, journal):
            ledger.rebalance_to_targets(START + timedelta(days=offset), {"BTCUSDT": Decimal(target)},
                                        {"BTCUSDT": Decimal(price)})
    result = compare_reference_ledgers(legacy, journal)
    assert result["status"] == "MATCH"
    assert result["matched"] == result["transition_count"] == 4
    assert result["ledger_head"]["seq"] == 5
    assert legacy.cash == journal.cash and legacy.units == journal.units
    assert [fill.side for fill in journal.fills] == ["BUY", "BUY", "SELL", "SELL"]


def test_reference_portfolio_cli_reports_journal_parity_on_synthetic_history(tmp_path, capsys, monkeypatch):
    live = tmp_path / "live"
    live.mkdir()
    db = MarketDB(live / "market.db")
    symbol = "BTCUSDT"
    midnight = START.replace(hour=0)
    # Drive order flow independently of whether the research forecast abstains on these bars.
    monkeypatch.setattr("gym.services.trading.promoted_portfolio.build_target_provider",
                        lambda *_: lambda at, current: {symbol: .35} if at < midnight + timedelta(days=70) else {})
    with closing(db.c), db.c:
        db.c.execute("BEGIN IMMEDIATE")
        db.upsert_instrument(InstrumentId.wallex(symbol), {}, {
            "stepSize": 8, "tickSize": 2, "minQty": "0.00000001", "minNotional": "1",
        }, "synthetic", midnight + timedelta(days=10))
        for i in range(90):
            cutoff = midnight + timedelta(days=i)
            price = 100 + 2 * i if i < 65 else 230 - 4 * (i - 65)
            bar = {"t": cutoff, "o": price, "h": price + 1, "l": price - 1, "c": price, "v": 1000}
            db.upsert_candles(symbol, "1d", [bar], cutoff + timedelta(days=1))
            db.upsert_candles(symbol, "1h", [bar], cutoff + timedelta(hours=1))
    assert main(["--data", str(tmp_path), "reference-portfolio", "--ledger-audit", "--venue-quanta-audit"]) == 0
    output = json.loads(capsys.readouterr().out)
    audit = output["ledger_audit"]
    assert audit["status"] == "MATCH" and audit["matched"] == audit["transition_count"] > 0
    assert audit["ledger_head"]["seq"] > 1
    assert audit["funded_authority"] is False
    venue = output["venue_quanta_audit"]
    assert venue["cohort"] == "REFERENCE_SPOT_V2_AUDIT"
    assert venue["status"] == "SIMULATED" and venue["funded_authority"] is False
    decisions = [intent for row in venue["transitions"] for intent in row["intents"]]
    assert any(item["status"] == "RULE_VINTAGE_UNKNOWN" for item in decisions)
    assert {item["side"] for item in decisions if item["status"] == "SETTLED"} == {"BUY", "SELL"}
    assert venue["ledger_head"]["seq"] == 1 + 8 * venue["metrics"]["fills"]
    settled = [intent for row in venue["transitions"] for intent in row["intents"] if intent["status"] == "SETTLED"]
    assert len({intent["capital_lease_id"] for intent in settled}) == venue["metrics"]["fills"]
    assert all(row["risk"]["reason"] == "WITHIN_LIMITS" and len(row["risk"]["bounds"]) == 16 for row in settled)
    twin = venue["account_twin"]
    assert twin["head"] == venue["ledger_head"]
    assert all(order["state"] == "CLOSED" for order in twin["orders"])
    assert len(twin["orders"]) == venue["metrics"]["fills"]
    pnl = [row["pnl_waterfall"] for row in venue["transitions"]]
    assert all(row["status"] == "RECONCILED" for row in pnl)
    assert any(Decimal(row["components"]["exchange_fees"]) < 0 for row in pnl)
    for row in pnl:
        assert sum(map(Decimal, row["components"].values())) == Decimal(row["net_pnl"])
    assert venue["cash_flow_performance"]["status"] == "SIMULATED"

    from gym.services.trading.promoted_portfolio import run_promoted_reference_portfolio

    report = run_promoted_reference_portfolio(
        live / "market.db", lookback_days=31, venue_quanta_audit=True, opening_liquidity_bps=0,
    )
    scenario = report["liquidity_scenario"]
    assert scenario["baseline"]["metrics"]["fills"] > 0 and scenario["stressed"]["metrics"]["fills"] == 0
    assert scenario["stressed"]["ledger_head"]["seq"] == 1
    assert scenario["funded_authority"] is False
    assert [day["at"] for day in scenario["decisions"]] == [day["at"] for day in report["venue_quanta_audit"]["transitions"]]
    assert all(day["stressed_cash_usdt"] == "1000" and day["baseline_frame_id"] != day["stressed_frame_id"]
               for day in scenario["decisions"])

    from gym.domain.opening_price_gap import OpeningPriceGap

    gap_at = midnight + timedelta(days=65)
    report = run_promoted_reference_portfolio(
        live / "market.db", lookback_days=31, venue_quanta_audit=True, opening_price_gap=OpeningPriceGap(gap_at, 4000),
    )
    scenario = report["liquidity_scenario"]
    assert scenario["opening_price_gap"]["drop_bps"] == 4000
    before = [day for day in scenario["decisions"] if day["at"] < scenario["opening_price_gap"]["at"]]
    after = [day for day in scenario["decisions"] if day["at"] >= scenario["opening_price_gap"]["at"]]
    assert before and after
    assert all(day["baseline_frame_id"] == day["stressed_frame_id"] for day in before)
    assert after[0]["baseline_frame_id"] != after[0]["stressed_frame_id"]
    assert scenario["stressed"]["metrics"]["ending_nav"] < scenario["baseline"]["metrics"]["ending_nav"]

    from dataclasses import asdict, replace
    from hashlib import sha256

    from gym.domain.target_portfolio import NormalizedTargetProblem, TargetAsset
    from gym.services.trading.reference_target_inputs import (
        ReferenceGrossForecast,
        ReferenceMarketReturn,
        ReferenceTargetInputs,
    )
    from gym.services.trading.reference_target_schedule import (
        ReferenceTargetSchedule,
        ReferenceTargetVintage,
    )

    asset = TargetAsset("wallex:BTCUSDT", "wallex", "BTC", 0, .1, .2, 0, .002, .002, .01, 0, .03, 100_000)
    model = NormalizedTargetProblem((asset,), 1, .1, .4, .5, (("wallex", 1000),), (("BTC", .4),),
                                    (), (), (), (), 0, 0, 0)
    initial = ReferenceTargetVintage(midnight, gap_at, model)
    later = replace(initial, available_at=gap_at + timedelta(days=4), model=replace(model, assets=(replace(asset, max_weight=.1),)))
    report = run_promoted_reference_portfolio(
        live / "market.db", lookback_days=31, normalized_target_schedule=ReferenceTargetSchedule((later, initial)),
    )
    replay = report["normalized_target_replay"]
    assert replay["cohort"] == "REFERENCE_SPOT_V2_NORMALIZED_TARGET"
    rows = replay["transitions"]
    before = [row for row in rows if row["at"] < initial.evidence()["available_at"]]
    assert before and all(row["target_decision"]["reason"] == "TARGET_MODEL_VINTAGE_UNAVAILABLE" and not row["intents"]
                          for row in before)
    known = [row for row in rows if initial.evidence()["available_at"] <= row["at"] < later.evidence()["available_at"]]
    assert known and all(row["target_decision"]["model_vintage_sha256"] == initial.evidence()["model_vintage_sha256"] for row in known)
    assert any(order["status"] == "SETTLED" for row in known for order in row["intents"])
    assert rows[-1]["target_decision"]["model_vintage_sha256"] == later.evidence()["model_vintage_sha256"]
    assert replay["account_twin"]["head"] == replay["ledger_head"]

    day = timedelta(days=1)
    keys = (asset.instrument_id,)
    forecast = ReferenceGrossForecast(keys, midnight, gap_at, 1, (.10,), (), "a" * 64)
    market = tuple(ReferenceMarketReturn(keys, gap_at - i * day, gap_at - i * day,
                                         (.01 * i,), (1_000.0 * i,), "b" * 64) for i in (0, 1, 2))
    inputs = ReferenceTargetInputs(model, (forecast,), market, day, 1, 3, 32, 2, 4, .01)
    assert replace(inputs, markets=market[:2]).select(gap_at) is None
    no_volume = tuple(replace(row, traded_quote_volumes=(0,)) for row in market)
    assert replace(inputs, markets=no_volume).select(gap_at) is None
    revision = replace(market[0], available_at=gap_at + day, simple_returns=(-.5,), market_sha256="c" * 64)
    revised_inputs = replace(inputs, markets=(*market, revision))
    expiring = replace(revised_inputs, forecasts=(replace(forecast, valid_until=gap_at + day),))
    assert expiring.select(gap_at) is not None and expiring.select(gap_at + day) is None
    assert inputs.select(gap_at) == revised_inputs.select(gap_at)
    generated = revised_inputs.select(gap_at)
    assert generated.model.assets[0].volume_quote == 1000
    assert generated.model.assets[0].expected_return == .10
    assert revised_inputs.select(gap_at + day).input_sha256 != generated.input_sha256
    def write_json(name, body):
        raw = json.dumps(body, sort_keys=True, default=str).encode("utf-8")
        (tmp_path / name).write_bytes(raw)
        return {"file": name, "sha256": sha256(raw).hexdigest()}

    research_file = write_json("research.json", {"schema": "REFERENCE_TARGET_RESEARCH_V1", "rows": [asdict(forecast)]})
    market_file = write_json("market.json", {"schema": "REFERENCE_TARGET_MARKET_V1",
                                             "rows": [asdict(row) for row in revised_inputs.markets]})
    manifest = write_json("target.json", {
        "schema": "REFERENCE_TARGET_MANIFEST_V1", "research": research_file, "market": market_file,
        "policy": asdict(model), "history": {"period_seconds": 86400, "horizon_periods": 1, "history_periods": 3,
                                              "scenario_count": 32, "mean_block_length": 2, "seed": 4, "eigen_floor_ratio": .01},
    })
    args = ["--data", str(tmp_path), "reference-portfolio", "--lookback-days", "31",
            "--normalized-target-manifest", str(tmp_path / "target.json"), "--normalized-target-sha256", manifest["sha256"]]
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["normalized_target_archives"] == {"manifest_sha256": manifest["sha256"],
                                                     "research_sha256": research_file["sha256"], "market_sha256": market_file["sha256"]}
    replay = report["normalized_target_replay"]
    first = next(row for row in replay["transitions"] if "model_inputs_sha256" in row["target_decision"])
    assert first["target_decision"]["model_inputs_sha256"] == generated.input_sha256
    assert first["target_decision"]["status"] == "CERTIFIED_TARGET"
    assert any(order["status"] == "SETTLED" for order in first["intents"])
    assert replay["account_twin"]["head"] == replay["ledger_head"]
    for name in ("market.json", "research.json", "target.json"):
        path = tmp_path / name
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        assert main(args) != 0
        rejected = capsys.readouterr()
        assert f"SHA-256 mismatch for {name}" in rejected.err
        assert not rejected.out
        path.write_bytes(original)


def test_target_market_export_joins_candle_vintages_to_exact_quote_turnover(tmp_path, capsys):
    from dataclasses import asdict
    from hashlib import sha256

    from gym.services.trading.reference_target_market_export import (
        ReferenceQuoteTurnover,
        collect_reference_market_returns,
        write_reference_market_archive,
    )

    db_path = tmp_path / "live" / "market.db"
    db_path.parent.mkdir()
    db = MarketDB(db_path)
    day = timedelta(days=1)
    opening = START.replace(hour=0)
    first_end, second_end = opening + 2 * day, opening + 3 * day
    correction = second_end + timedelta(hours=5)
    instrument = "wallex:BTCUSDT"
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex("BTCUSDT"), {}, {}, "test", opening)
        for at, close, fetched in (
            (opening, 100, opening + day), (opening + day, 150, opening + day),
            (opening + day, 110, first_end), (opening + 2 * day, 121, second_end),
            (opening + day, 105, correction),
        ):
            db.upsert_candles("BTCUSDT", "1d", [{"t": at, "o": close, "h": close, "l": close, "c": close, "v": 9999}], fetched)
        db.c.commit()
    turnover = (ReferenceQuoteTurnover(instrument, first_end, first_end + timedelta(hours=1), Decimal("250.125"), "a" * 64),
                ReferenceQuoteTurnover(instrument, second_end, second_end, Decimal("310.25"), "b" * 64))
    early = collect_reference_market_returns(db_path, (instrument,), turnover, first_end, second_end, second_end)
    assert [(row.simple_returns[0], row.traded_quote_volumes[0]) for row in early] == [(0.1, 250.125), (0.1, 310.25)]
    assert early[0].available_at == turnover[0].available_at
    later = collect_reference_market_returns(db_path, (instrument,), turnover, first_end, second_end, correction)
    assert later[:2] == early
    assert [row.period_end for row in later[2:]] == [first_end, second_end]
    assert all(row.available_at == correction for row in later[2:])
    assert later[2].simple_returns == (0.05,)
    path = tmp_path / "market-receipts.json"
    receipt = write_reference_market_archive(path, later)
    assert receipt == {"file": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}
    assert json.loads(path.read_bytes())["rows"][2]["market_sha256"] == later[2].market_sha256
    raw = json.dumps({"schema": "REFERENCE_TARGET_TURNOVER_V1", "rows": [asdict(row) for row in turnover]}, default=str).encode()
    turnover_path = tmp_path / "turnover.json"
    turnover_path.write_bytes(raw)
    cli_path = tmp_path / "cli-market.json"
    assert main(["--data", str(tmp_path), "export-target-market", "--symbols", "BTCUSDT",
                 "--start", first_end.isoformat(), "--end", second_end.isoformat(), "--through", correction.isoformat(),
                 "--turnover", str(turnover_path), "--turnover-sha256", sha256(raw).hexdigest(), "--output", str(cli_path)]) == 0
    assert cli_path.read_bytes() == path.read_bytes()
    assert json.loads(capsys.readouterr().out)["rows"] == 4


def test_target_research_cli_exports_gross_forecast_without_late_revision_leakage(tmp_path, capsys):
    from hashlib import sha256

    from gym.services.trading.reference_target_research_export import (
        collect_reference_gross_forecasts,
    )

    live = tmp_path / "live"
    live.mkdir()
    db_path = live / "market.db"
    db = MarketDB(db_path)
    day = timedelta(days=1)
    opening = START.replace(hour=0)
    cutoff = opening + 130 * day
    symbols = ("wallex:BTCUSDT",)
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex("BTCUSDT"), {}, {}, "test", opening)
        for i in range(144):
            at = opening + i * day
            price = 100 + i + i % 7
            db.upsert_candles("BTCUSDT", "1d", [{"t": at, "o": price, "h": price + 2, "l": price - 2,
                                                  "c": price, "v": 100}], at + day)
        db.c.commit()
    before = collect_reference_gross_forecasts(db_path, symbols, cutoff, cutoff + day, 2)
    assert len(before) == 2 and before[0].gross_returns[0] > 0
    assert before[0].valid_until == cutoff + day and before[0].available_at == cutoff
    writer = MarketDB(db_path)
    with closing(writer.c):
        revise = {"t": cutoff - day, "o": 100, "h": 110, "l": 90, "c": 100, "v": 100}
        writer.upsert_candles("BTCUSDT", "1d", [revise], cutoff + timedelta(hours=5))
        writer.c.commit()
    after = collect_reference_gross_forecasts(db_path, symbols, cutoff, cutoff + day, 2)
    assert after[0] == before[0] and after[1].research_sha256 != before[1].research_sha256
    assert after[1].gross_returns != before[1].gross_returns
    archive = tmp_path / "research.json"
    assert main(["--data", str(tmp_path), "export-target-research", "--symbols", "BTCUSDT",
                 "--start", cutoff.isoformat(), "--end", (cutoff + day).isoformat(), "--horizon-days", "2",
                 "--output", str(archive)]) == 0
    assert json.loads(capsys.readouterr().out) == {"file": archive.name, "rows": 2,
                                                 "sha256": sha256(archive.read_bytes()).hexdigest()}

    calibrated_at = cutoff + 8 * day
    assert collect_reference_gross_forecasts(db_path, symbols, cutoff, cutoff, 2, calibration_samples=3) == ()
    initial = collect_reference_gross_forecasts(db_path, symbols, calibrated_at, calibrated_at + day, 2, calibration_samples=3)
    assert len(initial) == 2 and initial[0].uncertainty_root[0][0] > 0
    writer = MarketDB(db_path)
    with closing(writer.c):
        later = {"t": calibrated_at - 2 * day, "o": 152, "h": 155, "l": 150, "c": 152, "v": 100}
        writer.upsert_candles("BTCUSDT", "1d", [later], calibrated_at + timedelta(hours=5))
        writer.c.commit()
    revised = collect_reference_gross_forecasts(db_path, symbols, calibrated_at, calibrated_at + day, 2, calibration_samples=3)
    assert revised[0] == initial[0] and revised[1].uncertainty_root != initial[1].uncertainty_root
    calibrated_archive = tmp_path / "calibrated.json"
    assert main(["--data", str(tmp_path), "export-target-research", "--symbols", "BTCUSDT",
                 "--start", calibrated_at.isoformat(), "--end", (calibrated_at + day).isoformat(), "--horizon-days", "2",
                 "--calibration-samples", "3", "--output", str(calibrated_archive)]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == 2
    assert json.loads(calibrated_archive.read_bytes())["rows"][1]["uncertainty_root"] == [list(revised[1].uncertainty_root[0])]


def test_gross_forecast_uncertainty_can_use_benchmark_closes_reported_after_issuance(tmp_path):
    from math import sqrt
    from statistics import stdev

    from gym.services.trading.reference_target_research_export import (
        collect_reference_gross_forecasts,
    )

    db_path = tmp_path / "market.db"
    day = timedelta(days=1)
    opening = START.replace(hour=0)
    cutoff = opening + 138 * day
    db = MarketDB(db_path)
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex("BTCUSDT"), {}, {}, "test", opening)
        for i in range(139):
            at = opening + i * day
            price = 100 + i + i % 7
            bar = {"t": at, "o": price, "h": price + 2, "l": price - 2, "c": price, "v": 100}
            db.upsert_candles("BTCUSDT", "1d", [bar], at + day + timedelta(hours=2))
        db.c.commit()
    forecasts = collect_reference_gross_forecasts(db_path, ("wallex:BTCUSDT",), cutoff, cutoff, 2, calibration_samples=3)
    fitted, = forecasts
    assert fitted.available_at == cutoff
    assert fitted.uncertainty_root[0][0] > 0

    raw = collect_reference_gross_forecasts(db_path, ("wallex:BTCUSDT",), cutoff - 8 * day, cutoff, 2)
    by_time = {row.effective_at: row.gross_returns[0] for row in raw}
    errors = []
    for elapsed in (4, 6, 8):
        start_idx = 138 - elapsed - 1
        end_idx = start_idx + 2
        buy = 100 + start_idx + start_idx % 7
        sell = 100 + end_idx + end_idx % 7
        errors.append(sell / buy - 1 - by_time[cutoff - elapsed * day])
    expected = stdev(errors) / sqrt(3)
    assert abs(fitted.uncertainty_root[0][0] - expected) < 1e-12
