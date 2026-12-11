"""Independent boundary oracles for shared fills and the reference target layer."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext
from types import SimpleNamespace

import pytest

from gym.domain.model import BookTop, InstrumentId, iso
from gym.domain.portfolio_policy import conditional_gold_targets
from gym.domain.sim import CashBook, CostModel, SharedMarketReceipt, Spec
from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS

AT = datetime(2026, 1, 1, tzinfo=UTC)
CRYPTO = tuple(s for s in BASE_13_SYMBOLS if s != "XAUTUSDT")


def _receipt(*, shown=D(3), flags=frozenset(), cash=D(100), inventory=D(2), cost=None):
    top = BookTop("AUSDT", AT + timedelta(seconds=1), D(9), D(10), shown, shown, flags)
    book = CashBook({"USDT": cash, "A": inventory})
    args = (book, InstrumentId.wallex("AUSDT", "A", "USDT"), top,
            cost or CostModel(fee_rate=D(0), max_participation=D(1)), Spec(), [], {})
    return args


@pytest.mark.parametrize("field,value", [("used", {"BUY": D(-10)}), ("filled_refs", {"forged"})])
def test_shared_receipt_capacity_and_idempotency_state_cannot_be_injected(field, value):
    with pytest.raises(TypeError):
        SharedMarketReceipt(*_receipt(), **{field: value})


@pytest.mark.parametrize("cost", [CostModel(), CostModel(order_type="limit", max_participation=D(1)),
                                   CostModel(walk_depth=True, max_participation=D(1))])
def test_shared_receipt_refuses_execution_modes_without_its_capacity_contract(cost):
    with pytest.raises(ValueError):
        SharedMarketReceipt(*_receipt(cost=cost))


@pytest.mark.parametrize("side,quantity,ref", [("UNKNOWN", "1", "a"), ("BUY", "1", ""),
                                              ("BUY", "0", "a"), ("SELL", "-1", "a")])
def test_shared_receipt_invalid_intent_cannot_post_or_consume_capacity(side, quantity, ref):
    receipt = SharedMarketReceipt(*_receipt())
    balances = dict(receipt.book.balances)
    with pytest.raises(ValueError):
        receipt.execute(side, quantity, AT, D(10), ref)
    assert receipt.book.balances == balances
    assert receipt.book.postings == [] and receipt.used == {} and receipt.filled_refs == set()


@pytest.mark.parametrize("shown,flags,reason", [
    (D(3), frozenset({"CLOSED"}), "CLOSED_RECEIPT"),
    (None, frozenset(), "DISPLAYED_CAPACITY_UNAVAILABLE"),
    (D(0), frozenset(), "DISPLAYED_CAPACITY_UNAVAILABLE"),
    (D("NaN"), frozenset(), "DISPLAYED_CAPACITY_UNAVAILABLE"),
])
def test_shared_nonfill_is_a_complete_replayable_receipt(shown, flags, reason):
    receipt = SharedMarketReceipt(*_receipt(shown=shown, flags=flags))
    balances = dict(receipt.book.balances)
    assert receipt.execute("BUY", "1.25", AT, D(10), "intent-7") == {
        "ref": "intent-7", "side": "BUY", "decision_time": iso(AT), "status": "NONFILL",
        "requested_qty": "1.25", "cancelled_qty": "1.25", "reason": reason,
    }
    assert receipt.book.balances == balances and receipt.book.postings == []
    assert receipt.used == {} and receipt.filled_refs == set()


def test_shared_duplicate_nonfill_preserves_identity_and_reports_the_whole_unfilled_intent():
    receipt = SharedMarketReceipt(*_receipt())
    receipt.execute("BUY", "1", AT, D(10), "buy-once")
    before = (dict(receipt.book.balances), list(receipt.book.postings), dict(receipt.used))
    assert receipt.execute("BUY", "1.25", AT, D(10), "buy-once") == {
        "ref": "buy-once", "side": "BUY", "decision_time": iso(AT), "status": "NONFILL",
        "requested_qty": "1.25", "cancelled_qty": "1.25", "reason": "DUPLICATE_RECEIPT_FILL",
    }
    assert before == (receipt.book.balances, receipt.book.postings, receipt.used)


@pytest.mark.parametrize("side,cash,inventory,shown", [
    ("BUY", D(5), D(0), D(3)), ("SELL", D(0), D(".5"), D(3)),
    ("BUY", D(100), D(0), D(".5")),
])
def test_shared_fills_respect_settled_funds_and_positive_subunit_capacity(side, cash, inventory, shown):
    receipt = SharedMarketReceipt(*_receipt(cash=cash, inventory=inventory, shown=shown))
    result = receipt.execute(side, "1", AT, D(10), "bounded")
    assert result["status"] == "FILLED"
    assert D(result["qty"]) == D(".5")
    assert D(result["requested_qty"]) == 1 and D(result["cancelled_qty"]) == D(".5")
    signed = 1 if side == "BUY" else -1
    assert receipt.book.get("A") == inventory + signed * D(".5")
    quote_delta = D(5) if side == "BUY" else D("4.5")
    assert receipt.book.get("USDT") == cash - signed * quote_delta
    assert receipt.used == {side: D(".5")} and receipt.filled_refs == {"bounded"}


def _gold_panel(returns, *, gold_return=.1, first_price=100.0):
    def series(ret):
        return [SimpleNamespace(ts_start=AT - timedelta(days=22), ts_avail=AT - timedelta(days=21),
                                close=first_price, clock_complete=True),
                SimpleNamespace(ts_start=AT - timedelta(days=1), ts_avail=AT,
                                close=first_price * (1 + ret), clock_complete=True)]
    panel = {s: series(r) for s, r in zip(CRYPTO, returns, strict=False)}
    if gold_return is not None:
        panel["XAUTUSDT"] = series(gold_return)
    return panel


@pytest.mark.parametrize("returns,defensive", [
    ([-.1] * 10, True), ([-.1] * 9, False), ([0.0] * 10, True),
    ([.1] * 6 + [-.1] * 4, False), ([.1] * 5 + [-.1] * 5, False),
    ([.1] * 4 + [-.1] * 6, True),
])
def test_defensive_gold_requires_ten_observed_crypto_and_strictly_less_than_half_positive(returns, defensive):
    raw = {AT: {"BTCUSDT": .5}}
    adjusted, dates = conditional_gold_targets(_gold_panel(returns), raw, .95)
    assert dates == ({AT} if defensive else set())
    expected = {"BTCUSDT": .4, "XAUTUSDT": .19} if defensive else raw[AT]
    assert adjusted[AT] == pytest.approx(expected)
    assert raw == {AT: {"BTCUSDT": .5}}


@pytest.mark.parametrize("gold_return", [None, 0.0, -.1])
def test_missing_flat_or_falling_gold_does_not_authorize_an_extra_gold_budget(gold_return):
    adjusted, dates = conditional_gold_targets(_gold_panel([-.1] * 10, gold_return=gold_return),
                                                {AT: {"BTCUSDT": .5}}, .95)
    assert dates == {AT}
    assert adjusted[AT] == pytest.approx({"BTCUSDT": .4, "XAUTUSDT": 0.0})


def test_gold_budget_uses_positive_subunit_prices_and_scales_with_the_total_risk_budget():
    panel = _gold_panel([-.1] * 10, first_price=.5)
    adjusted, dates = conditional_gold_targets(panel, {AT: {"BTCUSDT": .1}}, .5)
    assert dates == {AT}
    # One fifth of a 50% budget is 10%; it is not the 30% absolute gold cap.
    assert adjusted[AT] == pytest.approx({"BTCUSDT": .08, "XAUTUSDT": .10})


@pytest.mark.parametrize("index", [0, 1])
def test_zero_endpoint_cannot_count_as_observed_crypto_momentum(index):
    panel = _gold_panel([-.1] * 10)
    panel[CRYPTO[0]][index].close = 0.0
    raw = {AT: {"BTCUSDT": .5}}
    assert conditional_gold_targets(panel, raw, .95) == (raw, set())


def test_defensive_gold_respects_remaining_gross_headroom_after_crypto_scaling():
    adjusted, dates = conditional_gold_targets(_gold_panel([-.1] * 10),
                                                {AT: {"BTCUSDT": .7, "XAUTUSDT": .1}}, .8)
    assert dates == {AT}
    assert adjusted[AT] == pytest.approx({"BTCUSDT": .56, "XAUTUSDT": .24})
    assert sum(adjusted[AT].values()) == pytest.approx(.8)


def _provider(monkeypatch, proposed, *, weak, gross=.95, limits=None):
    """A feasible solver answer isolates target-layer policy and dependency arguments."""
    import gym.domain.covariance_models as covariance
    import gym.domain.portfolio_policy as policy_module
    import gym.domain.strategy_sleeves as sleeves

    panel = _gold_panel([-.1 if weak else .1] * 10)
    names = tuple(s for s in BASE_13_SYMBOLS if s in proposed)
    signals = {AT: {s: object() for s in names}}
    dated_returns = object()
    cov = tuple(tuple(.01 if i == j else 0 for j in range(len(names))) for i in range(len(names)))
    calls = []
    monkeypatch.setattr(sleeves, "compute_slow_sleeves", lambda p, universe: signals)
    monkeypatch.setattr(covariance, "build_dated_returns_index", lambda p, universe: dated_returns)

    def horizon(data, active, cutoff):
        assert data is dated_returns and active == names and cutoff == AT
        return cov

    def solve(active, day, current, matrix, **kwargs):
        assert active == names and day == signals[AT] and matrix == cov
        assert current == tuple(.01 for _ in names)
        calls.append(kwargs)
        return tuple(proposed[s] for s in names)

    monkeypatch.setattr(covariance, "build_pairwise_horizon_cov", horizon)
    monkeypatch.setattr(covariance, "solve_s1_s5_admm_weights", solve)
    policy = SimpleNamespace(max_gross_weight=gross, leg_fee_rate=.002,
                             opt_horizon_days=10, expected_hold_days=40)
    provider = policy_module.build_target_provider(panel, [AT], policy, trade_limits=limits)
    return provider(AT, dict.fromkeys(names, .01)), calls


def test_target_provider_passes_horizon_adjusted_cost_cash_reserve_and_dated_trade_limits(monkeypatch):
    limit_calls = []

    def limits(at, names):
        limit_calls.append((at, names))
        return (.04, .02)

    result, calls = _provider(monkeypatch, {"BTCUSDT": .2, "ETHUSDT": .1}, weak=False,
                              gross=.8, limits=limits)
    assert result == {"BTCUSDT": .2, "ETHUSDT": .1}
    assert limit_calls == [(AT, ("BTCUSDT", "ETHUSDT"))]
    assert calls == [{"fee_rate": .0005, "cash_buffer": pytest.approx(.2),
                      "trade_weight_limits": (.04, .02)}]


@pytest.mark.parametrize("proposed,gross,expected", [
    ({"BTCUSDT": .25, "ETHUSDT": .25, "SOLUSDT": .25, "XAUTUSDT": .2}, .95,
     {"BTCUSDT": .2, "ETHUSDT": .2, "SOLUSDT": .2, "XAUTUSDT": .3}),
    ({"BTCUSDT": .1}, .5, {"BTCUSDT": .08, "XAUTUSDT": .1}),
    ({"BTCUSDT": .25, "ETHUSDT": .25, "SOLUSDT": .2, "XAUTUSDT": .1}, .8,
     {"BTCUSDT": .2, "ETHUSDT": .2, "SOLUSDT": .16, "XAUTUSDT": .24}),
])
def test_target_provider_defensive_overlay_keeps_crypto_haircut_gold_cap_and_total_budget(monkeypatch, proposed, gross, expected):
    result, calls = _provider(monkeypatch, proposed, weak=True, gross=gross)
    assert result == pytest.approx(expected)
    assert sum(result.values()) <= gross + 1e-12
    assert "trade_weight_limits" not in calls[0]


def test_frozen_targets_preserve_breadth_tiny_weight_boundary_prior_holdings_and_causal_acceleration(monkeypatch):
    import gym.domain.portfolio_policy as policy

    times = [AT + timedelta(days=n) for n in range(3)]
    trends = [None, .2, .5]
    signals = {at: {"BTCUSDT": SimpleNamespace(s1_trend=trend, crypto_breadth=.4)}
               for at, trend in zip(times, trends, strict=True)}
    # Reverse insertion order deliberately; yesterday's state must remain causal.
    signals = dict(reversed(list(signals.items())))
    returns = {"BTCUSDT": (times, [.0, .1, -.1])}
    monkeypatch.setattr(policy, "compute_slow_sleeves", lambda panel, names: signals)
    monkeypatch.setattr(policy, "build_dated_returns_index", lambda panel, names: returns)
    calls = []

    def covariance(data, active, cutoff):
        assert data is returns and active == ("BTCUSDT",)
        return ((float(times.index(cutoff) + 1),),)

    def solve(active, day, current, cov):
        calls.append((active, current, cov))
        return [(1e-6,), (1.5e-6,), (.2,)][len(calls) - 1]

    monkeypatch.setattr(policy, "build_shrunk_horizon_cov", covariance)
    monkeypatch.setattr(policy, "solve_s1_s5_admm_weights", solve)
    targets, breadth, acceleration = policy.build_frozen_slow_targets({})
    assert targets == {times[0]: {}, times[1]: {"BTCUSDT": 1.5e-6}, times[2]: {"BTCUSDT": .2}}
    assert breadth == {at.date().isoformat(): .4 for at in times}
    assert [current for _, current, _ in calls] == [(0.0,), (0.0,), (1.5e-6,)]
    assert [row["BTCUSDT"] for row in acceleration.values()] == pytest.approx([0.0, .2, .3])
    assert list(acceleration) == times


def test_shared_capacity_rounding_is_part_of_the_exact_paper_receipt_contract():
    # CostModel currently accepts this finite rate: this checks its accepted
    # numeric domain, not a claim that a venue publishes 161-digit rates.
    cost = CostModel(fee_rate=D(0), max_participation=D("0." + "1" * 161))
    receipt = SharedMarketReceipt(*_receipt(shown=D(1), inventory=D(0), cost=cost))
    with localcontext() as context:
        context.prec = 200
        result = receipt.execute("BUY", "1", AT, D(10), "high-precision-cap")
        # The receipt contract rounds capacity at160 significant digits. The
        # discarded digit is1, so nearest-even rounding keeps these160 ones.
        expected = D("0." + "1" * 160)
        assert D(result["qty"]) == expected
        assert receipt.used["BUY"] == expected
        assert receipt.book.get("A") == expected
        assert receipt.book.get("USDT") == D(100) - expected * 10


def test_shared_used_capacity_has_deterministic_rounding_independent_of_caller_context():
    top = BookTop("AUSDT", AT + timedelta(seconds=1), D("6.9"), D(7), D(1), D(1), frozenset())
    book = CashBook({"USDT": D(1), "A": D(0)})
    receipt = SharedMarketReceipt(book, InstrumentId.wallex("AUSDT", "A", "USDT"), top,
                                  CostModel(fee_rate=D(0), max_participation=D(1)), Spec(), [], {})
    with localcontext() as context:
        context.prec = 200
        result = receipt.execute("BUY", "1", AT, D(7), "one-seventh")
        # Integer division supplies the oracle independently of Decimal's
        # context machinery: a funded buy floors1/7 at caller precision; the
        # receipt's capacity accumulator rounds at160 significant digits.
        expected_fill = D(10**200 // 7).scaleb(-200)
        whole, remainder = divmod(10**160, 7)
        expected_used = D(whole + (2 * remainder > 7)).scaleb(-160)
        assert D(result["qty"]) == expected_fill
        assert receipt.used["BUY"] == expected_used
        assert receipt.book.get("A") == expected_fill
        assert receipt.book.get("USDT") == D(1) - expected_fill * 7
