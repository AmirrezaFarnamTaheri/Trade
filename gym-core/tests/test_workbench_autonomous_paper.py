"""Public CLI commands preserve pinned inputs and exact treasury partitions."""

import json

from gym.adapters.store import MarketDB
from gym.cli import main
from gym.services.local_data_adaptation import load_adapted_local_data
from tests.test_autonomous_paper import native_fixture
from tests.test_autonomous_paper import request as autonomous_request
from tests.test_autonomous_paper_adaptation import adapted_fixture, adapted_request
from tests.test_local_data_adaptation import request as adaptation_request
from tests.test_workbench_cli import write


def test_local_adaptation_cli_preserves_source_and_immutable_bundle(tmp_path, capsys):
    value = adaptation_request(tmp_path)
    source = tmp_path / "BTCUSDT.csv"
    original = source.read_bytes()
    path = write(tmp_path / "adapt.json", value)
    args = ["workbench", "adapt-local-data", path, "--output-root", str(tmp_path / "bundles")]
    assert main(args) == 0
    receipt = json.loads(capsys.readouterr().out)
    bundle = load_adapted_local_data(receipt["manifest_path"], receipt["manifest_sha256"])
    assert receipt["quotes"] == 1
    assert bundle["quotes"][0]["synthetic"] is True
    assert bundle["quotes"][0]["observed"] is False
    assert bundle["calibration"][0]["study"]["spread_bps"] == "16.71"
    assert source.read_bytes() == original
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == receipt


def test_autonomous_cli_reserves_treasury_and_retries_the_frozen_source(tmp_path, capsys):
    native_fixture(tmp_path / "source").c.close()
    path = write(tmp_path / "request.json", autonomous_request())
    args = ["workbench", "autonomous-paper", str(tmp_path / "runs"), path,
            "--market-root", str(tmp_path / "source"), "--store", "demo"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    account, = result["report"]["accounts"]
    assert account["status"] == "REPLAYED"
    assert account["treasury"]["investable_quanta"] == 700_000_000
    assert account["conservation"]["modeled_liability_payments"] == "200"
    assert account["conservation"]["treasury_closing_cash"] == "100"
    assert account["targets"] and account["generated_intents"]
    assert result["report"]["financial_account_updated"] is result["report"]["funded_authority"] is False
    database = MarketDB(tmp_path / "source" / "market.db")
    database.c.execute("DELETE FROM book_top")
    database.c.close()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result


def test_local_adaptation_cli_refuses_wrong_source_pin(tmp_path, capsys):
    value = adaptation_request(tmp_path)
    value["datasets"][0]["sha256"] = "0" * 64
    path = write(tmp_path / "wrong-pin.json", value)
    output = tmp_path / "absent"
    assert main(["workbench", "adapt-local-data", path, "--output-root", str(output)]) == 2
    assert "SHA-256 mismatch" in capsys.readouterr().err
    assert not output.exists()


def test_autonomous_cli_consumes_a_pinned_adaptation_and_generates_native_fills(tmp_path, capsys):
    receipt = adapted_fixture(tmp_path)
    path = write(tmp_path / "request.json", adapted_request())
    args = ["workbench", "autonomous-paper", str(tmp_path / "runs"), path,
            "--adapted-manifest", receipt["manifest_path"],
            "--adapted-manifest-sha256", receipt["manifest_sha256"]]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    account, = result["report"]["accounts"]
    assert result["report"]["source"]["location"]["manifest_sha256"] == receipt["manifest_sha256"]
    assert account["conservation"]["status"] == "EXACT"
    assert account["treasury"]["investable_quanta"] == 700_000_000
    for symbol, market in account["portfolio"]["markets"].items():
        buys = [row for row in market["orders"] if row["side"] == "BUY" and row["status"] == "FILLED"]
        assert buys and all(row["fee_ccy"] == symbol[:-4] for row in buys)
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result
