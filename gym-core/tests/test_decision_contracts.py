from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.bars import Bar, BarSpec
from gym.domain.decision_contracts import (
    CLOCK_NAMES,
    PlannedClock,
    assess_decision_context,
    aware,
    decision_context_from_body,
)
from gym.domain.forecasts.proposals import (
    DirectionalForecast,
    SignalProvenance,
    TargetExposure,
)
from gym.domain.strategies.majors_swing import MajorsSwingController
from gym.domain.strategy import Snapshot
from gym.domain.target_protocol import LegacyStrategyAdapter, TargetIntent

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)
FRAME = "a" * 64
D = Decimal


def at(seconds=0):
    return (NOW + timedelta(seconds=seconds)).isoformat()


def body():
    windows = {"observation": (-60, 0), "lookback": (-86400, 0), "forecast": (0, 86400),
               "decision": (0, 0), "execution": (0, 300)}
    clocks = [{"name": name, "mode": "INTERVAL", "start": at(windows[name][0]), "end": at(windows[name][1]),
               "rule": "synthetic elapsed UTC interval"} if name in windows else
              {"name": name, "mode": "EVENT", "start": at(), "end": None,
               "rule": "on separately verified lifecycle event; no assumed cash availability"}
              for name in CLOCK_NAMES]
    return {"schema": "decision-context/1", "owner_id": "synthetic-owner", "mandate_id": "research-mandate",
            "purpose": "RESEARCH", "venue_id": "paper", "account_id": "sandbox", "instrument_id": "BTCUSDT",
            "snapshot_id": FRAME, "financial_state_seq": 0, "financial_state_sha256": "b" * 64,
            "evidence_sha256s": ["c" * 64], "timing": {"decision_at": at(), "availability_cutoff": at(),
            "knowledge_basis": "ACTUAL_RECEIPT", "calendar_id": "SYNTHETIC_UTC", "calendar_version": "1",
            "clocks": clocks}}


def snapshot(**changes):
    bar = Bar("BTCUSDT", BarSpec("1min"), NOW - timedelta(seconds=60), NOW, NOW,
              D(100), D(100), D(100), D(100), D(1), 1)
    snap = Snapshot(NOW, "BTCUSDT", bar, D(100), D(101), NOW)
    return replace(snap, **changes)


def context(snap=None):
    b = body()
    if snap is not None:
        b["snapshot_id"] = snap.id
    return decision_context_from_body(b)


def provenance():
    return SignalProvenance("engine", "strategy", "model-1", "1" * 64, FRAME, "2" * 64, "3" * 64)


def test_roundtrip_digest_and_assessment_distinguish_declared_from_verified():
    c = context()
    assert decision_context_from_body(c.to_dict()) == c
    assert len(c.sha256) == 64
    r = assess_decision_context(body())
    assert r["status"] == "DECLARED_CLOCKS_CONSISTENT"
    assert r["source_authenticity"] == r["owner_authorization"] == r["calendar_qualification"] == "UNVERIFIED"
    assert r["funded_authority"] is r["order_submitted"] is r["realized_execution_or_settlement"] is False
    assert replace(c, mandate_id="different-mandate").sha256 != c.sha256


@pytest.mark.parametrize("name", [n for n in CLOCK_NAMES if n != "decision"])
def test_unknown_clocks_are_preserved_and_refused_at_proposal_binding(name):
    b = body()
    b["timing"]["clocks"][CLOCK_NAMES.index(name)] = {"name": name, "mode": "UNKNOWN", "start": None,
                                                     "end": None, "rule": "missing actual evidence"}
    assert assess_decision_context(b)["unresolved_clocks"] == [name]
    c = decision_context_from_body(b)
    with pytest.raises(ValueError, match="unresolved"):
        c.validate_scope(FRAME, "BTCUSDT")


@pytest.mark.parametrize("name", ["observation", "lookback", "holding", "settlement", "rebalance"])
def test_not_applicable_requires_explicit_reason_and_never_invents_time(name):
    b = body()
    b["timing"]["clocks"][CLOCK_NAMES.index(name)] = {"name": name, "mode": "NOT_APPLICABLE",
                                                     "start": None, "end": None, "rule": "research case does not use this clock"}
    assert assess_decision_context(b)["unresolved_clocks"] == []


