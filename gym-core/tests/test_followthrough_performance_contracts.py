"""Independent numerical and receipt contracts for formerly surviving report mutations."""
from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal as D
from statistics import NormalDist

import pytest

from gym.domain import performance as metrics
from gym.domain.model import iso
from tests.support import START


def fill(ref, side, qty, price, hour, *, fee="0", ccy="USDT", status="FILLED"):
    row = {"ref": ref, "side": side, "qty": str(qty), "price": str(price), "fee": str(fee),
           "status": status, "fill_time": iso(START + timedelta(hours=hour))}
    if ccy is not None:
        row["fee_ccy"] = ccy
    return row


def record(*, days=40, curve=(), equity="1015", orders=()):
    out = {"inputs": {"from": iso(START), "to": iso(START + timedelta(days=days))},
           "result": {"quote": "USDT", "base": "BTC", "start_cash": "1000", "orders": list(orders),
                      "curve": [(iso(START + timedelta(days=i)), str(value)) for i, value in curve]}}
    if equity is not None:
        out["result"]["end"] = {"equity": equity}
    return out


def test_drawdown_preserves_first_equal_peak_and_trough_and_accepts_zero_equity():
    out = record(days=5, curve=[(1, 1200), (2, 1200), (3, 900), (4, 900)], equity="1000")
    report = metrics.sampled_drawdown(out)
    assert report == {"status": "AVAILABLE", "basis": "RECORDED_MARK_TO_BID", "samples": 5,
                      "maximum_percent": "25.00000000", "peak_at": iso(START + timedelta(days=1)),
                      "trough_at": iso(START + timedelta(days=3)), "peak_to_trough_seconds": 172800.0,
                      "continuous_path_verified": False}
    total_loss = record(days=2, curve=[(1, 0)], equity="0")
    assert metrics.sampled_drawdown(total_loss)["maximum_percent"] == "100.00000000"


@pytest.mark.parametrize("side,amount", [("BUY", "0"), ("BUY", "0.1"), ("SELL", "0"), ("SELL", "-0.1"),
                                         ("BUY", "NaN"), ("SELL", "Infinity")])
def test_gross_postings_require_a_strict_finite_cash_direction(side, amount):
    orders = [fill("x", side, 1, 1, 0)]
    with pytest.raises(ValueError):
        metrics.booked_notionals(orders, "USDT", [{"ref": "x", "ccy": "USDT", "kind": side.lower(), "amount": amount}])


def test_posting_identity_is_unique_and_small_valid_gross_amounts_are_preserved():
    orders = [fill("x", "SELL", ".1", "1", 0)]
    posting = {"ref": "x", "ccy": "USDT", "kind": "sell", "amount": "0.1"}
    assert metrics.booked_notionals(orders, "USDT", [posting]) == {"x": D("0.1")}
    with pytest.raises(ValueError):
        metrics.booked_notionals(orders, "USDT", [posting, posting])
    assert metrics.booked_notionals([], "USDT", [{"ref": "foreign", "ccy": "IRT", "kind": "sell", "amount": "100"}]) == {}


def test_legacy_received_asset_fee_and_zero_received_buy_reconcile_cost_without_new_inventory():
    # The second buy spends ten quote units entirely as a base fee. It adds
    # cost to the existing lot and cannot create inventory or a new lot clock.
    orders = [fill("a", "BUY", 1, 100, 0, ccy=None),
              fill("b", "BUY", ".1", 100, 1, fee=".1", ccy=None),
              fill("c", "SELL", 1, 120, 2, ccy=None)]
    result = metrics.trade_ledger(orders, "BTC", quote="USDT")
    assert result == {"trades": [{"ref": "c", "opened_at": iso(START),
        "closed_at": iso(START + timedelta(hours=2)), "holding_seconds": 7200.0, "quantity": "1",
        "cost": "110.0", "proceeds": "120", "pnl": "10.0", "return": str(D(1)/11),
        "average_cost_pnl": "10.0"}], "open": {"quantity": "0", "cost": "0", "opened_at": None}}
    for invalid in [fill("z", "SELL", 0, 100, 3), fill("z", "SELL", "1.1", 100, 3, fee="-.2", ccy="BTC")]:
        with pytest.raises(ValueError):
            metrics.trade_ledger([fill("a", "BUY", 1, 100, 0), invalid], "BTC", quote="USDT")


def test_open_lot_and_fill_references_retain_attributable_clocks():
    result = metrics.trade_ledger([fill("a", "BUY", 2, 10, 0), fill("b", "SELL", 1, 12, 1)], "BTC", quote="USDT")
    assert result["open"] == {"quantity": "1", "cost": "10", "opened_at": iso(START)}
    assert result["trades"][0]["ref"] == "b"
    assert result["trades"][0]["return"] == "0.2"


def test_exposure_combines_closed_and_fractional_open_positions_and_skips_refused_orders():
    orders = [fill("a", "BUY", ".5", 100, 1), fill("b", "SELL", ".5", 100, 3),
              fill("ignored", "BUY", 2, 100, 4, status="NO_FILL"), fill("c", "BUY", ".25", 100, 5)]
    assert metrics._exposure(orders, START, START + timedelta(hours=10), "BTC", "USDT") == .7
    assert metrics._exposure([], START, START, "BTC", "USDT") is None
    assert metrics._exposure([], START, START + timedelta(seconds=1), "BTC", "USDT") == 0


