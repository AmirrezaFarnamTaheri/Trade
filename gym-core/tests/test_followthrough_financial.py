"""Independent economic and mathematical regressions for audit Q03/Q04/Q10–Q14."""

import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from fractions import Fraction

import pytest

from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
)
from gym.domain.accounting.valuation import ValuationMark
from gym.domain.async_covariance import (
    _jacobi_eigen_symmetric,
    _psd_repair,
    hayashi_yoshida_covariance,
)
from gym.domain.execution_qualification import depth_walk_liquidation
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.meta_combiner import bounded_proportional_allocation
from gym.domain.model import BookTop
from gym.domain.portfolio.meta_allocator import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
)
from gym.domain.portfolio.multiperiod_challenger import evaluate_multiperiod_challenger
from gym.domain.quoting_policy import KillSwitchEvaluator, KillSwitchState
from gym.domain.strategies.defensive_macro import evaluate_tmn_borrow_stress
from gym.domain.tmn_carry import TmnBorrowTerms, simulate_tmn_borrow_carry
from gym.domain.venue_contracts import NavReference
from gym.services.treasury.treasury_service import (
    IssuerExposureCap,
    TreasuryBufferPolicy,
    VenueLiquidityBuffer,
    VenueOperationalStatus,
    evaluate_treasury_state,
)

AT = datetime(2026, 12, 8, tzinfo=UTC)


def _scope(venue):
    return LedgerScope(FinancialEnvironment.PAPER, venue, "account")


def _mark(asset="USDT", at=AT, value=D(1)):
    return ValuationMark(asset, at, at, value, value, value, value, value, "synthetic-regression")


def _treasury(balances, *, fee=10, statuses=None):
    scale = AssetScaleSpec("USDT", 0)
    account = LedgerAccount(scale, AccountClass.ASSET_AVAILABLE)
    scoped = {_scope(venue): ((account, quantity),) for venue, quantity in balances.items()}
    policy = TreasuryBufferPolicy(
        tuple(VenueLiquidityBuffer(v, "account", scale, 100, 200) for v in balances),
        default_transfer_fee_quanta=fee,
    )
    return evaluate_treasury_state(
        as_of=AT, scoped_balances=scoped, policy=policy, marks_quote={"USDT": D(1)},
        total_nav_quote=D(sum(balances.values())), numeraire="USDT", valuation_marks={},
        venue_statuses=statuses,
    )


def test_transfer_plan_spends_each_source_budget_once_and_reports_residual_need():
    snap = _treasury({"source": 500, "dest-a": 0, "dest-b": 0})
    transfers = snap.suggested_transfers
    assert [(t.to_scope.venue_id, t.amount_quanta, t.fee_quanta) for t in transfers] == [
        ("dest-a", 200, 10), ("dest-b", 80, 10),
    ]
    assert sum(t.amount_quanta + t.fee_quanta for t in transfers) == 300
    assert snap.unfunded_shortfalls == {("dest-b", "account", "USDT"): 120}
    assert snap.spendable_after_buffers[("source", "account", "USDT")] == 400
    assert snap.spendable_after_suggested_transfers[("source", "account", "USDT")] == 100
    assert not snap.suggestions_reserved


def test_transfer_plan_combines_sources_without_double_counting_fees():
    balances = {"source-a": 350, "source-b": 400, "dest-a": 0, "dest-b": 0}
    snap = _treasury(balances)
    for source in ("source-a", "source-b"):
        debit = sum(t.amount_quanta + t.fee_quanta for t in snap.suggested_transfers
                    if t.from_scope.venue_id == source)
        assert debit <= balances[source] - 200
    received = sum(t.amount_quanta for t in snap.suggested_transfers)
    assert received + sum(snap.unfunded_shortfalls.values()) == 400
    assert len({t.transfer_id for t in snap.suggested_transfers}) == len(snap.suggested_transfers)
    assert snap == _treasury(dict(reversed(list(balances.items()))))


def test_halted_transfers_do_not_erase_unfunded_need_or_reserve_spendable():
    snap = _treasury({"source": 500, "dest": 0}, statuses={
        ("source", "account", "USDT"): VenueOperationalStatus.WITHDRAWAL_HALTED,
    })
    assert snap.suggested_transfers[0].blocked_reason == "SOURCE_WITHDRAWAL_HALTED"
    with pytest.raises(ValueError, match="blocked"):
        snap.suggested_transfers[0].to_initiate_postings()
    assert snap.unfunded_shortfalls == {("dest", "account", "USDT"): 200}
    assert snap.spendable_after_suggested_transfers == snap.spendable_after_buffers


