from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.store import MarketDB
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import InstrumentId
from gym.domain.rebalance_planner import (
    AccountHoldings,
    DecisionSnapshot,
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
)
from gym.domain.strategy import digest
from gym.domain.target_portfolio import NormalizedTargetProblem, TargetAsset
from gym.services.trading.reference_v2 import ReferenceV2Ledger, rules_history
from tests.support import START


def test_v2_future_reality_revision_preserves_earlier_actions_and_blocks_after_arrival(tmp_path):
    symbol = "BTCUSDT"
    db = MarketDB(tmp_path / "market.db")
    day = timedelta(days=1)
    active = InstrumentRealityBundle(
        "wallex:" + symbol, "DEFAULT", "ACTIVE", "epoch-1", AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6),
        START, None, START, "initial-rules",
    )
    halt = replace(active, market_status="HALTED", known_from=START + day, source_ref="halt-revision")
    epoch = replace(active, denomination_epoch="epoch-2", known_from=START + day * 2, source_ref="new-denomination")
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex(symbol), {}, {
            "stepSize": 6, "tickSize": 2, "minQty": "0.000001", "minNotional": "1",
        }, "first-seen-test", START)
        original = record_instrument_reality(db.c, active)
        baseline = rules_history(db.c, (symbol,))
        revised = record_instrument_reality(db.c, halt)
        new_epoch = record_instrument_reality(db.c, epoch)
        with_future = rules_history(db.c, (symbol,))

    control = ReferenceV2Ledger(Decimal(100), path=tmp_path / "control.db", history=baseline)
    treatment = ReferenceV2Ledger(Decimal(100), path=tmp_path / "treatment.db", history=with_future)
    prices = {symbol: Decimal(10)}
    for ledger in (control, treatment):
        ledger.rebalance_to_targets(START, {symbol: Decimal(".3")}, prices)
        ledger.rebalance_to_targets(START + day - timedelta(seconds=1), {symbol: Decimal(".4")}, prices)
        ledger.rebalance_to_targets(START + day, {symbol: Decimal(".6")}, prices)

    assert control.transitions[:2] == treatment.transitions[:2]
    before, = treatment.transitions[0]["intents"]
    assert before["status"] == "SETTLED" and before["vintage_sha256"] == original
    assert control.transitions[2]["intents"][0]["status"] == "SETTLED"
    denied, = treatment.transitions[2]["intents"]
    assert denied["status"] == "MARKET_STATUS_HALTED" and denied["vintage_sha256"] == revised
    assert treatment.transitions[2]["journal_head"] == treatment.transitions[1]["journal_head"]
    treatment.rebalance_to_targets(START + day * 2, {symbol: Decimal(".8")}, prices)
    rejected, = treatment.transitions[3]["intents"]
    assert rejected["status"] == "DENOMINATION_EPOCH_CHANGE" and rejected["vintage_sha256"] == new_epoch
    assert treatment.store.verify() == treatment.head

    scheduled = ReferenceV2Ledger(Decimal(100), path=tmp_path / "certified.db", history=baseline)
    quote = MarketQuoteSnapshot(Decimal(10), Decimal(10), Decimal(10), Decimal(10), Decimal(10), 0, "paper")
    limits = ExecutionConstraints(frozenset({symbol}), "USDT", Decimal(0), fee_mode="quote",
                                  rules={symbol: LotRule(6, Decimal(0), Decimal(1))})
    snapshot = DecisionSnapshot(START, AccountHoldings(Decimal(100), {}), {symbol: quote}, {}, limits)
    asset = TargetAsset("wallex:BTCUSDT", "wallex", "BTC", 0, .1, .4, 0, 0, 0, 0, 0, .03, 1_000)
    problem = NormalizedTargetProblem((asset,), 100, .1, .9, .8, (("wallex", 20),), (("BTC", .4),),
                                      (), (), (), (), 0, 0, 0)
    with pytest.raises(ValueError, match="available by"):
        scheduled.execute_target_snapshot(snapshot, problem, available_at=START + day)
    assert scheduled.head is None
    scheduled.execute_target_snapshot(snapshot, problem, available_at=START)
    transition, = scheduled.transitions
    decision = transition["target_decision"]
    assert decision["status"] == "CERTIFIED_TARGET"
    assert Decimal(decision["weights"][symbol]) == Decimal(".2")
    assert transition["decision_frame"]["header"]["feature_artifacts_ref"]["digest_sha256"] == digest(decision)
    order, = transition["intents"]
    assert order["status"] == "SETTLED" and order["parent_settlements"] == []
    assert scheduled.cash == Decimal(80) and scheduled.units[symbol] == Decimal(2)
    assert scheduled.store.verify() == scheduled.head
    with pytest.raises(ValueError, match="holdings do not match"):
        scheduled.execute_target_snapshot(snapshot, problem, available_at=START)

    current = replace(snapshot, at=START + day, holdings=AccountHoldings(scheduled.cash, scheduled.units))
    blocked = replace(problem, max_gross_weight=.10,
                      assets=(replace(asset, current_weight=.2, locked_base_value_quote=20),))
    head = scheduled.head
    assert scheduled.execute_target_snapshot(current, blocked, available_at=START) == []
    assert scheduled.transitions[-1]["target_decision"]["status"] == "HOLD_CURRENT_OR_MONOTONE_REDUCE"
    assert scheduled.transitions[-1]["intents"] == [] and scheduled.head == head