def test_constant_returns_have_no_fabricated_volatility_and_legacy_alias_is_callable():
    expected = (.125, 0.0, 0.0, 3.0)
    assert metrics.return_moments([.125] * 4) == expected
    assert metrics._moments([.125] * 4) == expected


def test_psr_three_observations_and_zero_spread_boundary_match_normal_probability():
    # SR=1, skew=.5, kurtosis=5 gives variance factor 1.5; n=3 gives z=sqrt(4/3).
    assert metrics.probabilistic_sharpe(1, 3, .5, 5) == pytest.approx((1 + math.erf(math.sqrt(2/3))) / 2)
    assert metrics.probabilistic_sharpe(1, 2, .5, 5) is None
    assert metrics.probabilistic_sharpe(.5, 10, 2, 1) is None


@pytest.mark.parametrize("confidence", [.5, 1, 0, 1.1])
def test_minimum_record_requires_a_strict_one_sided_confidence(confidence):
    assert metrics.minimum_track_record_length(.5, .2, 4, confidence=confidence) is None


def test_minimum_record_uses_excess_sharpe_and_non_gaussian_variance():
    # SR=.5, benchmark=.25, skew=.2 and kurtosis=4 => spread=1.0875.
    # 97.5% normal quantile is 1.959963984540054; n=1+17.4*z^2.
    expected = 1 + 17.4 * 1.959963984540054 ** 2
    assert metrics.minimum_track_record_length(.5, .2, 4, benchmark=.25, confidence=.975) == pytest.approx(expected)
    assert metrics.minimum_track_record_length(float("nan"), 0, 3) is None
    assert metrics.minimum_track_record_length(.5, 2, 1) is None
    assert metrics.minimum_track_record_length(.5, float("nan"), 3) is None


def test_stationary_bootstrap_wraps_contiguous_blocks_and_reports_exact_sample_contract(monkeypatch):
    # A deterministic sampler that never starts a new block produces all eight
    # observations, cyclically. The independent moments and compound return
    # therefore describe every resample, regardless of starting index.
    calls = []
    class Continuous:
        def __init__(self, seed):
            calls.append(seed)
        def randrange(self, n):
            assert n == 8
            return 7
        def random(self):
            return .9
    monkeypatch.setattr(metrics, "Random", Continuous)
    values = [-.1, 0, .2, .1, -.05, .05, -.2, .3]
    result = metrics._bootstrap(values)
    mean = .0375
    sd = math.sqrt(.02625)  # centered squares sum1176/6400, divided by7
    compounded = .9 * 1.2 * 1.1 * .95 * 1.05 * .8 * 1.3 - 1
    assert calls == [0]
    assert result == {"simulations": 500, "mean_block": 2, "sharpe_per_period": pytest.approx([mean / sd] * 2),
                      "total_return": pytest.approx([compounded] * 2), "probability_sharpe_positive": 1.0,
                      "sharpe_status":"AVAILABLE", "defined_sharpe_draws":500,"undefined_sharpe_draws":0}
    # A nonconstant sample with exactly zero mean has a defined zero Sharpe.
    # It contributes no strictly positive outcomes, unlike an undefined draw.
    balanced = metrics._bootstrap([-.1, .1, -.2, .2, -.3, .3, -.4, .4])
    assert balanced["sharpe_status"] == "AVAILABLE" and balanced["undefined_sharpe_draws"] == 0
    assert balanced["sharpe_per_period"] == [0, 0]
    assert balanced["probability_sharpe_positive"] == 0


def test_stationary_bootstrap_percentiles_sort_a_known_empirical_distribution(monkeypatch):
    # 25 positive paths, 450 flat paths, then 25 negative paths. The specified
    # lower-order empirical percentiles select ranks24 and474 out of500.
    class Paths:
        def __init__(self, seed):
            self.calls = -1
        def randrange(self, n):
            self.calls += 1
            trial = self.calls // (n + 1)
            return 0 if trial < 25 else 1 if trial < 475 else 2
        def random(self):
            return 0
    monkeypatch.setattr(metrics, "Random", Paths)
    result = metrics._bootstrap([.1, 0, -.1, 0, 0, 0, 0, 0])
    assert result["total_return"] == pytest.approx([.9 ** 8 - 1, 0])
    assert result["sharpe_per_period"] is None
    assert result["probability_sharpe_positive"] is None
    assert result["sharpe_status"] == "UNAVAILABLE_DEGENERATE_RESAMPLES"
    assert result["defined_sharpe_draws"] == 0 and result["undefined_sharpe_draws"] == 500