@pytest.mark.parametrize("nav", [D(0), D(-1), D("NaN"), D("Infinity")])
def test_invalid_nav_never_reports_zero_risk(nav):
    scale = AssetScaleSpec("USDT", 0)
    snap = evaluate_treasury_state(
        as_of=AT, scoped_balances={_scope("source"): ((LedgerAccount(scale, AccountClass.ASSET_AVAILABLE), 500),)},
        policy=TreasuryBufferPolicy((), (IssuerExposureCap("tether", ("USDT",), D(".5")),)),
        marks_quote={"USDT": D(1)}, total_nav_quote=nav, numeraire="USD", valuation_marks={"USDT": _mark()},
    )
    assert snap.issuer_utilization == {"tether": None}
    assert snap.unavailable_issuers == ("tether",) and snap.valuation_status == "UNAVAILABLE"


@pytest.mark.parametrize("marks", [None, {}, {"USDT": _mark(at=AT - timedelta(hours=1))},
                                   {"USDT": _mark(at=AT + timedelta(seconds=1))},
                                   {"USDT": _mark(asset="OTHER")}])
def test_missing_stale_future_or_wrong_asset_marks_do_not_create_issuer_capacity(marks):
    scale = AssetScaleSpec("USDT", 0)
    snap = evaluate_treasury_state(
        as_of=AT, scoped_balances={_scope("source"): ((LedgerAccount(scale, AccountClass.ASSET_AVAILABLE), 500),)},
        policy=TreasuryBufferPolicy((), (IssuerExposureCap("tether", ("USDT",), D(".5")),)),
        marks_quote={"USDT": D(1)}, total_nav_quote=D(500), numeraire="USD", valuation_marks=marks,
    )
    assert snap.issuer_utilization["tether"] is None and snap.unavailable_issuers == ("tether",)


def test_treasury_gross_custody_and_net_liabilities_are_not_netted_for_issuer_exposure():
    scale = AssetScaleSpec("USDT", 0)
    rows = ((LedgerAccount(scale, AccountClass.ASSET_AVAILABLE), 500),
            (LedgerAccount(scale, AccountClass.RESERVATION_HOLD, "order"), 100),
            (LedgerAccount(scale, AccountClass.LIABILITY_PRINCIPAL, "loan"), -100))
    kwargs = dict(as_of=AT, scoped_balances={_scope("source"): rows},
                  policy=TreasuryBufferPolicy((), (IssuerExposureCap("tether", ("USDT",), D(".8")),)),
                  marks_quote={"USDT": D(1)}, total_nav_quote=D(500), numeraire="USD",
                  valuation_marks={"USDT": _mark()})
    snap = evaluate_treasury_state(**kwargs)
    assert snap.issuer_utilization["tether"] == D("1.2") and snap.breached_issuers == ("tether",)
    assert snap.valuation_status == "AVAILABLE_FROM_SUPPLIED_SNAPSHOT"
    mismatch = evaluate_treasury_state(**{**kwargs, "total_nav_quote": D(600)})
    assert mismatch.issuer_utilization["tether"] is None
    assert "NAV_DOES_NOT_RECONCILE" in mismatch.valuation_issues


def test_treasury_rejects_mixed_environments_scales_and_duplicate_buffers():
    scale = AssetScaleSpec("USDT", 0)
    account = LedgerAccount(scale, AccountClass.ASSET_AVAILABLE)
    common = dict(as_of=AT, policy=TreasuryBufferPolicy(()), marks_quote={}, total_nav_quote=D(1))
    with pytest.raises(ValueError, match="typed ledger scopes"):
        evaluate_treasury_state(**common, scoped_balances={("source", "account"): ((account, 1),)})
    with pytest.raises(ValueError, match="environments"):
        evaluate_treasury_state(**common, scoped_balances={_scope("source"): ((account, 1),),
            LedgerScope(FinancialEnvironment.BACKTEST, "source", "account"): ((account, 1),)})
    with pytest.raises(ValueError, match="scales"):
        evaluate_treasury_state(**common, scoped_balances={_scope("source"): ((account, 1),),
            _scope("dest"): ((LedgerAccount(AssetScaleSpec("USDT", 6), AccountClass.ASSET_AVAILABLE), 1),)})
    buf = VenueLiquidityBuffer("source", "account", scale, 0, 0)
    with pytest.raises(ValueError, match="duplicate"):
        TreasuryBufferPolicy((buf, buf))


