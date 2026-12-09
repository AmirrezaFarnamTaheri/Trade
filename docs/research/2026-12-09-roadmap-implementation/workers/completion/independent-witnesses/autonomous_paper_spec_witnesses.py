"""Independent bridge witnesses: exact received-asset fees and account partitioning."""

import copy
import csv
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from tests.test_autonomous_paper_adaptation import adapted_fixture, adapted_request, run


def _triangle(inputs):
    for descriptor in inputs["datasets"]:
        path = Path(descriptor["path"])
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        base = Decimal(60000 if descriptor["symbol"] == "BTCUSDT" else 2000)
        for index, row in enumerate(rows):
            step = index if index < 13 else 26 - index
            close = base * (Decimal(1) + Decimal(step) / 100)
            row.update(open=str(close), high=str(close * Decimal("1.001")),
                       low=str(close * Decimal("0.999")), close=str(close))
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        descriptor["sha256"] = sha256(path.read_bytes()).hexdigest()


def test_received_asset_fee_arithmetic_and_balances_from_independent_fraction_sum(tmp_path):
    report = run(tmp_path, adapted_fixture(tmp_path, _triangle))["report"]
    account, = report["accounts"]
    actual = account["portfolio"]["balances"]
    expected = {"USDT": Fraction(700)}
    seen = set()
    for symbol, market in account["portfolio"]["markets"].items():
        base = symbol[:-4]
        expected[base] = Fraction(0)
        for order in market["orders"]:
            if order["status"] != "FILLED":
                continue
            seen.add(order["side"])
            quantity, price, fee = (Fraction(order[key]) for key in ("qty", "price", "fee"))
            if order["side"] == "BUY":
                assert order["fee_ccy"] == base
                assert fee == quantity * Fraction("0.0013")
                expected[base] += quantity - fee
                expected["USDT"] -= quantity * price
            else:
                assert order["fee_ccy"] == "USDT"
                assert fee == quantity * price * Fraction("0.0013")
                expected[base] -= quantity
                expected["USDT"] += quantity * price - fee
    assert seen == {"BUY", "SELL"}
    assert {key: Fraction(value) for key, value in actual.items()} == expected
    assert Fraction(account["conservation"]["combined_balances"]["USDT"]) == expected["USDT"] + 100
    assert report["source"]["observed_execution_evidence"] is False


def test_same_venue_and_currency_accounts_cannot_spend_each_others_reserved_cash(tmp_path):
    value = adapted_request()
    blocked = copy.deepcopy(value["accounts"][0])
    blocked.update(account_id="separate-poor-account", opening_cash="250")
    value["accounts"].append(blocked)
    report = run(tmp_path, adapted_fixture(tmp_path), value)["report"]
    trading, abstained = report["accounts"]
    assert trading["scope"]["venue_id"] == abstained["scope"]["venue_id"] == "wallex"
    assert trading["scope"]["account_id"] != abstained["scope"]["account_id"]
    assert trading["status"] == "REPLAYED"
    assert abstained["status"] == "NO_TRADE"
    assert abstained["reason"] == "TREASURY_OBLIGATIONS_UNFUNDED_OR_PAST_DUE"
    assert abstained["conservation"]["trading_opening_cash"] == "0"
    assert trading["conservation"]["trading_opening_cash"] == "700"
    assert all(row["conservation"]["status"] == "EXACT" for row in report["accounts"])
    assert report["cross_account_capacity"] == "INDEPENDENT_REPLAY_SCENARIOS_NOT_SHARED_MARKET_CAPACITY"