def test_benchmark_regression_matches_a_known_linear_return_model():
    # Strategy returns are 2*benchmark +1% at each interval.
    stamps = [iso(START + timedelta(days=i)) for i in range(4)]
    value = {"result": {"base": "BTC", "curve": list(zip(stamps, ("100", "121", "98.01", "138.1941"))),
                        "decisions": [{"t": t, "bid": b} for t, b in zip(stamps, ("100", "110", "99", "118.8"))]}}
    out = metrics._benchmark(value, 12)
    tracking = math.sqrt(7 / 300)
    assert out == {"name": "hold BTC", "periods": 3, "beta": pytest.approx(2),
                   "alpha_per_period": pytest.approx(.01), "alpha_annualized": pytest.approx(.12),
                   "correlation": pytest.approx(1), "tracking_error_per_period": pytest.approx(tracking),
                   "information_ratio_per_period": pytest.approx((23 / 300) / tracking)}
    for decision in value["result"]["decisions"]:
        decision["bid"] = "100"
    out = metrics._benchmark(value, None)
    assert out["beta"] is out["alpha_per_period"] is out["alpha_annualized"] is out["correlation"] is None


def test_market_open_calendar_unavailable_and_full_closure_are_explicit():
    assert metrics.market_open_annualization(START, START, 1, []) == {"status": "UNAVAILABLE"}
    assert metrics.market_open_annualization(START, START + timedelta(seconds=1), 0, []) == {"status": "UNAVAILABLE"}
    assert metrics.market_open_annualization(START, START + timedelta(seconds=1), float("inf"), []) == {"status": "UNAVAILABLE"}
    closed = [{"reason": "VENUE_CLOSED", "from": iso(START), "to": iso(START + timedelta(seconds=10))}]
    assert metrics.market_open_annualization(START, START + timedelta(seconds=10), 1, closed) == {
        "status": "NOT_ENOUGH_DATA", "calendar_span_seconds": 10.0, "closed_seconds": 10.0}
    opened = metrics.market_open_annualization(START, START + timedelta(seconds=10), 1, [])
    assert opened["open_share"] == 1 and opened["observed_closure_intervals"] == 0
    assert opened["closure_basis"] == "Only causally recorded VENUE_CLOSED intervals; missing quote buckets are not closure."


def test_performance_trade_statistics_reconcile_independent_round_trip_cashflows():
    # Six complete trades: +20,-20,0,+30,-5,-10. Inventory ends flat, so
    # their sum15 is exactly the final cash increase, regardless of lot method.
    rows = []
    for i, (qty, sale) in enumerate([(1, 120), (2, 90), (1, 100), (1, 130), (1, 95), (1, 90)]):
        rows += [fill(f"b{i}", "BUY", qty, 100, 4*i), fill(f"s{i}", "SELL", qty, sale, 4*i+2)]
    source = record(orders=rows)
    out = metrics.performance(source, bootstrap=False)
    stats = out["trades"]
    assert stats == {"closed_trades": 6, "winning": 2, "losing": 3, "win_rate": .3333,
        "average_win": "25", "average_loss": str(-D(35)/3), "profit_factor": 1.4286, "expectancy": "2.5",
        "realized_pnl": "15", "average_cost_realized_pnl": "15", "average_holding_hours": 2.0,
        "longest_losing_streak": 2, "turnover": "1.4150", "exposure": .0125,
        "open_position": {"quantity": "0", "cost": "0", "opened_at": None}}
    assert out["status"] == "AVAILABLE" and out["currency"] == "USDT" and out["starting_cash"] == "1000"
    assert out["window_days"] == 40 and out["total_return_pct"] == "1.5000"
    assert len(out["ledger"]) == 6 and out["ledger"][0]["ref"] == "s0"
    assert out["activity"] == {"return_per_turnover": .010601, "hold_return_pct": None, "exposure_matched_hold_pct": None}
    assert out["attribution"] == [{"entry": "untagged", "exit": "untagged", "trades": 6, "wins": 2,
                                   "pnl": "15", "average_return": .041667}]


def test_performance_window_guard_and_calmar_use_a_year_of_exact_marks():
    source = record(days=365, curve=[(90, 1100), (180, 990), (270, 1089)], equity="1200")
    out = metrics.performance(source, {"status": "AVAILABLE", "maximum_percent": "25"}, enhanced=True, bootstrap=False)
    assert out["annualized_return_pct"] == "20.0" and out["total_return_pct"] == "20.0000" and out["calmar"] == .8
    assert out["max_drawdown_pct"] == "25"
    assert out["mark_spacing"] == {"positive_intervals": 4, "nonpositive_intervals": 0,
                                   "median_seconds": 90*86400.0, "max_seconds": 95*86400.0}
    assert out["returns"]["periods"] == 4 and out["returns"]["sharpe_annualized"] is not None
    source["inputs"]["to"] = iso(START + timedelta(days=30))
    source["result"]["curve"] = [(iso(START+timedelta(days=i)), str(1000+i)) for i in (10, 20)]
    assert metrics.performance(source, bootstrap=False)["returns"]["sharpe_annualized"] is not None
    source["inputs"]["to"] = iso(START + timedelta(days=30, microseconds=-1))
    short = metrics.performance(source, bootstrap=False)
    assert short["annualized_return_pct"] is short["returns"]["sharpe_annualized"] is None


@pytest.mark.parametrize("inputs", [{"engine": "paper-session/16"}, {"engine": "paper-session/17"},
                                     {"trade_accounting": "booked-notional/1"}])
def test_modern_result_refuses_missing_posting_evidence(inputs):
    source = record()
    source["inputs"].update(inputs)
    with pytest.raises(ValueError):
        metrics.performance(source)


