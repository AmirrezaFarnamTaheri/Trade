"""Semantic receipts for pinned OHLCV, dated venue scenarios and immutable output."""

import copy
import csv
import sqlite3
from decimal import ROUND_UP, Decimal, Inexact, Rounded, localcontext
from hashlib import sha256
from pathlib import Path

import pytest

from gym.domain.strategy import digest
from gym.services.local_data_adaptation import adapt_local_data, load_adapted_local_data
from gym.services.local_data_files import canonical

REPO = Path(__file__).resolve().parents[2]
AGGREGATE = REPO / "evidence/studies/execution-and-venues/venue-execution-cost.json"
ROUTING = REPO / "docs/architecture/astra-review/market-extension/venue_routing_books.csv"


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def dataset(tmp_path, *, symbol="BTCUSDT", source_venue="local", quote="USDT", unit="USDT", volume_unit="BASE", rows=None):
    path = tmp_path / (symbol + ".csv")
    rows = rows or [{"t": "2026-12-01T00:00:00Z", "o": "101.17", "h": "103", "l": "100", "c": "101.17", "v": "10"}]
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return {"path": str(path), "sha256": pin(path), "format": "OHLCV_CSV_V1", "source_venue": source_venue,
            "symbol": symbol, "base": symbol[:-len(quote)], "quote": quote, "source_price_unit": unit,
            "volume_unit": volume_unit, "period_seconds": 3600,
            "columns": {"start": "t", "open": "o", "high": "h", "low": "l", "close": "c", "volume": "v",
                        "received_at": None, "available_at": None},
            "time_format": "ISO8601", "availability": {"mode": "MODELED_PERIOD_END", "lag_seconds": 0}}


def scenario(symbol="BTCUSDT", venue="wallex", name=None):
    return {"scenario_id": name or venue + "-" + symbol, "venue": venue, "symbol": symbol,
            "spread_multiplier": "1", "depth_multiplier": "0.5", "participation_rate": "0.1",
            "max_order_quote": "20", "max_price_age_seconds": 60, "volume_cap": "COMPLETED_BAR_PROXY",
            "fee": {"maker_rate": "0.0010", "taker_rate": "0.0013", "known_at": "2026-11-29T00:00:00Z", "basis": "DECLARED_SCENARIO"},
            "specification": {"price_decimals": 6, "qty_decimals": 8, "min_qty": "0.00000001", "min_notional": "1",
                              "known_at": "2026-11-29T00:00:00Z", "basis": "DECLARED_SCENARIO"}}


def request(tmp_path):
    return {"schema": "tradinggym-local-data-adaptation/1", "datasets": [dataset(tmp_path)],
            "study": {"path": str(AGGREGATE), "sha256": pin(AGGREGATE), "format": "VENUE_EXECUTION_COST_JSON",
                      "known_at": "2026-11-28T12:00:00Z"}, "scenarios": [scenario()], "synthetic_quotes": True,
            "calibration_application": "CAUSAL_FROM_KNOWN_AT", "purpose": "PAPER_EXECUTION_SCENARIO"}


def run(tmp_path, value):
    receipt = adapt_local_data(value, output_root=tmp_path / "adapted")
    return receipt, load_adapted_local_data(receipt["manifest_path"], receipt["manifest_sha256"])


def repin_body(tmp_path, body):
    path = tmp_path / "forged.json"
    path.write_bytes(canonical(body))
    return path, pin(path)