@pytest.mark.parametrize(("name", "mode", "start", "end", "rule"), [
    ("missing", "INTERVAL", NOW, NOW, "x"), ("observation", [], NOW, NOW, "x"),
    ("observation", "INTERVAL", NOW, NOW - timedelta(seconds=1), "x"),
    ("holding", "EVENT", NOW, NOW, "x"), ("holding", "EVENT", None, None, "x"),
    ("holding", "UNKNOWN", NOW, None, "x"), ("holding", "NOT_APPLICABLE", None, NOW, "x"),
    ("holding", "UNKNOWN", None, None, ""), ("holding", "UNKNOWN", None, None, "x" * 1025),
])
def test_invalid_clock_is_refused(name, mode, start, end, rule):
    with pytest.raises(ValueError):
        PlannedClock(name, mode, start, end, rule)


@pytest.mark.parametrize("stamp", [None, "2026-12-04", NOW.replace(tzinfo=None), True])
def test_typed_clock_requires_timezone(stamp):
    with pytest.raises(ValueError):
        aware(stamp)


@pytest.mark.parametrize(("key", "value"), [
    ("owner_id", ""), ("mandate_id", "bad name"), ("purpose", []), ("purpose", "BUY"),
    ("financial_state_seq", True), ("financial_state_seq", -1), ("financial_state_seq", 2**63),
    ("financial_state_sha256", "not-a-hash"), ("evidence_sha256s", []),
    ("evidence_sha256s", ["c" * 64] * 2), ("evidence_sha256s", ["c" * 64] * 65),
    ("evidence_sha256s", [[]]), ("schema", "decision-context/2"),
])
def test_invalid_context_fails_strictly(key, value):
    b = body()
    b[key] = value
    with pytest.raises(ValueError):
        decision_context_from_body(b)


@pytest.mark.parametrize("mutation", ["extra", "missing-clock", "duplicate-clock", "wrong-order", "not-list",
                                      "future-cut", "basis", "calendar", "decision", "future-lookback",
                                      "past-forecast", "empty-forecast", "early-settlement", "event-observation"])
def test_invalid_temporal_protocol(mutation):
    b = body()
    t = b["timing"]
    if mutation == "extra":
        b["extra"] = 1
    if mutation == "missing-clock":
        t["clocks"].pop()
    if mutation == "duplicate-clock":
        t["clocks"][-1] = deepcopy(t["clocks"][-2])
    if mutation == "wrong-order":
        t["clocks"].reverse()
    if mutation == "not-list":
        t["clocks"] = tuple(t["clocks"])
    if mutation == "future-cut":
        t["availability_cutoff"] = at(1)
    if mutation == "basis":
        t["knowledge_basis"] = "ASSUMED"
    if mutation == "calendar":
        t["calendar_version"] = ""
    if mutation == "decision":
        t["clocks"][3]["end"] = at(1)
    if mutation == "future-lookback":
        t["clocks"][1]["end"] = at(1)
    if mutation == "past-forecast":
        t["clocks"][2]["start"] = at(-1)
    if mutation == "empty-forecast":
        t["clocks"][2]["end"] = at()
    if mutation == "early-settlement":
        t["clocks"][6].update(mode="INTERVAL", start=at(-2), end=at(-1))
    if mutation == "event-observation":
        t["clocks"][0].update(mode="EVENT", end=None)
    with pytest.raises(ValueError):
        decision_context_from_body(b)


def test_elapsed_time_uses_real_instants_and_public_reconstruction_is_labelled(monkeypatch):
    monkeypatch.setitem(globals(), "NOW", datetime.fromisoformat("2026-11-01T01:30:00-04:00"))
    b = body()
    b["timing"]["knowledge_basis"] = "PUBLIC_RECONSTRUCTION"
    b["timing"]["clocks"][2].update(start="2026-11-01T01:30:00-04:00", end="2026-11-01T01:30:00-05:00")
    c = decision_context_from_body(b)
    c.timing.validate_horizon(3600)
    with pytest.raises(ValueError):
        c.timing.validate_horizon(True)
    with pytest.raises(ValueError):
        c.timing.validate_horizon(86400)
    assert assess_decision_context(b)["knowledge_basis"] == "PUBLIC_RECONSTRUCTION"