def test_multi_currency_return_scope_and_stale_single_currency_mark_are_explicit():
    source = record(equity="1100")
    source["inputs"]["cash_by_currency"] = {"USDT": "1000"}
    source["result"]["end"]["valuation_status"] = "STALE_VALUATION"
    assert metrics.performance(source) == {"status": "MARKED_RETURN_ONLY", "currency": "USDT",
        "valuation_status": "STALE_VALUATION", "total_return_pct": "10.0"}
    del source["inputs"]["cash_by_currency"]
    assert metrics.performance(source)["status"] == "PROVISIONAL"
    source["inputs"]["cash_by_currency"] = {}
    del source["result"]["end"]
    assert metrics.performance(source) == {"status": "UNAVAILABLE", "currency": "USDT",
        "valuation_status": None, "total_return_pct": None}


def test_abstention_counts_and_exposure_matched_benchmark_are_independent_of_fills():
    result = {"decisions": [{"action": "ABSTAIN_DATA", "bid": "100"}, {"action": "ABSTAIN_DATA", "bid": "110"}],
              "session": {"skipped": [{"reason": "VENUE_CLOSED"}, {}]}, "nonfills": {"STALE": 3}}
    assert metrics._abstentions(result) == {"ABSTAIN_DATA": 2, "SKIPPED_VENUE_CLOSED": 1,
                                           "SKIPPED_UNKNOWN": 1, "NONFILL_STALE": 3}
    assert metrics._activity({"total_return_pct": "5"}, result, {"exposure": .25, "turnover": "2"}) == {
        "return_per_turnover": .025, "hold_return_pct": 10.0, "exposure_matched_hold_pct": 2.5}


def test_selection_uses_all_trial_dispersion_and_complete_report_identity():
    candidates = {name: {"returns": {"sharpe_per_period": sr, "periods": 100, "skew": .2, "kurtosis": 4}}
                  for name, sr in (("A", -.1), ("B", .1), ("C", .3), ("D", .5))}
    candidates["unavailable"] = {"returns": None}
    out = metrics.selection_check(candidates, trials=2)
    # Four candidate Sharpes have mean.2 and sample variance1/15.
    normal = NormalDist()
    luck = math.sqrt(1/15) * ((1-.5772156649015329)*normal.inv_cdf(.75)
                            + .5772156649015329*normal.inv_cdf(1-1/(4*math.e)))
    minimum = 1 + 1.0875 * (1.6448536269514722/.5)**2
    expected_probability = normal.cdf((.5-luck)*math.sqrt(99/1.0875))
    assert out == {"trials": 4, "compared": 4, "best": "D", "dispersion_basis": "COMPARED_CANDIDATES",
                   "best_sharpe_per_period": .5, "luck_threshold_per_period": pytest.approx(luck),
                   "minimum_track_record": pytest.approx(minimum), "track_record_status": "SUFFICIENT",
                   "deflated_sharpe": pytest.approx(expected_probability)}
    for c in candidates.values():
        if c["returns"]:
            c["returns"]["periods"] = 3
    assert metrics.selection_check(candidates)["track_record_status"] == "NOT_ENOUGH_DATA"


def test_sharpe_report_matches_a_complete_analytic_distribution_and_discloses_lag_scope():
    returns = [-.2,0,.1,.4]
    skew,kurt = 14/(25*math.sqrt(3)),3607/1875
    spread = 1-skew*.3+(kurt-1)*.09/4
    expected = {"periods":4,"mean_return":pytest.approx(.075),"volatility":pytest.approx(.25),
        "skew":pytest.approx(skew),"kurtosis":pytest.approx(kurt),"sharpe_per_period":pytest.approx(.3),
        "sharpe_annualized":pytest.approx(.6),"sortino_annualized":pytest.approx(1.5),
        "volatility_annualized":pytest.approx(.5),
        "probabilistic_sharpe":pytest.approx(NormalDist().cdf(.3*math.sqrt(3/spread)))}
    assert metrics._sharpe_block(returns,4) == expected
    full=metrics._sharpe_block(returns,4,enhanced=True)
    assert full["lo_lags_used"] == 3 and full["lo_lags_truncated"] is False
    assert full["lo_method"] == "autocorrelation/full-horizon"
    truncated=metrics._sharpe_block(returns,5,enhanced=True)
    assert truncated["lo_lags_used"] == 3 and truncated["lo_lags_truncated"] is True
    assert truncated["lo_method"] == "bartlett-autocorrelation/20-lag-cap"
    unavailable=metrics._sharpe_block(returns,None,enhanced=True)
    assert unavailable["lo_lags_used"] == 0 and unavailable["lo_lags_truncated"] is False
    assert unavailable["lo_method"] == "UNAVAILABLE" and unavailable["sharpe_annualized_lo"] is None
    strong=metrics._sharpe_block([.01,.02,.03,.04]*10,4,enhanced=True)
    assert strong["track_record_status"] == "SUFFICIENT"