def test_real_aggregate_multivenue_calibration_and_atomic_exact_retry(tmp_path):
    value = request(tmp_path)
    value["datasets"].append(dataset(tmp_path, symbol="ETHUSDT"))
    value["scenarios"] += [scenario("BTCUSDT", "nobitex"), scenario("ETHUSDT")]
    before = [(item["path"], Path(item["path"]).read_bytes(), Path(item["path"]).stat().st_mtime_ns) for item in value["datasets"]]
    receipt, body = run(tmp_path, value)
    assert receipt["bars"] == 2 and receipt["quotes"] == 3
    by_id = {row["scenario_id"]: row for row in body["calibration"]}
    assert by_id["wallex-BTCUSDT"]["study"]["spread_bps"] == "16.71"
    assert by_id["nobitex-BTCUSDT"]["study"]["spread_bps"] == "12.03"
    assert by_id["wallex-ETHUSDT"]["study"]["bid_depth_quote"] == "1869.44"
    assert by_id["nobitex-BTCUSDT"]["fee"]["taker_rate"] == "0.0013"
    assert by_id["nobitex-BTCUSDT"]["fee"]["account_discount"] == "0"
    assert all(not flag for flag in body["manifest"]["eligibility"].values())
    assert all(row["event_at"] is None and row["received_at"] is None and not row["observed"] for row in body["quotes"])
    assert all("SYNTHETIC_SCENARIO" in row["flags"] for row in body["quotes"])
    output = Path(receipt["manifest_path"])
    modified = output.stat().st_mtime_ns
    assert adapt_local_data(value, output_root=tmp_path / "adapted") == receipt
    assert output.stat().st_mtime_ns == modified
    assert list(output.parent.iterdir()) == [output]
    for path, raw, original_time in before:
        assert Path(path).read_bytes() == raw and Path(path).stat().st_mtime_ns == original_time


def test_routing_uses_only_strict_sample_and_preserves_wallex_clock_uncertainty(tmp_path):
    value = request(tmp_path)
    value["study"].update(path=str(ROUTING), sha256=pin(ROUTING), format="VENUE_ROUTING_BOOKS_CSV")
    value["scenarios"].append(scenario(venue="nobitex"))
    _, body = run(tmp_path, value)
    profiles = {row["venue"]: row["study"] for row in body["calibration"]}
    assert profiles["wallex"]["scheduled_slots"] == profiles["nobitex"]["scheduled_slots"] == 16
    assert profiles["nobitex"]["samples"] == 1
    assert profiles["wallex"]["event_clock_basis"] == "LEGACY_EVENT_RECEIPT_ALIAS_UNPROVEN"
    assert not profiles["nobitex"]["raw_frame_attested"]


def test_research_without_synthetic_optin_preserves_unknown_availability(tmp_path):
    value = request(tmp_path)
    value.update(synthetic_quotes=False, purpose="RESEARCH_ONLY")
    value["datasets"][0]["availability"]["mode"] = "UNKNOWN"
    value["scenarios"][0]["specification"] = None
    receipt, body = run(tmp_path, value)
    assert receipt["quotes"] == 0 and body["quotes"] == []
    assert body["bars"][0]["received_at"] is body["bars"][0]["available_at"] is None
    assert body["bars"][0]["availability_basis"] == "RECEIPT_UNKNOWN"
    Path(value["datasets"][0]["path"]).unlink()
    assert load_adapted_local_data(receipt["manifest_path"], receipt["manifest_sha256"]) == body


def test_causal_quotes_exclude_preknowledge_prices_and_retrospective_is_explicit(tmp_path):
    value = request(tmp_path)
    value["purpose"] = "RESEARCH_ONLY"
    value["scenarios"][0]["fee"]["known_at"] = "2026-12-02T00:00:00Z"
    receipt, body = run(tmp_path, value)
    assert receipt["pre_calibration_quotes_excluded"] == 1 and not body["quotes"]
    value["purpose"] = "PAPER_EXECUTION_SCENARIO"
    with pytest.raises(ValueError, match="no usable causal"):
        run(tmp_path, value)
    value["calibration_application"] = "RETROSPECTIVE_SCENARIO"
    _, body = run(tmp_path, value)
    quote = body["quotes"][0]
    assert not quote["calibration_causal"] and "RETROSPECTIVE_CALIBRATION" in quote["flags"]
    assert quote["available_at"] == "2026-12-01T01:00:00.000000Z"
    assert quote["calibration_known_at"] == "2026-12-02T00:00:00.000000Z"