@pytest.mark.parametrize("count", [1, 2, 3, 6, 7, 10, 31])
@pytest.mark.parametrize("paradigm", list(AllocationParadigm))
def test_meta_allocation_exactly_conserves_budget_for_difficult_engine_counts(count, paradigm):
    names = tuple(f"e{i:02}" for i in range(count))
    streams = tuple(SpecialistStreamRecord(name, (.01, .02, -.003, .005)) for name in names)
    result = MetaAllocator(names).allocate(streams=streams, qualified_engines=set(names),
                                         available_engines=set(names), paradigm=paradigm)
    assert sum(result.weights.values()) + result.cash_abstention == 1
    assert result.cash_abstention >= 0 and all(0 <= w <= Fraction(1, 2) for w in result.weights.values())
    assert sum(result.weights.values()) == min(Fraction(1), Fraction(count, 2))


def test_bounded_rational_allocation_keeps_floors_caps_and_zero_score_budget():
    weights = bounded_proportional_allocation(
        {"a": Fraction(100), "b": Fraction(1), "c": Fraction(0)}, floor=Fraction(1, 10), cap=Fraction(1, 2),
    )
    assert weights == {"a": Fraction(1, 2), "b": Fraction(2, 5), "c": Fraction(1, 10)}
    zeros = bounded_proportional_allocation({"a": Fraction(0), "b": Fraction(0)}, floor=Fraction(0), cap=Fraction(1))
    assert zeros == {"a": Fraction(1, 2), "b": Fraction(1, 2)}


@pytest.mark.parametrize("basis,expected", [(D(".8"), D(125)), (D(1), D(100)), (D("1.25"), D(80))])
def test_nav_uses_usd_per_usdt_direction_and_equivalent_tmn_conversion(basis, expected):
    session_at = AT + timedelta(hours=16)
    nav = NavReference("TESTUSDT", "TEST", D(100), basis, D(1), D(1), session_at, True)
    assert nav.fair_quote_price() == expected
    assert replace(nav, fx_usdt_to_quote=D(100000)).fair_quote_price() == expected * 100000
    assert replace(nav, share_ratio=D(".5")).fair_quote_price() == expected / 2
    bad_quote = D(100) * basis
    guard = KillSwitchEvaluator().evaluate(KillSwitchState(session_at, 0., True, False,
                                                          token_mid_quote=bad_quote, nav_reference=nav))
    assert ("RWA_NAV_DEVIATION" in guard.reasons) is (basis != 1)


@pytest.mark.parametrize("field", ["underlying_usd_price", "usdt_usd_basis", "fx_usdt_to_quote", "share_ratio"])
@pytest.mark.parametrize("bad", [D(0), D(-1), D("NaN"), D("Infinity")])
def test_nav_refuses_invalid_conversion_inputs(field, bad):
    nav = NavReference("TESTUSDT", "TEST", D(100), D(1), D(1), D(1), AT, True)
    with pytest.raises(ValueError, match="positive finite"):
        replace(nav, **{field: bad})


def _carry_books(*, bid=D(10), visible=D(1), depth=True):
    first = BookTop("USDTTMN", AT, D(99), D(100), D(100), D(100), frozenset())
    last = BookTop("USDTTMN", AT + timedelta(seconds=1), bid, bid + 1, visible, D(100), frozenset(),
                   (((bid, visible),), ((bid + 1, D(100)),)) if depth else None)
    return first, last


def _carry_terms():
    return TmnBorrowTerms("USDTTMN", D(1000), D(2), open_fee_rate=D(0), close_fee_rate=D(0), extend_fee_rate=D(0))