def test_lo_factor_three_observations_and_subunit_horizon_match_finite_sample_covariance():
    returns=[-.1,0,.2]
    # Centered values(-4,-1,5)/30 give lag correlations-1/42,-10/21.
    # q4 with Bartlett cutoff2 => factor206/63.
    assert metrics._lo_factor(returns,4) == pytest.approx((206/63,2))
    assert metrics.lo_annualized_sharpe(returns,4) == pytest.approx((1/30)/math.sqrt(7/300)*4/math.sqrt(206/63))
    assert metrics._lo_factor(returns,.5) == (.5,0)
    assert metrics._lo_factor(returns,1) == (1,0)
    for rs,q,lags in [([],4,20),([.1,.2],4,20),(returns,0,20),(returns,4,0),([.1]*3,4,20)]:
        assert metrics._lo_factor(rs,q,lags) == (None,0)
    assert metrics.lo_annualized_sharpe([.1]*3,4) is None
    repeated=[-.01,.03]*13
    # For alternating centered observations rho(k)=(-1)^k*(26-k)/26.
    factor=100+2*sum((100-k)*(1-k/21)*(-1)**k*(26-k)/26 for k in range(1,21))
    assert metrics._lo_factor(repeated,100) == pytest.approx((factor,20))
    mu,sd=.01,math.sqrt(.0004*26/25)
    assert metrics.lo_annualized_sharpe(repeated,100) == pytest.approx(mu/sd*100/math.sqrt(factor))


def test_minimum_record_valid_positive_spread_below_one_is_not_refused():
    # SR=.5,skew=1,kurtosis=1 gives spread=.5 and n=1+2*z95^2.
    assert metrics.minimum_track_record_length(.5,1,1) == pytest.approx(1+2*1.6448536269514722**2)


def test_bootstrap_partial_blocks_and_restart_equality_follow_predetermined_draws(monkeypatch):
    class Partial:
        def __init__(self,seed):
            self.index=0
        def randrange(self,n):
            return 0
        def random(self):
            self.index+=1
            return .1 if self.index%8 == 3 else .5
    monkeypatch.setattr(metrics,"Random",Partial)
    # At block length2, a draw exactly.5 continues. The restart after the
    # third item makes indices0,1,2,0,1,2,3,4, not a reversed circular block.
    values=[-.1,0,.2,.1,-.05,.05,-.2,.3]
    mean=.03125
    variance=(2*(-.1-mean)**2+2*(0-mean)**2+2*(.2-mean)**2+(.1-mean)**2+(-.05-mean)**2)/7
    total=.9**2*1.2**2*1.1*.95-1
    out=metrics._bootstrap(values)
    assert out["sharpe_per_period"] == pytest.approx([mean/math.sqrt(variance)]*2)
    assert out["total_return"] == pytest.approx([total]*2)
    assert metrics._bootstrap([.01]*27)["mean_block"] == 3


def test_large_bootstrap_work_budget_and_percentile_indices_have_exact_contracts(monkeypatch):
    class Paths:
        def __init__(self,seed):
            self.calls=-1
        def randrange(self,n):
            self.calls+=1
            trial=self.calls//(n+1)
            # With101 paths: ranks0..4=-.0002,5=-.0001,6..94=0,95..100=.0001.
            return 0 if trial<6 else 1 if trial<95 else 2 if trial==95 else 3
        def random(self):
            return 0
    monkeypatch.setattr(metrics,"Random",Paths)
    values=[.0001,0,-.0001,-.0002]+[0]*3946
    out=metrics._bootstrap(values)
    assert out["simulations"] == 101 and out["mean_block"] == 16
    assert out["total_return"] == pytest.approx([.9999**3950-1,1.0001**3950-1])
    assert metrics._bootstrap([0]*4000)["simulations"] == 100


def test_benchmark_supports_small_units_and_excludes_zero_denominator_marks():
    stamps=[iso(START+timedelta(days=i)) for i in range(5)]
    source={"result":{"curve":list(zip(stamps,("0","0.1","0.121","0.09801","0.1381941"))),
                       "decisions":[{"t":t,"bid":p} for t,p in zip(stamps,("0","0.1","0.11","0.099","0.1188"))]}}
    out=metrics._benchmark(source,None)
    assert out["periods"] == 3 and out["beta"] == pytest.approx(2)
    assert out["name"] == "hold base asset"
    # A zero quote value is serialized as a nonempty string, but never used
    # as a divisor even when equity is positive.
    source["result"]["curve"][0]=(stamps[0],"0.1")
    assert metrics._benchmark(source,None)["periods"] == 3


def test_calendar_clips_touching_intervals_and_processes_closures_after_missing_data():
    end=START+timedelta(seconds=1)
    assert metrics.market_open_annualization(START,end,1,[])["open_seconds"] == 1
    intervals=[{"reason":"NO_QUOTE","from":iso(START),"to":iso(end)},
               {"reason":"VENUE_CLOSED","from":iso(START),"to":iso(START+timedelta(microseconds=500000))},
               {"reason":"VENUE_CLOSED","from":iso(end),"to":iso(end+timedelta(seconds=1))}]
    out=metrics.market_open_annualization(START,end,.1,intervals)
    assert out["closed_seconds"] == .5 and out["open_seconds"] == .5 and out["observed_closure_intervals"] == 1
    with pytest.raises(ValueError):
        metrics.market_open_annualization(START,end,1,[{"reason":"VENUE_CLOSED","from":iso(START),"to":iso(START)}])