@pytest.mark.parametrize("volume_unit,expected_base,expected_quote", [("BASE", "10", None), ("QUOTE", None, "1")])
def test_explicit_nobitex_rial_conversion_preserves_volume_denomination(tmp_path, volume_unit, expected_base, expected_quote):
    value = request(tmp_path)
    value["datasets"] = [dataset(tmp_path, symbol="USDTTMN", source_venue="nobitex", quote="TMN", unit="IRR", volume_unit=volume_unit)]
    value["scenarios"] = [scenario("USDTTMN", "nobitex")]
    _, body = run(tmp_path, value)
    bar = body["bars"][0]
    assert bar["close"] == "10.117" and bar["price_divisor"] == "10"
    assert bar["quote"] == "TMN" and bar["source_price_unit"] == "IRR"
    assert bar["base_volume"] == expected_base and bar["quote_volume"] == expected_quote
    assert body["calibration"][0]["study"]["quote"] == "TMN"


def test_source_receipts_are_distinct_from_synthetic_quote_receipts_and_staleness(tmp_path):
    value = request(tmp_path)
    rows = [{"t": "2026-12-01T00:00:00Z", "o": "100", "h": "101", "l": "99", "c": "100", "v": "10",
             "received": "2026-12-01T01:00:10Z", "known": "2026-12-01T01:00:15Z"}]
    value["datasets"] = [dataset(tmp_path, rows=rows)]
    entry = value["datasets"][0]
    entry["columns"].update(received_at="received", available_at="known")
    entry["availability"]["mode"] = "SOURCE_RECEIPTS"
    _, body = run(tmp_path, value)
    quote = body["quotes"][0]
    assert quote["received_at"] is None and quote["source_received_at"] == "2026-12-01T01:00:10.000000Z"
    assert quote["available_at"] == "2026-12-01T01:00:15.000000Z"
    value["scenarios"][0]["max_price_age_seconds"] = 14
    value["purpose"] = "RESEARCH_ONLY"
    receipt, body = run(tmp_path, value)
    assert receipt["stale_price_quotes_excluded"] == 1 and not body["quotes"]


def test_capacity_uses_declared_haircuts_participation_and_lot_rounding(tmp_path):
    value = request(tmp_path)
    value["scenarios"][0].update(max_order_quote="1000", volume_cap="NONE")
    _, body = run(tmp_path, value)
    row = body["quotes"][0]
    assert Decimal(row["ask_capacity"]["capacity_quote"]) == Decimal("713.21") * Decimal("0.5") * Decimal("0.1")
    assert Decimal(row["ask_qty"]) * Decimal(row["ask"]) <= Decimal(row["ask_capacity"]["capacity_quote"])
    assert Decimal(row["ask_qty"]) + Decimal("0.00000001") > Decimal(row["ask_capacity"]["capacity_quote"]) / Decimal(row["ask"])
    value["scenarios"][0]["depth_multiplier"] = "0"
    _, body = run(tmp_path, value)
    assert body["quotes"][0]["ask_qty"] == body["quotes"][0]["bid_qty"] == "0"
    assert not body["quotes"][0]["ask_capacity"]["lot_feasible"]


def test_ambient_decimal_context_and_traps_cannot_change_artifact(tmp_path):
    value = request(tmp_path)
    baseline, _ = run(tmp_path, value)
    with localcontext() as hostile:
        hostile.prec, hostile.rounding, hostile.Emax, hostile.Emin = 6, ROUND_UP, 9, -9
        hostile.traps[Inexact] = hostile.traps[Rounded] = True
        repeated, body = run(tmp_path, value)
    assert repeated == baseline and body["quotes"]


