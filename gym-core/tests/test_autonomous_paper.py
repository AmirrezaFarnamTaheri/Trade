"""Autonomous native portfolio decisions keep treasury and account scope exact."""

import copy
from datetime import timedelta

import pytest

from gym.domain.autonomous_paper import SCHEMA, validate_request
from gym.domain.strategy import digest
from gym.services.autonomous_paper_treasury import reserve_treasury
from tests.support import START


def request():
    return {"schema": SCHEMA, "request_id": "autonomous-1", "environment": "paper",
        "from": START.isoformat(), "to": (START + timedelta(minutes=30)).isoformat(), "resolution": "1min",
        "strategy": {"id": "ema-trend", "params": {"fast": 2, "slow": 3}},
        "mandate": {"owner_id": "declared-owner", "mandate_id": "autonomous-research"},
        "accounts": [{"account_id": "paper-1", "venue": "wallex", "quote_asset": "USDT", "quote_exponent": 6,
            "opening_cash": "1000", "opening_holdings": {}, "minimum_buffer": "100", "status": "ACTIVE",
            "access_expires_at": None, "symbols": ["BTCUSDT", "ETHUSDT"],
            "liabilities": [{"liability_id": "due-1", "amount": "200",
                "due_at": (START + timedelta(minutes=15)).isoformat(), "priority": 0, "evidence_ref": "declared:due-1"}],
            "policy": {"method": "equal", "max_weight": "0.4", "cash_buffer": "0.2", "rebalance": True},
            "cost": {"fee_rate": "0.001", "latency_ms": 500, "max_wait_s": 60,
                "max_participation": "0.1", "fee_assumption": "fee-in-received-asset"}}]}


def test_frozen_native_strategy_and_strict_cash_scope_contract():
    value = request()
    strategy = validate_request(value, START + timedelta(days=1))
    assert strategy.name == "ema-trend" and strategy.params["fast"] == 2
    mutations = [lambda x: x.update(environment="live"),
        lambda x: x["accounts"][0].update(opening_holdings={"BTC": "1"}),
        lambda x: x["accounts"][0].update(opening_cash="0.0000001"),
        lambda x: x["accounts"][0].update(receivables=[{"amount": "1000"}]),
        lambda x: x["strategy"].update(id="invented-learner"),
        lambda x: x["strategy"]["params"].update(fast=True),
        lambda x: x["accounts"][0]["policy"].update(usdt_fx_risk=True),
        lambda x: x["accounts"].append(copy.deepcopy(x["accounts"][0]))]
    for mutate in mutations:
        changed = copy.deepcopy(value)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_request(changed, START + timedelta(days=1))


def test_treasury_reserve_precedes_risk_allocation_and_never_uses_conditional_cash():
    value = request()
    account = value["accounts"][0]
    report = reserve_treasury(value, account, digest(value))
    assert report["opening_cash_quanta"] == 1_000_000_000
    assert report["ring_fenced_quanta"] == 300_000_000
    assert report["investable_quanta"] == 700_000_000
    assert report["ladder"]["baseline"]["feasible_on_declared_deadlines"] is True
    assert report["financial_reservation_created"] is False
    account["opening_cash"] = "250"
    blocked = reserve_treasury(value, account, digest(value))
    assert blocked["investable_quanta"] == 0
    assert blocked["reason"] == "TREASURY_OBLIGATIONS_UNFUNDED_OR_PAST_DUE"


@pytest.mark.parametrize("change,reason", [
    ({"status": "FROZEN"}, "ACCOUNT_ACCESS_UNAVAILABLE"),
    ({"status": "UNCONFIRMED_DEPOSIT"}, "ACCOUNT_ACCESS_UNAVAILABLE"),
    ({"access_expires_at": (START + timedelta(minutes=10)).isoformat()}, "ACCESS_DOES_NOT_COVER_REPLAY_HORIZON"),
])
def test_unavailable_scope_cannot_fund_trades(change, reason):
    value = request()
    value["accounts"][0].update(change)
    report = reserve_treasury(value, value["accounts"][0], digest(value))
    assert report["investable_quanta"] == 0 and report["reason"] == reason