def test_performance_equity_returns_and_closure_adjustment_match_small_unit_analytic_path():
    source=record(days=40,curve=[(10,".4"),(20,".4"),(30,".44")],equity=".616")
    source["result"]["start_cash"]=".5"
    source["result"]["session"]={"skipped":[{"reason":"VENUE_CLOSED","from":iso(START),"to":iso(START+timedelta(days=20))}]}
    standard=metrics.performance(source,bootstrap=False)
    assert "mark_spacing" not in standard and "market_open_annualization" not in standard
    assert standard["returns"]["mean_return"] == pytest.approx(.075)
    assert standard["returns"]["sharpe_annualized"] == pytest.approx(.3*math.sqrt(36.5))
    enhanced=metrics.performance(source,enhanced=True,bootstrap=False)
    assert enhanced["returns"]["sharpe_annualized"] == pytest.approx(.3*math.sqrt(18.25))
    assert enhanced["market_open_annualization"]["open_share"] == .5
    assert enhanced["market_open_annualization"]["periods_per_year"] == 18.25
    empty=record(equity=None)
    empty["inputs"]["to"]=iso(START)
    assert metrics.performance(empty,enhanced=True)["mark_spacing"]["positive_intervals"] == 0
    source["result"]["curve"][0]=(iso(START),"0")
    assert metrics.performance(source,bootstrap=False)["returns"] is not None


def test_report_absence_legacy_portfolio_and_diagnostic_envelopes_remain_explicit():
    assert metrics.performance({"inputs":{},"result":{}}) == {"status":"UNAVAILABLE","ledger":[]}
    legacy=record(equity="1100")
    legacy["inputs"].update(kind="portfolio",engine="paper-session/17")
    legacy["result"]["markets"]={}
    out=metrics.performance(legacy)
    assert "trades" not in out and "economic_attribution" not in out and out["trade_statistics_status"] == "NOT_APPLICABLE"
    assert out["abstentions"] == {}


def test_compounding_and_calmar_use_the_declared_rounding_and_total_loss_guard():
    # Overhalf a year1.012345 compounded twice gives2.4842399025%.
    source=record(days=182.5,equity="1012.345")
    out=metrics.performance(source,{"status":"AVAILABLE","maximum_percent":"0.7"})
    assert out["annualized_return_pct"] == "2.4842" and out["calmar"] == 3.5489
    assert "calmar" not in metrics.performance(source,{"status":"AVAILABLE","maximum_percent":"0"})
    source["result"]["end"]["equity"]="0"
    assert metrics.performance(source)["annualized_return_pct"] is None
    source=record(days=30,equity="1012.345")
    assert metrics.performance(source)["annualized_return_pct"] is not None


def test_twenty_returns_are_the_inclusive_bootstrap_reporting_threshold(monkeypatch):
    monkeypatch.setattr(metrics,"_bootstrap",lambda returns:{"checked_count":len(returns)})
    source=record(days=20,curve=[(i,1000+i) for i in range(1,20)],equity="1020")
    assert metrics.performance(source)["returns"]["bootstrap_90"] == {"checked_count":20}
    assert "bootstrap_90" not in metrics.performance(source,bootstrap=False)["returns"]


def test_trade_streaks_ignore_flat_results_and_small_positive_profits_count_as_wins():
    rows=[]
    for i,price in enumerate([99,100,99,100.5]):
        rows += [fill(f"b{i}","BUY",1,100,2*i),fill(f"s{i}","SELL",1,price,2*i+1.23456)]
    out=metrics.performance(record(orders=rows),bootstrap=False)
    assert out["trades"]["winning"] == 1 and out["trades"]["longest_losing_streak"] == 1
    assert out["trades"]["average_holding_hours"] == 1.235
    assert out["attribution"][0]["wins"] == 1
    no_trades=metrics.performance(record(orders=[]),bootstrap=False)
    assert no_trades["trades"]["longest_losing_streak"] == 0


def test_activity_uses_endpoints_handles_small_or_zero_prices_and_rounds_for_display():
    stats={"exposure":.12345,"turnover":"1"}
    def activity(prices):
        return metrics._activity({"total_return_pct":"1"},{"decisions":[{"bid":str(p)} for p in prices]},stats)
    assert activity([.1,.2,.112345678])["hold_return_pct"] == 12.3457
    assert activity([.1,.2,.112345678])["exposure_matched_hold_pct"] == 1.5241
    assert activity([.1])["hold_return_pct"] is None
    assert activity([0,.1])["hold_return_pct"] is None
    assert activity([.1,0])["hold_return_pct"] == -100


def test_attribution_missing_orders_multiple_reasons_and_group_order_preserve_meaning():
    orders=[fill("a","BUY",1,100,0),fill("b","SELL",1,101,1)]
    orders[0]["decision_time"]=iso(START)
    orders[1]["decision_time"]=iso(START+timedelta(hours=1))
    results={"orders":orders,"decisions":[{"t":iso(START),"reasons":["trend","momentum"]},
                                            {"t":iso(START+timedelta(hours=1)),"reasons":["target"]}]}
    trade={"opened_at":orders[0]["fill_time"],"closed_at":orders[1]["fill_time"],"pnl":"0.5","return":"0.005"}
    unknown={"opened_at":iso(START+timedelta(hours=10)),"closed_at":iso(START+timedelta(hours=11)),"pnl":"-1","return":"-0.01"}
    rows=metrics.signal_attribution(results,ledger={"trades":[unknown,trade,trade]})
    assert rows == [{"entry":"trend; momentum","exit":"target","trades":2,"wins":2,"pnl":"1.0","average_return":.005},
                    {"entry":"unknown","exit":"unknown","trades":1,"wins":0,"pnl":"-1","average_return":-.01}]


