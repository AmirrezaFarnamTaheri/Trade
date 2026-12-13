"""Comprehensive Wave 2 tests: Treasury, all 5 Specialist Controllers, MetaAllocator & MultiPeriod Challenger."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.accounting.valuation import ValuationMark
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.forecasts.proposals import SignalProvenance
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import BookTop
from gym.domain.portfolio import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
    evaluate_multiperiod_challenger,
)
from gym.domain.quoting_policy import KillSwitchState
from gym.domain.strategies import (
    BEAR_MAJORS_4,
    IGNITION_18_CRYPTO,
    ArbitrageEdgeSpec,
    BearMajorsConfig,
    DefensiveMacroController,
    DomainGateTier,
    MajorsSwingController,
    MakerModelVariant,
    MakerSpecialistConfig,
    MakerSpecialistController,
    RareConvictionAltsController,
    RelativeValueArbController,
    compute_daily_vol_and_kaufman_er,
    evaluate_bellman_continuation,
    evaluate_calm_bear_short_signal,
    evaluate_tmn_borrow_stress,
    expand_bellman_interactions,
    make_scheduled_maker_replanner,
)
from gym.domain.strategies.defensive_macro import estimate_four_factor_loadings
from gym.domain.strategies.rare_conviction_alts import topk_dropout_select
from gym.domain.tmn_carry import TmnBorrowTerms
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.maker_queue_archive import MakerScenarioArchive
from gym.services.trading.workflow_oms import WorkflowOMS
from gym.services.treasury import (
    IssuerExposureCap,
    TreasuryBufferPolicy,
    VenueLiquidityBuffer,
    VenueOperationalStatus,
    evaluate_treasury_state,
)


def _prov(engine: str = "e1", strategy: str = "s1") -> SignalProvenance:
    h = "a" * 64
    return SignalProvenance(engine, strategy, "1", h, h, h, h)


def _rules(venue: str = "wallex", sym: str = "BTCUSDT", base: str = "BTC", quote: str = "USDT") -> VenueInstrumentRules:
    return VenueInstrumentRules(
        venue,
        f"{venue}:{sym}",
        base,
        quote,
        6,
        6,
        10,
        Decimal("0.1"),
        10,
        None,
        Decimal("5"),
        None,
        None,
        None,
        "quote",
        None,
        None,
        Decimal("-0.0002"),
        Decimal("0.0016"),
        True,
        3,
    )


def test_shared_treasury_buffers_issuer_caps_and_halted_transfers(tmp_path):
    store = FinancialStore(tmp_path / "treasury.sqlite3")
    usdt = AssetScaleSpec("USDT", 6)
    xaut = AssetScaleSpec("XAUT", 6)
    s_wallex = LedgerScope(FinancialEnvironment.PAPER, "wallex", "acct-1")
    s_nobitex = LedgerScope(FinancialEnvironment.PAPER, "nobitex", "acct-1")
    t0 = datetime(2026, 12, 1, tzinfo=UTC)

    store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(s_wallex, "init-w", "OPEN", opening_balance_postings(usdt, 900_000_000) + opening_balance_postings(xaut, 100_000_000), origin_frame_id="a" * 64),
            0,
        ),
        committed_at=t0,
    )
    store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(s_nobitex, "init-n", "OPEN", opening_balance_postings(usdt, 40_000_000), origin_frame_id="a" * 64),
            0,
        ),
        committed_at=t0,
    )

    policy = TreasuryBufferPolicy(
        buffers=(
            VenueLiquidityBuffer("wallex", "acct-1", usdt, 100_000_000, 200_000_000),
            VenueLiquidityBuffer("nobitex", "acct-1", usdt, 100_000_000, 200_000_000),
        ),
        issuer_caps=(
            IssuerExposureCap("TETHER_USDT", ("USDT",), Decimal("0.85")),
            IssuerExposureCap("TETHER_GOLD", ("XAUT",), Decimal("0.20")),
        ),
        default_transfer_fee_quanta=1_000_000,
    )
    snap = evaluate_treasury_state(
        as_of=t0,
        scoped_balances={
            s_wallex: FinancialStore.scope_snapshot(store.path, s_wallex).balances,
            s_nobitex: FinancialStore.scope_snapshot(store.path, s_nobitex).balances,
        },
        policy=policy,
        marks_quote={"USDT": Decimal(1), "XAUT": Decimal("2.5")},
        total_nav_quote=Decimal("1190"),
        numeraire="USDT",
        valuation_marks={"XAUT": ValuationMark("XAUT", t0, t0, *(Decimal("2.5"),) * 5, "synthetic-test")},
        venue_statuses={("wallex", "acct-1", "USDT"): VenueOperationalStatus.WITHDRAWAL_HALTED},
    )
    assert snap.spendable_after_buffers[("wallex", "acct-1", "USDT")] == 800_000_000
    assert len(snap.shortfall_requests) == 1 and snap.shortfall_requests[0].venue_id == "nobitex"
    assert snap.shortfall_requests[0].requested_quanta == 160_000_000
    assert len(snap.suggested_transfers) == 1
    assert snap.suggested_transfers[0].blocked_reason == "SOURCE_WITHDRAWAL_HALTED"
    assert snap.issuer_utilization["TETHER_GOLD"] > Decimal("0.20")
    assert "TETHER_GOLD" in snap.breached_issuers

    frozen_snap = evaluate_treasury_state(
        as_of=t0,
        scoped_balances={s_wallex: FinancialStore.scope_snapshot(store.path, s_wallex).balances},
        policy=policy,
        marks_quote={"USDT": Decimal(1), "XAUT": Decimal("2.5")},
        total_nav_quote=Decimal("1150"),
        numeraire="USDT",
        valuation_marks={"XAUT": ValuationMark("XAUT", t0, t0, *(Decimal("2.5"),) * 5, "synthetic-test")},
        venue_statuses={("wallex", "acct-1", "USDT"): VenueOperationalStatus.FROZEN},
    )
    assert frozen_snap.spendable_after_buffers[("wallex", "acct-1", "USDT")] == 0


def test_five_specialist_controllers_and_scheduled_maker_replanner(tmp_path):
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    rules = _rules()
    book = FeasibilityBook(((Decimal("99.5"), Decimal("10")),), ((Decimal("100.5"), Decimal("10")),), 0)

    # Family 1: Maker (AS/GLFT/PAVA) + KillSwitch + scheduled replanner
    maker = MakerSpecialistController(MakerSpecialistConfig(variant=MakerModelVariant.GLFT_HAZARD, levels_per_side=2))
    prop, decision = maker.propose(
        provenance=_prov("maker-quoting", "maker-as-glft"),
        venue_id="wallex",
        account_id="acct-1",
        rules=rules,
        book=book,
        inventory_quanta=1_000_000,
        target_inventory_quanta=0,
        max_inventory_quanta=10_000_000,
        sigma_horizon_bps=Decimal("40"),
        kill_state=KillSwitchState(as_of=t0, quote_age_s=0.1, shard_connected=True, uncertain_cancel_active=False),
    )
    assert not decision.halted and prop is not None and len(prop.levels) == 4
    halted_prop, halted_dec = maker.propose(
        provenance=_prov("maker-quoting", "maker-as-glft"),
        venue_id="wallex",
        account_id="acct-1",
        rules=rules,
        book=book,
        inventory_quanta=0,
        target_inventory_quanta=0,
        max_inventory_quanta=10_000_000,
        sigma_horizon_bps=Decimal("40"),
        kill_state=KillSwitchState(as_of=t0, quote_age_s=25.0, shard_connected=True, uncertain_cancel_active=False),
    )
    assert halted_dec.halted and halted_prop is None

    # Test wired scheduled maker replanner with WorkflowOMS + FinancialStore
    from gym.domain.execution.maker_quote_planner import (
        MakerEpisode,
        MakerQueueSensitivity,
    )
    from gym.domain.forecasts.proposals import CapitalBudgetRequest

    store = FinancialStore(tmp_path / "maker.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "acct-1")
    usdt = AssetScaleSpec("USDT", 6)
    btc = AssetScaleSpec("BTC", 6)
    seq = store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(scope, "m-open", "OPEN", opening_balance_postings(usdt, 500_000_000) + opening_balance_postings(btc, 5_000_000), origin_frame_id="a" * 64),
            0,
        ),
        committed_at=t0,
    ).seq
    lease_svc = CapitalLeaseService(store, scope)
    from gym.domain.accounting.capital import LeaseAllocation, RankedCapitalRequest

    lease_svc.grant(
        RankedCapitalRequest("lease-m1", 5, CapitalBudgetRequest("maker-quoting", "TACTICAL", "wallex", "acct-1", "USDT", 200_000_000, 3600, Decimal("1"), 3600), Decimal("200")),
        usdt,
        "a" * 64,
        seq,
        at=t0,
        additional_allocations=(LeaseAllocation(btc, 2_000_000),),
        strategy_id="maker-as-glft",
    )
    oms = WorkflowOMS(store, scope)

    def _archive_builder(proposal, _rules, _book, at):
        from gym.services.trading.maker_queue_archive import _decision_digest, _top

        n = len(proposal.levels)
        ep = MakerEpisode(1, (1_000_000,) * n, tuple(lvl.limit_price + (Decimal("0.4") if lvl.side == OrderSide.BUY else Decimal("-0.4")) for lvl in proposal.levels))
        sens = tuple(MakerQueueSensitivity(name, (ep,)) for name in ("OPTIMISTIC", "CENTRAL", "CONSERVATIVE"))
        d = _decision_digest(proposal, _rules, _top(dict(_book.bids), dict(_book.asks)))
        return MakerScenarioArchive(sens, (("test", "a" * 64),), at, d)

    replanner = make_scheduled_maker_replanner(
        oms=oms, lease_id="lease-m1", controller=maker, archive_builder=_archive_builder,
        config_sha256="a" * 64, feature_sha256="b" * 64, qualification_sha256="c" * 64,
    )
    live_book = BookTop(
        symbol="BTCUSDT",
        ts_avail=t0,
        bid=Decimal("99.5"),
        ask=Decimal("100.5"),
        bid_qty=Decimal("10"),
        ask_qty=Decimal("10"),
        flags=set(),
    )
    preview = replanner("ladder-1", "wallex:BTCUSDT", live_book, rules, t0)
    assert preview is not None and len(preview.workflow.orders) >= 1

    # Family 2: Relative-Value & TMN Arbitrage (8-property XEMM route)
    rv = RelativeValueArbController()
    nobitex_rules = _rules("nobitex", "BTCUSDT", "BTC", "USDT")
    opp = rv.evaluate_two_leg_route(
        provenance=_prov("relative-value-arb", "xemm"),
        route_id="route-1",
        as_of=t0,
        primary=ArbitrageEdgeSpec("wallex", "acct-1", rules, FeasibilityBook(((Decimal("99"), Decimal("5")),), ((Decimal("100"), Decimal("5")),), 0), t0, 0, Decimal("0.05"), Decimal("0.10")),
        hedge=ArbitrageEdgeSpec("nobitex", "acct-2", nobitex_rules, FeasibilityBook(((Decimal("102"), Decimal("5")),), ((Decimal("103"), Decimal("5")),), 0), t0, 0, Decimal("0.02"), Decimal("0.10")),
        primary_side=OrderSide.BUY,
        base_qty_quanta=1_000_000,
    )
    assert opp is not None and opp.expected_cycle_net_quote > Decimal(1)

    # Family 3: Majors Swing (Conditioned FDM <= 2.5 + downside vol challenger)
    swing = MajorsSwingController()
    forecast, target = swing.build_forecast_and_target(
        provenance=_prov("majors-swing", "majors-ewmac-ols-fdm"),
        venue_id="wallex",
        account_id="acct-1",
        instrument_id="wallex:BTCUSDT",
        raw_signals={"ewmac": 12.0, "ols_slope": 9.0, "accel": 6.0},
        signal_scalers={"ewmac": 1.0, "ols_slope": 1.2, "accel": 1.0},
        signal_weights={"ewmac": 0.4, "ols_slope": 0.4, "accel": 0.2},
        signal_corr=[[1.0, 0.2, 0.1], [0.2, 1.0, 0.15], [0.1, 0.15, 1.0]],
        sample_count=120,
        ann_vol=0.45,
        downside_ann_vol=0.35,
    )
    assert Decimal("-20") <= forecast.scaled_forecast_20 <= Decimal("20")
    assert target.target_weight > Decimal(0)

    # Family 4: Rare-Event Alts (4-tier domain gate permits rare ignition tail!)
    rare = RareConvictionAltsController()
    thesis = rare.evaluate_episode(
        provenance=_prov("rare-conviction-alts", "ignition-episode-barrier"),
        instrument_id="wallex:SOLUSDT",
        thesis_id="th-sol-1",
        calibrated_brier_ref="brier:0.18",
        entry_price=Decimal("150"),
        linear_score=1.4,
        payoff_given_event_bps=Decimal("450"),
        loss_given_false_pos_bps=Decimal("180"),
        fee_round_trip_bps=Decimal("32"),
        mahalanobis_d2=25.0,  # Tail observation still evaluated under RARE_REPRESENTED_IGNITION_TAIL!
        expires_at_ns=int((t0 + timedelta(hours=12)).timestamp() * 1e9),
    )
    assert thesis is not None and thesis.domain_gate_status == DomainGateTier.RARE_REPRESENTED_IGNITION_TAIL.value
    assert topk_dropout_select(("SOLUSDT", "ETHUSDT", "AVAXUSDT", "NEARUSDT"), {"NEARUSDT", "DOGEUSDT"}, k=3, n_drop=1) == (
        "NEARUSDT", "SOLUSDT", "ETHUSDT"
    )

    # Family 5: Defensive Macro + WS8A offline margin stress
    macro = DefensiveMacroController()
    risk_spec = estimate_four_factor_loadings(
        [0.01 * i for i in range(-6, 7)], [0.008 * i for i in range(-6, 7)],
        [0.002 * i for i in range(-6, 7)], [0.0] * 13, [0.003 * i for i in range(-6, 7)],
        instrument_id="wallex:BTCUSDT",
    )
    assert risk_spec.beta_market > 0
    targets = macro.propose_defensive_targets(
        provenance=_prov("defensive-macro", "metals-hedge"),
        venue_id="wallex",
        account_id="acct-1",
        desired_weights={"BTCUSDT": 0.4, "XAUTUSDT": 0.3, "PAXGUSDT": 0.3},
        current_weights={"BTCUSDT": 0.4},
        stablecoin_depeg_active=True,
    )
    metals_sum = sum(t.target_weight for t in targets if t.instrument_id.endswith(("XAUTUSDT", "PAXGUSDT")))
    assert metals_sum <= Decimal("0.31")

    tmn_books = [
        BookTop(
            symbol="USDTTMN",
            ts_avail=t0 + timedelta(hours=h),
            bid=Decimal("60000"),
            ask=Decimal("60100"),
            bid_qty=Decimal("100"),
            ask_qty=Decimal("100"),
            flags=set(),
        )
        for h in range(5)
    ]
    stress = evaluate_tmn_borrow_stress(
        terms=TmnBorrowTerms("USDTTMN", Decimal("10000000"), Decimal("1.5")),
        books=tmn_books,
        worst_4h_move_999_pct=Decimal("0.18"),
    )
    assert not stress.funded_authority and stress.mark_based_maintenance_survival
    assert not stress.executable_exit_complete and not stress.passes_2x_maintenance_survival

    # Nested-OOS MetaAllocator & MultiPeriod Challenger
    meta = MetaAllocator(("maker", "swing", "rare"), min_weight=Fraction(0), max_weight=Fraction(3, 5))
    streams = (
        SpecialistStreamRecord("maker", (0.002, 0.001, 0.003, 0.0015, 0.002), opportunity_score=1.5),
        SpecialistStreamRecord("swing", (0.01, -0.005, 0.015, -0.002, 0.008), opportunity_score=1.0),
        SpecialistStreamRecord("rare", (-0.01, 0.03, -0.005, 0.02, 0.0), opportunity_score=0.8),
    )
    alloc = meta.allocate(
        streams=streams,
        qualified_engines={"maker", "swing"},
        available_engines={"maker", "swing", "rare"},
        paradigm=AllocationParadigm.EQUAL_RISK_CONTRIBUTION,
    )
    assert alloc.weights["rare"] == 0 and sum(alloc.weights.values()) + alloc.cash_abstention == 1

    mp = evaluate_multiperiod_challenger(
        current_weights=(0.2, 0.2),
        forecast_returns=(0.015, 0.005),
        forecast_decay_per_step=(0.8, 0.7),
        covariance_diag=(0.0004, 0.0009),
        linear_cost_bps=(16.0, 16.0),
        impact_coeffs=(0.5, 0.5),
        nav_quote=10_000.0,
        volume_quote=(500_000.0, 200_000.0),
    )
    assert mp.horizon == 3 and len(mp.first_step_weights) == 2


def test_absorbed_calm_bear_short_and_bellman_stopping():
    from types import SimpleNamespace

    # Absorbed bear-majors short signal (gated when margin authority is disarmed)
    swing = MajorsSwingController()
    sigs = {
        sym: SimpleNamespace(s1_trend=-0.45, yang_zhang_vol=0.04)
        for sym in BEAR_MAJORS_4
    }
    accel = dict.fromkeys(BEAR_MAJORS_4, -0.05)
    assert swing.propose_calm_bear_short(
        provenance=_prov("majors-swing", "calm-bear"),
        venue_id="nobitex",
        account_id="acct-1",
        day_sigs=sigs,
        day_accel=accel,
        daily_breadth=0.15,
        margin_authority_enabled=False,
    ) == []

    weights = evaluate_calm_bear_short_signal(sigs, accel, daily_breadth=0.15, cfg=BearMajorsConfig())
    assert set(weights) == set(BEAR_MAJORS_4)
    assert all(w < 0.0 for w in weights.values()) and abs(sum(weights.values()) + 1.0) < 1e-6

    proposals = swing.propose_calm_bear_short(
        provenance=_prov("majors-swing", "calm-bear"),
        venue_id="nobitex",
        account_id="acct-1",
        day_sigs=sigs,
        day_accel=accel,
        daily_breadth=0.15,
        margin_authority_enabled=True,
    )
    assert len(proposals) == 4 and all(p.target_weight < Decimal("0") for p in proposals)

    # Pure-stdlib Kaufman ER & realized vol helper
    t0 = datetime(2026, 11, 1, tzinfo=UTC)
    panel_1d = {
        "BTCUSDT": [
            SimpleNamespace(ts_avail=t0 + timedelta(days=i), close=100.0 + i * 2.0)
            for i in range(25)
        ]
    }
    ann_vol, er = compute_daily_vol_and_kaufman_er(panel_1d, ("BTCUSDT",))
    assert len(ann_vol["BTCUSDT"]) >= 5 and max(er["BTCUSDT"].values()) > 0.99

    # Absorbed IGNITION_18_CRYPTO + pure-stdlib Bellman stopping continuation
    assert len(IGNITION_18_CRYPTO) == 18
    rare = RareConvictionAltsController()
    vec10 = [1.0, 0.05, 0.08, 0.25, 0.4, 2.0, 1.5, 0.02, 0.5, 0.7]
    feats = expand_bellman_interactions(vec10)
    assert len(feats) == 16 and abs(feats[10] - (0.08 * 0.4)) < 1e-9
    w16 = [0.0] * 10 + [50.0, -20.0, 0.0, 100.0, 0.0, 10.0]
    decision = evaluate_bellman_continuation(vec10, w16, bias_bps=12.0, min_edge_bps=10.0)
    assert decision.should_hold and decision.wait_value_bps > 15.0
    assert rare.evaluate_continuation(vec10, w16, bias_bps=-50.0, min_edge_bps=10.0).should_hold is False


def test_forward_signal_universe_clusters_metals_and_path_pnl():
    from gym.domain.strategies.forward_signals import (
        BASE_13_SYMBOLS,
        NOBITEX_MARGIN_ELIGIBLE_USDT,
        build_cluster_groups,
        compute_defensive_metals_reserve,
        compute_second_order_trend_map,
        select_leverage_and_collateral,
        simulate_episode_path_pnl,
    )
    from gym.domain.strategy_sleeves import SleeveSignal
    from gym.domain.timeframe_panel import BarPoint

    assert len(BASE_13_SYMBOLS) == 13 and set(BASE_13_SYMBOLS).issubset(NOBITEX_MARGIN_ELIGIBLE_USDT)
    groups = build_cluster_groups(("BTCUSDT", "ETHUSDT", "AAVEUSDT", "SOLUSDT", "AVAXUSDT", "XAUTUSDT"))
    assert groups["ETH_DEFI"] == (1, 2) and groups["ALT_L1"] == (3, 4) and "BTC_MAJOR" not in groups

    t0 = datetime(2025, 2, 1, tzinfo=UTC)
    sigs = {
        "XAUTUSDT": SleeveSignal("XAUTUSDT", t0, 0.7, None, None, 0.1, 3, 0.01, 1.0, True),
        "PAXGUSDT": SleeveSignal("PAXGUSDT", t0, 0.7, None, None, 0.1, 3, 0.01, 1.0, True),
        "SLVONUSDT": SleeveSignal("SLVONUSDT", t0, -0.2, None, None, 0.1, 3, 0.02, 1.0, True),
    }
    assert sum(compute_defensive_metals_reserve(sigs, crypto_breadth=0.60).values()) == 0.0
    bear_w = compute_defensive_metals_reserve(sigs, crypto_breadth=0.10)
    assert 0.20 <= bear_w["XAUTUSDT"] <= 0.25 and bear_w["SLVONUSDT"] == 0.0

    acc = compute_second_order_trend_map({t0: sigs}, ("XAUTUSDT",))
    assert -1.0 <= acc[t0]["XAUTUSDT"] <= 1.0
    assert select_leverage_and_collateral(0.02, score_is_return=True, base_prob=0.5, use_conformal=False, recent_scores=[], in_dd_throttle=False) == (1.5, 0.30)
    assert select_leverage_and_collateral(0.02, score_is_return=True, base_prob=0.5, use_conformal=False, recent_scores=[], in_dd_throttle=True) == (1.0, 0.30)

    bars = [
        BarPoint("BTCUSDT", t0 + timedelta(hours=2 * i), t0 + timedelta(hours=2 * (i + 1)), 100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i, 10.0, "test", True, 1.0, 0, True, "LIVE")
        for i in range(6)
    ]
    assert simulate_episode_path_pnl(bars, 0, 0.02, leg_cost=0.0) > 0.0


@pytest.mark.parametrize("variant", tuple(MakerModelVariant))
def test_maker_specialist_inventory_ladder_is_post_only_and_respects_cap(variant):
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    controller = MakerSpecialistController(MakerSpecialistConfig(variant=variant))
    args = dict(
        provenance=_prov(), venue_id="wallex", account_id="acct-1", rules=_rules(),
        book=FeasibilityBook(((Decimal("99.5"), Decimal("10")),), ((Decimal("100.5"), Decimal("10")),), 0),
        inventory_quanta=0, target_inventory_quanta=0, max_inventory_quanta=10_000_000,
        sigma_horizon_bps=Decimal("40"), kill_state=KillSwitchState(t0, 0.1, True, False),
        empirical_fill_rates=((Decimal("10"), Decimal("20"), Decimal("30")), [0.5, 0.4, 0.2]),
    )
    buy, decision = controller.propose(**args)
    assert not decision.halted and buy is not None and buy.post_only_required
    assert all(level.side == OrderSide.BUY and level.limit_price < Decimal("100.5") for level in buy.levels)
    sell, decision = controller.propose(**(args | {"inventory_quanta": 5_000_000}))
    assert not decision.halted and sell is not None
    assert all(level.side == OrderSide.SELL and level.limit_price > Decimal("99.5") for level in sell.levels)
    assert controller.propose(**(args | {"max_inventory_quanta": 0}))[0] is None
    assert controller.propose(**(args | {"book": FeasibilityBook((), args["book"].asks, 0)}))[0] is None
    crossed = FeasibilityBook(((Decimal("101"), Decimal(1)),), args["book"].asks, 0)
    proposal, decision = controller.propose(**(args | {"book": crossed}))
    assert proposal is None and decision.halted and "CROSSED_BOOK" in decision.reasons
    # Even a valid book may not offer sufficient net edge for the policy.
    high_threshold = MakerSpecialistController(MakerSpecialistConfig(variant=variant, min_expected_edge_bps=Decimal("10000")))
    assert high_threshold.propose(**args)[0] is None


@pytest.mark.parametrize("changes", [{"levels_per_side": 0}, {"levels_per_side": 4}, {"min_quote_lifetime_ms": 249}])
def test_maker_rejects_unbounded_ladder_or_cancel_rate(changes):
    with pytest.raises(ValueError):
        MakerSpecialistConfig(**changes)


def test_arbitrage_requires_fresh_sustainable_and_executable_depth_on_both_legs():
    from dataclasses import replace

    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    primary = ArbitrageEdgeSpec(
        "wallex", "acct-1", _rules(),
        FeasibilityBook(((Decimal("105"), Decimal("0.5")), (Decimal("104"), Decimal("0.5"))),
                        ((Decimal("106"), Decimal(2)),), 0),
        t0, 0, Decimal("0.02"), Decimal("0.10"),
    )
    hedge = ArbitrageEdgeSpec(
        "nobitex", "acct-2", _rules("nobitex"),
        FeasibilityBook(((Decimal("99"), Decimal(2)),), ((Decimal("100"), Decimal(2)),), 0),
        t0, 0, Decimal("0.02"), Decimal("0.10"),
    )
    args = dict(provenance=_prov(), route_id="sell-first", as_of=t0, primary=primary,
                hedge=hedge, primary_side=OrderSide.SELL, base_qty_quanta=1_000_000)
    controller = RelativeValueArbController()
    opportunity = controller.evaluate_two_leg_route(**args)
    assert opportunity is not None
    assert opportunity.legs[0].limit_price == Decimal("104.5")
    assert opportunity.legs[1].side == OrderSide.BUY
    reserve, = opportunity.recovery_reservation
    assert reserve.asset == "USDT" and reserve.principal_quanta == 104_970_250
    assert reserve.worst_fee_quanta > 0
    for change in (
        {"base_qty_quanta": 0}, {"base_qty_quanta": 2_000_000},
        {"sustainable_inventory_ok": False},
        {"hedge": replace(hedge, observed_at=t0 + timedelta(seconds=2))},
        {"hedge": replace(hedge, book=FeasibilityBook(hedge.book.bids, (), 0))},
        {"hedge": replace(hedge, replenishment_cost_quote=Decimal(100))},
    ):
        assert controller.evaluate_two_leg_route(**(args | change)) is None


def test_majors_spot_forecasts_neutralize_missing_signals_and_negative_exposure():
    controller = MajorsSwingController()
    args = dict(provenance=_prov(), venue_id="wallex", account_id="acct-1",
                instrument_id="wallex:BTCUSDT", raw_signals={"a": 10.0, "b": 8.0},
                signal_scalers={}, signal_weights={"a": 0.5, "b": 0.5},
                signal_corr=[[1.0, 0.0], [0.0, 1.0]], sample_count=120,
                ann_vol=0.5, downside_ann_vol=0.25)
    for change in ({"raw_signals": {}}, {"ann_vol": 0.0}, {"signal_weights": {"a": 0.0, "b": -1.0}}):
        forecast, target = controller.build_forecast_and_target(**(args | change))
        assert forecast.mu_net_bps == 0 and target.target_weight == 0
    forecast, target = controller.build_forecast_and_target(**args)
    _, downside = controller.build_forecast_and_target(**args, use_downside_vol_challenger=True)
    crowded_forecast, crowded = controller.build_forecast_and_target(**args, perp_funding_z=2.0)
    assert downside.target_weight > target.target_weight > crowded.target_weight > 0
    assert crowded_forecast.mu_net_bps < forecast.mu_net_bps
    bearish, flat = controller.build_forecast_and_target(**(args | {"raw_signals": {"a": -10.0, "b": -8.0}}))
    assert bearish.mu_net_bps < 0 and flat.target_weight == 0
    weak, _ = controller.build_forecast_and_target(**(args | {"sample_count": 1}))
    assert weak.scaled_forecast_20 < forecast.scaled_forecast_20


def test_bear_short_gate_rejects_broad_upturn_and_acceleration_reversal():
    from types import SimpleNamespace

    sigs = {"BTCUSDT": SimpleNamespace(s1_trend=-0.5, yang_zhang_vol=0.04),
            "ETHUSDT": SimpleNamespace(s1_trend=None, yang_zhang_vol=0.04),
            "SOLUSDT": SimpleNamespace(s1_trend=0.2, yang_zhang_vol=0.04)}
    assert evaluate_calm_bear_short_signal(sigs, {}, 0.5) == {}
    assert evaluate_calm_bear_short_signal(sigs, {"BTCUSDT": 0.2}, 0.1) == {}
    assert evaluate_calm_bear_short_signal(sigs, {}, 0.1, BearMajorsConfig(gross_short_budget=0)) == {}
    weights = evaluate_calm_bear_short_signal(sigs, {}, 0.1, BearMajorsConfig(use_inv_vol=False))
    assert set(weights) == {"BTCUSDT"} and weights["BTCUSDT"] == pytest.approx(-1/3)


def test_rare_ignition_gate_distinguishes_missing_evidence_and_represented_tails():
    controller = RareConvictionAltsController()
    args = dict(provenance=_prov(), instrument_id="wallex:SOLUSDT", thesis_id="th-sol-1",
                calibrated_brier_ref="brier:0.18", entry_price=Decimal("150"),
                linear_score=2.0, payoff_given_event_bps=Decimal("450"),
                loss_given_false_pos_bps=Decimal("180"), fee_round_trip_bps=Decimal("32"),
                expires_at_ns=1_800_000_000_000_000_000)
    for change in (
        {"entry_price": Decimal(0)}, {"expires_at_ns": 0}, {"data_valid": False},
        {"within_feature_bounds": False}, {"linear_score": -4.0},
        {"fee_round_trip_bps": Decimal(1000)},
    ):
        assert controller.evaluate_episode(**(args | change)) is None
    ordinary = controller.evaluate_episode(**args)
    unseen = controller.evaluate_episode(**args, regime_represented=False)
    assert ordinary is not None and unseen is not None
    assert unseen.domain_gate_status == DomainGateTier.UNSEEN_MACRO_REGIME
    assert ordinary.barrier_spec.stop_price == Decimal("144")
    assert ordinary.barrier_spec.target_price == Decimal("163.5")
    assert topk_dropout_select((), {"SOLUSDT", "ETHUSDT"}) == ("ETHUSDT", "SOLUSDT")
    with pytest.raises(ValueError, match="10 base features"):
        expand_bellman_interactions([0.0] * 9)
    with pytest.raises(ValueError, match="16 Bellman weights"):
        evaluate_bellman_continuation([0.0] * 10, [0.0] * 15)


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_allocator_preserves_unallocated_cash_when_qualified_streams_are_unavailable(paradigm):
    allocator = MetaAllocator(("one", "two", "three"), max_weight=Fraction(1, 2))
    streams = (SpecialistStreamRecord("one", (0.01,), opportunity_score=0.0),
               SpecialistStreamRecord("two", (-0.01,), opportunity_score=0.0))
    allocator.step_combiner(1, {"one": 0.01, "two": -0.01})
    none = allocator.allocate(streams=streams, qualified_engines={"one"}, available_engines={"two"}, paradigm=paradigm)
    assert none.cash_abstention == 1 and not any(none.weights.values())
    one = allocator.allocate(streams=streams, qualified_engines={"one"}, available_engines={"one"}, paradigm=paradigm)
    assert one.weights == {"one": Fraction(1, 2), "two": Fraction(0), "three": Fraction(0)}
    assert one.cash_abstention == Fraction(1, 2)
    both = allocator.allocate(streams=streams, qualified_engines={"one", "two"}, available_engines={"one", "two"}, paradigm=paradigm)
    assert both.weights["one"] == both.weights["two"] == Fraction(1, 2)
    assert both.cash_abstention == 0 and both.weights["three"] == 0


@pytest.mark.parametrize("changes", [{"engine_id": ""}, {"oos_returns": (float("nan"),)}, {"opportunity_score": -1}, {"view_confidence": 2}])
def test_allocator_rejects_invalid_oos_streams(changes):
    with pytest.raises(ValueError):
        SpecialistStreamRecord(**({"engine_id": "one", "oos_returns": (0.01,)} | changes))


def test_allocator_rejects_unknown_stream_and_can_leave_all_capital_unallocated():
    allocator = MetaAllocator(("one",))
    with pytest.raises(ValueError, match="unknown specialist engine"):
        allocator.allocate(streams=(SpecialistStreamRecord("two", (0.1,)),),
                           qualified_engines={"two"}, available_engines={"two"})
    empty = allocator.allocate(streams=(), qualified_engines={"one"}, available_engines={"one"})
    assert empty.cash_abstention == 1 and empty.shrunk_covariance == ()


def test_macro_joint_factor_fit_recovers_correlated_exposures():
    signals = [[0.02 if i & (1 << bit) else -0.02 for i in range(32)] for bit in range(4)]
    market = signals[0]
    fx = [0.8 * a + 0.6 * b for a, b in zip(market, signals[1])]
    liquidity = [0.3 * a + 0.7 * c for a, c in zip(market, signals[2])]
    metals = [0.5 * b + 0.5 * d for b, d in zip(signals[1], signals[3])]
    betas = (0.7, -0.4, 1.2, 0.3)
    asset = [0.001 + sum(beta * value for beta, value in zip(betas, row))
             for row in zip(market, fx, liquidity, metals)]
    result = estimate_four_factor_loadings(asset, market, fx, liquidity, metals, instrument_id="test:asset")
    assert (result.beta_market, result.beta_fx_tmn, result.beta_liquidity, result.beta_metals) == pytest.approx(
        betas, abs=1e-4)
    assert result.idio_var == 1e-6


def test_macro_collinear_factors_do_not_double_count_one_return_exposure():
    market = [0.05, -0.05] * 16
    constant = [0.01] * len(market)
    result = estimate_four_factor_loadings([0.8 * value for value in market], market, market,
                                           constant, constant, instrument_id="test:asset")
    assert (result.beta_market, result.beta_fx_tmn) == pytest.approx((0.4, 0.4), abs=1e-5)
    assert result.beta_liquidity == result.beta_metals == 0.0
    assert result.idio_var == 1e-6


@pytest.mark.parametrize("length", [5, 16])
def test_macro_factor_fit_refuses_unmatched_return_panel(length):
    panel = [0.01, -0.01] * length
    with pytest.raises(ValueError, match="aligned"):
        estimate_four_factor_loadings(panel, panel, panel[:-1], panel, panel, instrument_id="test:asset")


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("length", [4, 16])
def test_macro_factor_fit_refuses_nonfinite_returns_even_for_prior(invalid, length):
    panel = [0.01] * length
    with pytest.raises(ValueError, match="finite"):
        estimate_four_factor_loadings(panel, [*panel[:-1], invalid], panel, panel, panel,
                                     instrument_id="test:asset")


def test_macro_factor_fit_retains_bounded_exposures_and_short_sample_prior():
    short = [0.01] * 5
    prior = estimate_four_factor_loadings(short, short, short, short, short, instrument_id="test:asset")
    assert (prior.beta_market, prior.beta_fx_tmn, prior.beta_liquidity, prior.beta_metals,
            prior.idio_var, prior.beta_se) == (1.0, 0.0, 0.0, 0.0, 0.04, 0.50)
    market = [0.05, -0.05] * 16
    constant = [0.0] * len(market)
    bounded = estimate_four_factor_loadings([5 * value for value in market], market, constant,
                                            constant, constant, instrument_id="test:asset")
    assert bounded.beta_market == 3.0
    assert bounded.idio_var == pytest.approx(0.01 * len(market) / (len(market) - 1))


def test_macro_factor_fit_does_not_invent_exposures_from_constant_roundoff():
    constant = [0.03] * 11
    zero = [0.0] * len(constant)
    result = estimate_four_factor_loadings(constant, constant, zero, zero, zero, instrument_id="test:asset")
    assert (result.beta_market, result.beta_fx_tmn, result.beta_liquidity, result.beta_metals) == (0.0, 0.0, 0.0, 0.0)
    assert result.idio_var == 1e-6