def native_dataset(tmp_path, rows):
    path = tmp_path / "market.sqlite3"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE candle_vintages(instrument_id TEXT,resolution TEXT,t TEXT,fetched_at TEXT,o TEXT,h TEXT,l TEXT,c TEXT,v TEXT)")
        con.executemany("INSERT INTO candle_vintages VALUES(?,?,?,?,?,?,?,?,?)", rows)
    return {"path": str(path), "sha256": pin(path), "format": "NATIVE_CANDLE_VINTAGES_SQLITE", "source_venue": "wallex",
            "symbol": "BTCUSDT", "base": "BTC", "quote": "USDT", "source_price_unit": "USDT", "volume_unit": "BASE",
            "period_seconds": 3600, "resolution": "1h", "start": "2026-12-01T00:00:00Z", "end": "2026-12-02T00:00:00Z",
            "through": "2026-12-02T00:00:00Z"}


def test_native_snapshot_retains_real_fetch_clock_and_filters_forming_revision(tmp_path):
    value = request(tmp_path)
    value["datasets"] = [native_dataset(tmp_path, [
        ("wallex:BTCUSDT", "1h", "2026-12-01T00:00:00.000000Z", "2026-12-01T00:30:00.000000Z", "100", "101", "99", "100", "1"),
        ("wallex:BTCUSDT", "1h", "2026-12-01T00:00:00.000000Z", "2026-12-01T01:00:15.000000Z", "100", "101", "99", "100", "10"),
    ])]
    before = Path(value["datasets"][0]["path"]).read_bytes()
    _, body = run(tmp_path, value)
    assert body["manifest"]["sources"][0]["forming_rows_excluded"] == 1
    assert body["bars"][0]["availability_basis"] == "RETAINED_NATIVE_FETCH_RECEIPT"
    assert body["bars"][0]["received_at"] == body["bars"][0]["available_at"] == "2026-12-01T01:00:15.000000Z"
    assert Path(value["datasets"][0]["path"]).read_bytes() == before


def test_native_sql_text_filter_cannot_admit_future_offset_receipt(tmp_path):
    value = request(tmp_path)
    value["datasets"] = [native_dataset(tmp_path, [
        ("wallex:BTCUSDT", "1h", "2026-12-01T00:00:00.000000Z", "2026-12-01T23:59:00-10:00", "100", "101", "99", "100", "10"),
    ])]
    with pytest.raises(ValueError, match="parsed period or knowledge bounds"):
        run(tmp_path, value)


def test_native_wal_sidecar_is_refused_without_touching_original(tmp_path):
    value = request(tmp_path)
    value["datasets"] = [native_dataset(tmp_path, [])]
    Path(value["datasets"][0]["path"] + "-wal").write_bytes(b"not a self-contained snapshot")
    with pytest.raises(ValueError, match="self-contained"):
        run(tmp_path, value)


def test_offline_checkpointed_wal_mode_native_snapshot_is_supported_without_mutation(tmp_path):
    value = request(tmp_path)
    entry = native_dataset(tmp_path, [
        ("wallex:BTCUSDT", "1h", "2026-12-01T00:00:00.000000Z", "2026-12-01T01:00:15.000000Z", "100", "101", "99", "100", "10"),
    ])
    con = sqlite3.connect(entry["path"])
    con.execute("PRAGMA journal_mode=WAL")
    con.close()
    path = Path(entry["path"])
    original = path.read_bytes()
    assert original[18:20] == b"\x02\x02"
    entry["sha256"] = pin(path)
    value["datasets"] = [entry]
    _, body = run(tmp_path, value)
    assert body["bars"][0]["close"] == "100"
    assert path.read_bytes() == original
    assert not Path(entry["path"] + "-wal").exists()
    assert not Path(entry["path"] + "-shm").exists()