def test_thin_carry_liquidation_retains_nineteen_units_and_990_tmn_debt():
    first, last = _carry_books()
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, last], spot_fee_rate=D(0))
    oracle = depth_walk_liquidation("SELL", D(20), ((D(10), D(1)),), fee_rate=D(0))
    assert result.status == "LIQUIDATED_PARTIAL"
    assert result.filled_base_qty == D(oracle["filled_qty"]) == 1
    assert result.residual_base_qty == 19 and result.remaining_debt_tmn == 990
    assert result.exit_proceeds_tmn == 10 and result.cash_after_debt_tmn == 0
    assert result.final_levered_equity_tmn is None and result.excess_over_1x_tmn is None
    assert result.unlevered_residual_base_qty == 9 and not result.funded_authority


def test_complete_insolvent_carry_exit_preserves_debt_and_signed_equity():
    first, last = _carry_books(visible=D(100))
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, last], spot_fee_rate=D(0))
    assert result.status == "LIQUIDATED_WITH_DEBT" and result.residual_base_qty == 0
    assert result.remaining_debt_tmn == 800 and result.final_levered_equity_tmn == -800
    assert result.final_unlevered_1x_equity_tmn == 100 and result.excess_over_1x_tmn == -900


def test_carry_exit_fees_reduce_repayment_without_erasing_unsold_inventory():
    first, last = _carry_books(visible=D(10))
    result = simulate_tmn_borrow_carry(replace(_carry_terms(), close_fee_rate=D(".03")),
                                       [first, last], spot_fee_rate=D(0))
    assert result.filled_base_qty + result.residual_base_qty == 20
    assert result.exit_proceeds_tmn == 100 and result.exit_fee_tmn == 3
    assert result.remaining_debt_tmn == 903 and result.residual_base_qty == 10
    assert result.final_levered_equity_tmn is None
    with pytest.raises(ValueError, match="funded authority"):
        replace(result, funded_authority=True)


def test_carry_comparison_closes_both_alternatives_at_the_same_stopping_time():
    first, liquidation = _carry_books(visible=D(100))
    later = replace(liquidation, ts_avail=AT + timedelta(seconds=2), bid=D(200), ask=D(201), depth=None)
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, liquidation, later], spot_fee_rate=D(0))
    assert result.comparison_at == liquidation.ts_avail
    assert result.final_unlevered_1x_equity_tmn == 100  # Never borrows the later 200 bid.


@pytest.mark.parametrize("bad_depth", [(), ((('NaN', '1'),), ()), ((('10', '-1'),), ()),
                                      ((('10', '1'), ('11', '1')), ()), ((('9', '1'),), ())])
def test_invalid_depth_never_produces_a_full_carry_close(bad_depth):
    first, last = _carry_books()
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, replace(last, depth=bad_depth)], spot_fee_rate=D(0))
    assert result.liquidation_status == "UNAVAILABLE"
    assert result.filled_base_qty == 0 and result.residual_base_qty == 20
    assert result.remaining_debt_tmn == 1000 and result.final_levered_equity_tmn is None


def test_l1_carry_exit_needs_explicit_quantity_and_partial_horizon_stress_does_not_pass():
    first, last = _carry_books(bid=D(100), depth=False)
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, last], spot_fee_rate=D(0))
    assert result.status == "CLOSED_AT_HORIZON_PARTIAL" and result.filled_base_qty == 1
    absent = simulate_tmn_borrow_carry(_carry_terms(), [first, replace(last, bid_qty=None)], spot_fee_rate=D(0))
    assert absent.status == "CLOSED_AT_HORIZON_UNAVAILABLE" and absent.filled_base_qty == 0
    stress = evaluate_tmn_borrow_stress(terms=_carry_terms(), books=[first, last])
    assert stress.mark_based_maintenance_survival
    assert not stress.executable_exit_complete and not stress.passes_2x_maintenance_survival


def test_hy_leaves_an_already_pd_20_symbol_gram_matrix_unchanged():
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(20261208)
    log_returns = rng.normal(0., .01, (32, 20))
    prices = 100 * np.exp(np.vstack([np.zeros((1, 20)), np.cumsum(log_returns, axis=0)]))
    series = {f"S{i:02}": [(AT + timedelta(seconds=j), float(prices[j, i])) for j in range(len(prices))]
              for i in range(20)}
    represented = np.log(prices[1:] / prices[:-1])
    raw = represented.T @ represented
    assert np.linalg.eigvalsh(raw).min() > .0002
    result = hayashi_yoshida_covariance(series)
    np.testing.assert_allclose(result.matrix, raw, rtol=2e-13, atol=1e-16)
    assert result.repair_trace_norm == result.repair_frobenius_norm == 0
    assert result == hayashi_yoshida_covariance(dict(reversed(list(series.items()))))