def test_track_record_equality_is_sufficient_and_small_candidate_sets_are_labeled(monkeypatch):
    monkeypatch.setattr(metrics,"minimum_track_record_length",lambda *args,**kwargs:4.0)
    assert metrics._sharpe_block([.01,.02,.03,.04],4,enhanced=True)["track_record_status"] == "SUFFICIENT"
    values={s:{"returns":{"sharpe_per_period":v,"periods":4,"skew":0,"kurtosis":3}} for s,v in (("A",.1),("B",.2))}
    out=metrics.selection_check(values)
    assert out["track_record_status"] == "SUFFICIENT" and out["dispersion_basis"] == "ROUGH_FEW_CANDIDATES"


def test_constant_binary_float_returns_cannot_fabricate_volatility_or_a_sharpe_claim():
    # fmean([0.1]*3) is0.10000000000000002 on this runtime; equality of all
    # observed returns is independent evidence that their dispersion is zero.
    values=[.1]*3
    assert metrics.return_moments(values) == (.1,0.0,0.0,3.0)
    assert metrics._lo_factor(values,4) == (None,0)
    assert metrics.lo_annualized_sharpe(values,4) is None
    block=metrics._sharpe_block(values,4,enhanced=True)
    assert block["volatility"] == 0 and block["sharpe_per_period"] is None
    assert block["track_record_status"] == "NOT_ENOUGH_DATA"
    boot=metrics._bootstrap(values)
    assert boot["sharpe_per_period"] is None and boot["probability_sharpe_positive"] is None
    assert boot["sharpe_status"] == "UNAVAILABLE_DEGENERATE_RESAMPLES"
    assert boot["defined_sharpe_draws"] == 0 and boot["undefined_sharpe_draws"] == 500
    assert boot["total_return"] == pytest.approx([.331,.331])


def test_exact_constant_guard_preserves_small_nonconstant_variance():
    from fractions import Fraction

    values=[.1,.1000001,.0999999]
    exact=[Fraction.from_float(v) for v in values]
    center=sum(exact)/3
    variance=sum((v-center)**2 for v in exact)/2
    actual=metrics.return_moments(values)
    assert actual[1] > 0 and actual[1] == pytest.approx(math.sqrt(float(variance)),rel=1e-9,abs=0)
    # Even adjacent representable floats remain nonconstant. No epsilon or
    # decimal-display rounding is allowed to erase their observed variation.
    adjacent=[.1,math.nextafter(.1,math.inf),.1]
    assert metrics.return_moments(adjacent)[1] > 0
    assert metrics._lo_factor(adjacent,4)[0] is not None


def test_mixed_bootstrap_resamples_do_not_relabel_conditional_sharpe_as_unconditional(monkeypatch):
    class SomeConstant:
        def __init__(self,seed):
            self.calls=0
        def randrange(self,n):
            return 0
        def random(self):
            self.calls+=1
            return 0 if self.calls<=8 else .9
    monkeypatch.setattr(metrics,"Random",SomeConstant)
    out=metrics._bootstrap([.1,-.1,.2,-.2,.3,-.3,.4,-.4])
    assert out["defined_sharpe_draws"] == 499 and out["undefined_sharpe_draws"] == 1
    assert out["sharpe_per_period"] is out["probability_sharpe_positive"] is None
    assert out["sharpe_status"] == "UNAVAILABLE_DEGENERATE_RESAMPLES"
    assert out["total_return"][0] <= out["total_return"][1]


def test_constant_benchmark_and_active_return_do_not_fabricate_identifiability():
    # Ratios1.8-1 produce the same observed binary float0.8; fmean of
    # three such observations can move one ULP. Beta is then undefined.
    values=[1,1.8,3.24,5.832000000000001]
    actual=[values[i+1]/values[i]-1 for i in range(3)]
    assert len(set(actual)) == 1
    stamps=[str(i) for i in range(4)]
    source={"result":{"base":"BTC","curve":list(zip(stamps,map(str,values))),
                       "decisions":[{"t":t,"bid":str(v)} for t,v in zip(stamps,values)]}}
    out=metrics._benchmark(source,4)
    assert out["beta"] is out["correlation"] is out["alpha_per_period"] is None
    assert out["tracking_error_per_period"] == 0 and out["information_ratio_per_period"] is None
    assert metrics._constant_aware_mean([.1]*3) == .1