@pytest.mark.parametrize("case", ["unknown", "unit", "fee_discount", "spec", "live", "no_optin", "unmatched", "future_study"])
def test_unsupported_claims_and_missing_contracts_fail_closed(tmp_path, case):
    value = request(tmp_path)
    if case == "unknown":
        value["datasets"][0]["availability"]["mode"] = "UNKNOWN"
    elif case == "unit":
        value["datasets"][0]["source_price_unit"] = "IRT"
    elif case == "fee_discount":
        value["scenarios"][0]["fee"]["permanent_discount"] = "0.3"
    elif case == "spec":
        value["scenarios"][0]["specification"] = None
    elif case == "live":
        value["purpose"] = "LIVE_EXECUTION"
    elif case == "no_optin":
        value["synthetic_quotes"] = False
    elif case == "unmatched":
        value["scenarios"][0]["symbol"] = "XAUTUSDT"
    else:
        value["study"]["known_at"] = "2026-01-01T00:00:00Z"
    with pytest.raises(ValueError):
        run(tmp_path, value)
    assert not (tmp_path / "adapted").exists()


@pytest.mark.parametrize("field,value", [("c", "NaN"), ("v", "-1"), ("l", "102"), ("t", "2026-12-01T00:00:00"),
                                         ("t", "2026-12-01T00:00:00.0000001Z")])
def test_malformed_price_volume_or_time_is_not_normalized_away(tmp_path, field, value):
    request_value = request(tmp_path)
    row = {"t": "2026-12-01T00:00:00Z", "o": "101", "h": "102", "l": "100", "c": "101", "v": "10"}
    row[field] = value
    request_value["datasets"] = [dataset(tmp_path, rows=[row])]
    with pytest.raises(ValueError):
        run(tmp_path, request_value)


