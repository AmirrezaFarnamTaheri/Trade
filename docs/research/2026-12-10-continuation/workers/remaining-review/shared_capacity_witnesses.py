"""Independent exact source-book, fee and joint-capacity reconstruction."""

from collections import defaultdict
from datetime import timedelta
from fractions import Fraction

from gym.domain.model import iso, parse_ts
from gym.domain.strategy import digest
from gym.services.autonomous_paper import autonomous_paper_research
from gym.services.data_portal import DataPortal
from tests.support import START
from tests.test_autonomous_paper import native_fixture
from tests.test_autonomous_paper_shared import shared_request


def test_joint_fills_match_source_books_fees_and_separate_accounts_exactly(tmp_path):
    database = native_fixture(tmp_path / "source")
    portal = DataPortal(database, venue="wallex")
    tops = {(symbol, iso(top.ts_avail)): top for symbol in ("BTCUSDT", "ETHUSDT")
            for top in portal.iter_tops(symbol, START, START + timedelta(minutes=30))}
    database.c.close()
    value = shared_request()
    value["capacity"]["max_participation"] = "0.006"
    for index, account in enumerate(value["accounts"]):
        account["cost"].update(fee_rate=("0.0031", "0.0067")[index], max_participation="0.004")
    outcome = autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    report = outcome["report"]
    consumed = defaultdict(Fraction)
    matches = {}
    sides = set()
    for declaration, account in zip(value["accounts"], report["accounts"], strict=True):
        balances = defaultdict(Fraction, USDT=Fraction(700))
        fee_rate = Fraction(declaration["cost"]["fee_rate"])
        assert account["native_inputs"]["shared_execution"]["group_source_sha256"] == digest(report["source"])
        for symbol, market in account["portfolio"]["markets"].items():
            base = symbol[:-4]
            for order in market["orders"]:
                if order["status"] != "FILLED":
                    continue
                side = order["side"]
                sides.add(side)
                top = tops[symbol, order["fill_time"]]
                quantity = Fraction(order["qty"])
                price = Fraction(top.ask if side == "BUY" else top.bid)
                gross = quantity * price
                fee = (quantity if side == "BUY" else gross) * fee_rate
                assert Fraction(order["price"]) == price
                assert Fraction(order["fee"]) == fee
                assert order["fee_ccy"] == (base if side == "BUY" else "USDT")
                if side == "BUY":
                    balances[base] += quantity - fee
                    balances["USDT"] -= gross
                else:
                    balances[base] -= quantity
                    balances["USDT"] += gross - fee
                consumed[symbol, order["fill_time"], side] += quantity
                matches[declaration["account_id"], symbol, order["ref"]] = quantity
                assert parse_ts(order["decision_time"]) < top.ts_avail
        assert all(amount >= 0 for amount in balances.values())
        assert dict(balances) == {asset: Fraction(amount) for asset, amount in account["portfolio"]["balances"].items()}
        combined = {**balances, "USDT": balances["USDT"] + 100}
        assert combined == {asset: Fraction(amount) for asset, amount in account["conservation"]["combined_balances"].items()}
        for intent in account["generated_intents"]:
            assert parse_ts(intent["quote_at"]) < parse_ts(intent["decision_at"]) < parse_ts(intent["arrival_at"])
    assert sides == {"BUY", "SELL"}
    saturated = 0
    for (symbol, at, side), quantity in consumed.items():
        top = tops[symbol, at]
        cap = Fraction(top.ask_qty if side == "BUY" else top.bid_qty) * Fraction("0.006")
        assert quantity <= cap
        saturated += quantity == cap
    assert saturated > 0
    observed = {}
    for event in report["shared_capacity"]["events"]:
        if event["status"] == "FILLED":
            key = event["account_scope"][1], event["symbol"], event["ref"]
            assert key not in observed
            observed[key] = Fraction(event["filled_quantity"])
    assert observed == matches