def test_spectral_repair_and_actual_change_norm_match_independent_eigh():
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(111)
    q, _ = np.linalg.qr(rng.normal(size=(12, 12)))
    raw = q @ np.diag(np.linspace(-.02, .04, 12)) @ q.T
    raw = (raw + raw.T) / 2
    repaired, change = _psd_repair(raw.tolist())
    eig, vectors = np.linalg.eigh(raw)
    expected = vectors @ np.diag(np.maximum(eig, 1e-12)) @ vectors.T
    np.testing.assert_allclose(repaired, expected, rtol=1e-10, atol=2e-14)
    assert change == pytest.approx(np.abs(np.linalg.eigvalsh(np.asarray(repaired) - raw)).sum(), rel=1e-10)
    assert np.linalg.eigvalsh(repaired).min() >= 1e-12 - 2e-14


def test_eigensolver_refuses_nonconvergence_invalid_input_and_unsupported_dimension():
    with pytest.raises(ArithmeticError, match="converge"):
        _jacobi_eigen_symmetric([[1., .5], [.5, 1.]], max_iter=0)
    for bad in ([[math.nan]], [[math.inf]], [[1., .2], [.1, 1.]], [[1., 2.]]):
        with pytest.raises(ValueError):
            _psd_repair(bad)
    with pytest.raises(ValueError, match="64"):
        _psd_repair([[0.] * 65 for _ in range(65)])
    with pytest.raises(ValueError, match="finite"):
        hayashi_yoshida_covariance({"A": [(AT, 100.), (AT + timedelta(seconds=1), math.nan)]})


def test_cost_dominated_multiperiod_heuristic_selects_hold_cash_without_claiming_optimality():
    kwargs = dict(current_weights=(0.,), forecast_returns=(.0001,), forecast_decay_per_step=(1.,),
                  covariance_diag=(.0004,), impact_coeffs=(0.,), nav_quote=1000., volume_quote=(100000.,), horizon=3)
    free = evaluate_multiperiod_challenger(**kwargs, linear_cost_bps=(0.,))
    costly = evaluate_multiperiod_challenger(**kwargs, linear_cost_bps=(16.,))
    assert free.first_step_weights[0] > 0 and free.total_utility > 0
    assert costly.selected_candidate == "HOLD_CURRENT" and costly.total_utility == 0
    assert all(step.weights == (0.,) for step in costly.steps)
    assert dict(costly.candidate_utilities)["FORECAST_GLIDE"] < 0
    assert not costly.optimality_certified and not costly.funded_authority
    with pytest.raises(ValueError, match="optimality"):
        replace(costly, optimality_certified=True)
    with pytest.raises(ValueError, match="funded authority"):
        replace(costly, funded_authority=True)


def test_trajectory_refuses_an_overflowing_target_instead_of_fabricating_cash():
    with pytest.raises(ValueError, match="finite numerical contract"):
        evaluate_multiperiod_challenger(
            current_weights=(0.,), forecast_returns=(1e308,), forecast_decay_per_step=(1.,),
            covariance_diag=(0.,), linear_cost_bps=(0.,), impact_coeffs=(0.,),
            nav_quote=1000., volume_quote=(1000.,),
        )


def test_selected_trajectory_cost_and_aggregate_turnover_match_independent_accounting():
    current = (.7, .2)
    args = dict(current_weights=current, forecast_returns=(-.01, .02), forecast_decay_per_step=(.9, .8),
                covariance_diag=(.04, .01), linear_cost_bps=(4., 7.), impact_coeffs=(.1, .2),
                nav_quote=1000., volume_quote=(10000., 20000.), horizon=4, max_step_turnover=.1)
    result = evaluate_multiperiod_challenger(**args)
    prior = current
    objective = 0.
    for step in result.steps:
        delta = [abs(w - p) for w, p in zip(step.weights, prior, strict=True)]
        assert sum(delta) <= .1 + 1e-14 and min(step.weights) >= 0 and sum(step.weights) <= 1 + 1e-14
        fee = sum(c / 10000 * d + impact * d ** 1.5 * math.sqrt(1000 / volume)
                  for c, d, impact, volume in zip((4., 7.), delta, (.1, .2), (10000., 20000.), strict=True))
        expected = sum(mu * decay ** step.step_idx * w for mu, decay, w in
                       zip((-.01, .02), (.9, .8), step.weights, strict=True))
        risk = sum(var * w ** 2 for var, w in zip((.04, .01), step.weights, strict=True))
        assert step.transaction_cost == pytest.approx(fee)
        objective += expected - risk - fee
        prior = step.weights
    assert result.total_utility == pytest.approx(objective)
    assert result.total_utility >= dict(result.candidate_utilities)["HOLD_CURRENT"]