def test_exact_inventory_rounding_and_whole_lot_cost_are_preserved():
    qty="2.045532835682289453626359898"
    fee="0.002045532835682289453626359898"
    received="2.043487302846607164172733538"
    rows=[fill("b","BUY",qty,1,1,fee=fee,ccy="BTC"),fill("s","SELL",received,1,3)]
    # The canonical28-digit separate asset credit/debit leaves exactly this
    # sellable quantity. A higher intermediate precision creates false dust.
    assert metrics._exposure(rows,START,START+timedelta(hours=10),"BTC","USDT") == .2
    cost="3.807766559706664401423840083"
    orders=[fill("a","BUY",4,1,0),fill("b","BUY",1,1,1),fill("c","SELL",4,2,2)]
    postings=[{"ref":"a","ccy":"USDT","kind":"buy","amount":"-"+cost},
              {"ref":"b","ccy":"USDT","kind":"buy","amount":"-1"},
              {"ref":"c","ccy":"USDT","kind":"sell","amount":"8"}]
    result=metrics.trade_ledger(orders,"BTC",quote="USDT",postings=postings)
    assert D(result["trades"][0]["cost"]) == D(cost)
    # A tiny remaining inventory with a rounded-zero remaining cost is still
    # inventory. Removing lots on cost instead of quantity silently loses it.
    orders=[fill("a","BUY",1,cost,0),fill("b","SELL","0."+"9"*28,4,1)]
    result=metrics.trade_ledger(orders,"BTC",quote="USDT")
    assert D(result["open"]["quantity"]) == D("1e-28")
    assert D(result["open"]["cost"]) == 0


def test_zero_received_legacy_fee_receipt_does_not_invent_an_open_lot():
    result=metrics.trade_ledger([fill("legacy","BUY",1,100,0,fee="1",ccy=None)],"BTC",quote="USDT")
    assert result["open"] == {"quantity":"0","cost":"0","opened_at":None}
    # A carried position predating the reporting window cannot exceed100%
    # displayed time-in-market even when the fills predate the requested span.
    rows=[fill("a","BUY",1,100,-10)]
    assert metrics._exposure(rows,START,START+timedelta(hours=10),"BTC","USDT") == 1


def test_zero_equity_benchmark_and_duplicate_mark_clocks_do_not_create_divisors():
    stamps=[str(i) for i in range(5)]
    source={"result":{"curve":list(zip(stamps,("0","1","1.21",".9801","1.381941"))),
                       "decisions":[{"t":t,"bid":p} for t,p in zip(stamps,("1","1","1.1",".99","1.188"))]}}
    assert metrics._benchmark(source,None)["periods"] == 3
    out=record(days=40,curve=[(10,1100),(10,1100),(20,1200)],equity="1300")
    result=metrics.performance(out,enhanced=True,bootstrap=False)
    assert result["mark_spacing"]["nonpositive_intervals"] == 1
    assert result["mark_spacing"]["median_seconds"] == 10*86400
    assert metrics._lo_factor([0,1e-200,2e-200],4) == (None,0)
    assert metrics.lo_annualized_sharpe([.1,.2,.3],0) is None


def test_kelly_uses_the_declared_four_decimal_display_precision():
    rows=[]
    for i,price in enumerate(["117"]*13+["91"]*8):
        rows += [fill(f"b{i}","BUY",1,100,2*i),fill(f"s{i}","SELL",1,price,2*i+1)]
    out=metrics.performance(record(orders=rows),bootstrap=False)
    # p13/21, payoff17/9 => fraction149/357, rendered tofour decimals.
    assert out["trades"]["kelly_fraction"] == round(149/357,4)


def test_benchmark_covariance_is_translation_stable_against_an_exact_fraction_oracle():
    from fractions import Fraction

    bids=[1.0,1.125,1.40625,2.109375]
    equities=[1.0]
    for r in (.125,.25,.5):
        equities.append(equities[-1]*(1+1e12+2*r))
    stamps=[str(i) for i in range(4)]
    source={"result":{"base":"BTC","curve":list(zip(stamps,map(str,equities))),
                       "decisions":[{"t":t,"bid":str(v)} for t,v in zip(stamps,bids)]}}
    x=[Fraction.from_float(bids[i+1]/bids[i]-1) for i in range(3)]
    y=[Fraction.from_float(equities[i+1]/equities[i]-1) for i in range(3)]
    # Exact least-squares normal equations, using pairwise determinants.
    # n*sum(xy)-sum(x)sum(y) avoids importing the production centering logic.
    beta=(3*sum(a*b for a,b in zip(x,y))-sum(x)*sum(y))/(3*sum(a*a for a in x)-sum(x)**2)
    out=metrics._benchmark(source,None)
    assert out["beta"] == pytest.approx(float(beta),rel=1e-12,abs=1e-12)


def test_unreconciled_fifo_rounding_cannot_fabricate_profit_at_an_unchanged_price():
    from fractions import Fraction

    rows = [fill("a", "BUY", "1000000000000000000000000001", 1, 0),
            fill("b", "BUY", 1, 1, 1), fill("c", "SELL", ".5", 1, 2),
            fill("d", "SELL", "1000000000000000000000000001.5", 1, 3)]
    # Exact receipt arithmetic: the same total quantity enters and exits at
    # price1 with no fees. A finite-precision FIFO reconstruction may refuse
    # an unallocated residual; it cannot report a profit from these cash flows.
    assert sum(Fraction(row["qty"]) for row in rows[:2]) == sum(Fraction(row["qty"]) for row in rows[2:])
    try:
        ledger = metrics.trade_ledger(rows, "BTC", quote="USDT")
    except ValueError:
        return
    assert sum(D(trade["pnl"]) for trade in ledger["trades"]) == 0
    assert D(ledger["open"]["quantity"]) == 0