def test_dataset_pin_corruption_and_bundle_corruption_are_refused(tmp_path):
    value = request(tmp_path)
    receipt, _ = run(tmp_path, value)
    source = Path(value["datasets"][0]["path"])
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        run(tmp_path, value)
    bundle = Path(receipt["manifest_path"])
    bundle.write_bytes(bundle.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        load_adapted_local_data(bundle, receipt["manifest_sha256"])


def test_rehashed_quote_and_authority_tampering_are_refused(tmp_path):
    value = request(tmp_path)
    _, body = run(tmp_path, value)
    corrupt = copy.deepcopy(body)
    corrupt["quotes"][0]["bid"] = "1"
    corrupt["quotes"][0]["quote_sha256"] = digest({k: v for k, v in corrupt["quotes"][0].items() if k != "quote_sha256"})
    with pytest.raises(ValueError, match="derivation"):
        load_adapted_local_data(*repin_body(tmp_path, corrupt))
    body["manifest"]["eligibility"]["live_execution"] = True
    with pytest.raises(ValueError, match="authority-changing"):
        load_adapted_local_data(*repin_body(tmp_path, body))


def test_loader_binds_native_cost_model_and_specification_to_declared_request(tmp_path):
    value = request(tmp_path)
    _, body = run(tmp_path, value)
    calibration = body["calibration"][0]
    calibration["cost_model"]["fee_rate"] = "0"
    calibration["calibration_sha256"] = digest({key: value for key, value in calibration.items() if key != "calibration_sha256"})
    for quote in body["quotes"]:
        quote["calibration_sha256"] = calibration["calibration_sha256"]
        quote["quote_sha256"] = digest({key: value for key, value in quote.items() if key != "quote_sha256"})
    with pytest.raises(ValueError, match="declared fee, specification or cost model"):
        load_adapted_local_data(*repin_body(tmp_path, body))


def test_loader_rejects_rehashed_source_clock_policy_change(tmp_path):
    value = request(tmp_path)
    _, body = run(tmp_path, value)
    bar = body["bars"][0]
    bar["received_at"] = bar["available_at"]
    bar["bar_sha256"] = digest({key: value for key, value in bar.items() if key != "bar_sha256"})
    with pytest.raises(ValueError, match="declared availability policy"):
        load_adapted_local_data(*repin_body(tmp_path, body))


def test_base_participation_never_exceeds_declared_completed_base_volume(tmp_path):
    value = request(tmp_path)
    value["scenarios"][0].update(max_order_quote="1000", depth_multiplier="1")
    row = {"t": "2026-12-01T00:00:00Z", "o": "101", "h": "102", "l": "100", "c": "101", "v": "1"}
    value["datasets"] = [dataset(tmp_path, rows=[row])]
    _, body = run(tmp_path, value)
    quote = body["quotes"][0]
    assert Decimal(quote["bid_qty"]) <= Decimal("0.1")
    assert Decimal(quote["ask_qty"]) <= Decimal("0.1")


def test_failed_publication_leaves_originals_unchanged_and_retry_is_exact(tmp_path, monkeypatch):
    import gym.services.local_data_files as files

    value = request(tmp_path)
    before = Path(value["datasets"][0]["path"]).read_bytes()
    real_link = files.os.link
    monkeypatch.setattr(files.os, "link", lambda *args: (_ for _ in ()).throw(OSError("injected publication failure")))
    with pytest.raises(OSError, match="publication failure"):
        run(tmp_path, value)
    assert list((tmp_path / "adapted").iterdir()) == []
    assert Path(value["datasets"][0]["path"]).read_bytes() == before
    monkeypatch.setattr(files.os, "link", real_link)
    first, _ = run(tmp_path, value)
    second, _ = run(tmp_path, value)
    assert first == second


def test_path_symlinks_parent_traversal_and_existing_corrupt_output_are_refused(tmp_path):
    value = request(tmp_path)
    original = value["datasets"][0]["path"]
    link = tmp_path / "linked.csv"
    link.symlink_to(original)
    value["datasets"][0]["path"] = str(link)
    with pytest.raises(ValueError, match="links"):
        run(tmp_path, value)
    value["datasets"][0]["path"] = str(tmp_path / "child" / ".." / "BTCUSDT.csv")
    with pytest.raises(ValueError, match="traversal"):
        run(tmp_path, value)
    value["datasets"][0]["path"] = original
    receipt, _ = run(tmp_path, value)
    Path(receipt["manifest_path"]).write_bytes(b"{}")
    with pytest.raises(ValueError, match="SHA-256"):
        run(tmp_path, value)


def test_routing_depth_mismatch_is_not_treated_as_calibrated_capacity(tmp_path):
    value = request(tmp_path)
    rows = list(csv.DictReader(ROUTING.read_text().splitlines()))
    rows[0]["ask_depth"] = "1"
    path = tmp_path / "corrupt-study.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    value["study"].update(path=str(path), sha256=pin(path), format="VENUE_ROUTING_BOOKS_CSV")
    with pytest.raises(ValueError, match="summary differs"):
        run(tmp_path, value)


def test_duplicate_csv_semantics_and_empty_csv_are_refused(tmp_path):
    value = request(tmp_path)
    value["datasets"][0]["columns"]["high"] = "c"
    with pytest.raises(ValueError, match="multiple semantic"):
        run(tmp_path, value)
    value = request(tmp_path)
    path = Path(value["datasets"][0]["path"])
    path.write_text("t,o,h,l,c,v\n")
    value["datasets"][0]["sha256"] = pin(path)
    with pytest.raises(ValueError, match="no rows"):
        run(tmp_path, value)


def test_runnable_example_separates_synthetic_prices_and_real_pinned_study(tmp_path):
    from gym.services.local_data_adaptation_example import create_local_data_example

    example = create_local_data_example(tmp_path / "example", study_path=AGGREGATE)
    receipt, body = run(tmp_path, example["request"])
    assert example["synthetic_price_series"]
    assert example["retained_study_sha256"] == pin(AGGREGATE)
    assert receipt["bars"] == receipt["quotes"] == 60 and receipt["scenarios"] == 2
    assert {row["source_venue"] for row in body["bars"]} == {"synthetic"}
    assert {row["symbol"] for row in body["quotes"]} == {"BTCUSDT", "ETHUSDT"}
    assert create_local_data_example(tmp_path / "example", study_path=AGGREGATE) == example