def test_carry_opening_spread_can_force_immediate_liquidation():
    first, later = _carry_books(bid=D(100), visible=D(100))
    first = replace(first, bid=D(40))
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, later], spot_fee_rate=D(0))
    assert result.comparison_at == first.ts_avail
    assert result.status == "LIQUIDATED_WITH_DEBT" and result.warning_events == 1
    assert result.remaining_debt_tmn == 200 and result.final_levered_equity_tmn == -200
    assert result.final_unlevered_1x_equity_tmn == 400


def test_carry_opening_warning_is_not_erased_by_later_recovery():
    first, later = _carry_books(bid=D(100), visible=D(100))
    first = replace(first, bid=D(65))
    result = simulate_tmn_borrow_carry(_carry_terms(), [first, later], spot_fee_rate=D(0))
    assert result.status == "CLOSED_AT_HORIZON" and result.warning_events == 1


@pytest.mark.parametrize("renew", [False, True])
def test_carry_cannot_value_or_close_expiry_with_later_observation(renew):
    first, later = _carry_books(bid=D(100), visible=D(100))
    terms = replace(_carry_terms(), extend_fee_rate=D("0.01"), extend_interval_s=12 * 3600,
                    max_age_days=1, allow_renewal_at_expiry=renew)
    later = replace(later, ts_avail=AT + timedelta(days=3))
    result = simulate_tmn_borrow_carry(terms, [first, later], spot_fee_rate=D(0))
    assert result.exit_reason == "EXPIRY_OBSERVATION_UNAVAILABLE"
    assert result.comparison_at == AT + timedelta(days=1)
    assert result.total_extend_fees_tmn == D("20.10")
    assert result.total_roll_fees_tmn == 0 and result.roll_count == 0
    assert result.liquidation_status == result.unlevered_liquidation_status == "UNAVAILABLE"
    assert result.filled_base_qty == 0 and result.residual_base_qty == 20
    assert result.remaining_debt_tmn == D("1020.10")
    assert result.final_levered_equity_tmn is result.final_unlevered_1x_equity_tmn is None
    assert result.excess_over_1x_tmn is None
    assert not evaluate_tmn_borrow_stress(terms=terms, books=[first, later]).passes_2x_maintenance_survival


def test_carry_renews_at_observed_expiry_after_extension_and_never_uses_future_quote():
    first, expiry = _carry_books(bid=D(100), visible=D(100))
    terms = replace(_carry_terms(), close_fee_rate=D("0.01"), extend_fee_rate=D("0.01"),
                    extend_interval_s=12 * 3600, max_age_days=1)
    expiry = replace(expiry, ts_avail=AT + timedelta(days=1))
    later = replace(expiry, ts_avail=AT + timedelta(days=1, hours=12))
    result = simulate_tmn_borrow_carry(terms, [later, first, expiry], spot_fee_rate=D(0))
    assert result.roll_count == 1 and result.total_roll_fees_tmn == D(20)
    assert result.total_extend_fees_tmn == D("30.5010")
    assert result.exit_reason == "CLOSED_AT_HORIZON" and result.comparison_at == later.ts_avail
    assert result.final_levered_equity_tmn == D("929.4990")


def test_carry_does_not_charge_renewal_on_already_liquidated_debt():
    first, expiry = _carry_books(bid=D(40), visible=D(100))
    terms = replace(_carry_terms(), close_fee_rate=D("0.01"), max_age_days=1)
    expiry = replace(expiry, ts_avail=AT + timedelta(days=1))
    result = simulate_tmn_borrow_carry(terms, [first, expiry], spot_fee_rate=D(0))
    assert result.status == "LIQUIDATED_WITH_DEBT"
    assert result.total_roll_fees_tmn == 0 and result.roll_count == 0
    assert result.remaining_debt_tmn == 208