@pytest.mark.parametrize("action", ["BUY_REQUEST", "SELL_REQUEST", "HOLD", "ABSTAIN_WARMUP"])
def test_legacy_adapter_preserves_economics_and_explicit_context(action):
    class Strategy:
        def decide(self, snap, holding): return action, D("0.5"), ("synthetic",), "feature"
    snap = snapshot()
    kwargs = {"held_base_qty": D(1), "free_cash_quote": D(100), "equity_quote": D(200)}
    old = LegacyStrategyAdapter(Strategy()).evaluate(snap, **kwargs)
    new = LegacyStrategyAdapter(Strategy()).evaluate(snap, context=context(snap), **kwargs)
    assert replace(new, context=None) == old
    assert new.context.snapshot_id == snap.id


@pytest.mark.parametrize("defect", ["future-bar", "forming", "future-quote", "missing-quote-clock", "mismatch", "expiry"])
def test_causal_rejection_happens_before_strategy_state_mutation(defect):
    class Strategy:
        calls = 0
        def decide(self, snap, holding):
            self.calls += 1
            return "HOLD", D(0), (), ""
    snap = snapshot()
    if defect == "future-bar":
        snap = replace(snap, bar=replace(snap.bar, avail=NOW + timedelta(seconds=1)))
    if defect == "forming":
        snap = replace(snap, bar=replace(snap.bar, forming=True))
    if defect == "future-quote":
        snap = replace(snap, quote_time=NOW + timedelta(seconds=1))
    if defect == "missing-quote-clock":
        snap = replace(snap, quote_time=None)
    c = context(snap)
    if defect == "mismatch":
        c = replace(c, snapshot_id="other")
    strategy = Strategy()
    adapter = LegacyStrategyAdapter(strategy, default_ttl_s=301 if defect == "expiry" else 300)
    with pytest.raises(ValueError):
        adapter.evaluate(snap, held_base_qty=D(0), free_cash_quote=D(100), equity_quote=D(100), context=c)
    assert strategy.calls == 0


@pytest.mark.parametrize("neutral", [False, True])
def test_current_controller_binds_the_same_context_without_changing_targets(neutral):
    kwargs = dict(provenance=provenance(), venue_id="paper", account_id="sandbox", instrument_id="BTCUSDT",
                  raw_signals={} if neutral else {"trend": 2.0}, signal_scalers={"trend": 1.0},
                  signal_weights={"trend": 1.0}, signal_corr=None, sample_count=100, ann_vol=0.2, downside_ann_vol=0.25)
    controller = MajorsSwingController()
    old = controller.build_forecast_and_target(**kwargs)
    new = controller.build_forecast_and_target(**kwargs, context=context())
    assert tuple(replace(p, context=None) for p in new) == old
    assert new[0].context is new[1].context
    with pytest.raises(ValueError):
        controller.build_forecast_and_target(**kwargs, context=replace(context(), account_id="other"))


def test_direct_proposals_refuse_mismatched_context_and_keep_legacy_none():
    p = provenance()
    f = DirectionalForecast(p, "BTCUSDT", 86400, D(0), D(1), D(1), D(0), D(0), (D(0), D(1)), 5)
    t = TargetExposure(p, "paper", "sandbox", "BTCUSDT", D(0), D(0), "NORMAL", True, D(0))
    assert f.context is t.context is None
    with pytest.raises(ValueError):
        replace(f, context={})
    with pytest.raises(ValueError):
        replace(t, context={})
    with pytest.raises(ValueError):
        replace(f, context=replace(context(), instrument_id="ETHUSDT"))
    with pytest.raises(ValueError):
        replace(t, context=replace(context(), venue_id="other"))
    with pytest.raises(ValueError):
        replace(context(), timing=None)
    with pytest.raises(ValueError):
        replace(context(), evidence_sha256s=["c" * 64])
    with pytest.raises(ValueError):
        replace(context().timing, clocks=list(context().timing.clocks))
    with pytest.raises(ValueError):
        TargetIntent(1, None, NOW, NOW + timedelta(seconds=300), D(0), D(0), "ABSTAIN", None, (), {}, context={})
