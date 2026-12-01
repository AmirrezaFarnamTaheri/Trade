from dataclasses import replace
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction

import pytest

from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    QuoteFloor,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from gym.domain.forecasts.decision_frame import (
    DecisionFrame,
    DecisionFrameHeader,
    ScopeKey,
    ScopeVersion,
    StateComponentRef,
    scope_component_ref,
)
from gym.domain.instruments.quanta import AssetScaleSpec, allocate_quanta
from gym.domain.meta_combiner import DecayedShrinkageCombiner
from gym.services.trading.reproducibility import compute_reproducibility_manifest


def test_canonical_quanta_ignore_ambient_decimal_precision():
    scale = AssetScaleSpec("USDT", 6)
    value = -(2**127)
    with localcontext() as context:
        context.prec = 3
        assert scale.decode(scale.encode(value)) == value
        assert scale.encode(0) == "0"
        for text in ["-0", "1.0", "01", "+1", "1e0", "NaN", "Infinity", "0.0000001"]:
            with pytest.raises(ValueError):
                scale.decode(text)
    irr, tmn = AssetScaleSpec("IRR", 0), AssetScaleSpec("TMN", 0)
    assert tmn.convert(37, irr) == 370
    with pytest.raises(ValueError, match="whole asset quantum"):
        irr.convert(371, tmn)
    assert allocate_quanta(-2, {(5, "c"): 1, (5, "a"): 1, (5, "b"): 1}) == {
        (5, "a"): -1, (5, "b"): -1, (5, "c"): 0,
    }


def test_frame_hashes_immutable_scopes_and_ignores_unrelated_changes_on_revalidation():
    key = ScopeKey("wallex", "paper", "USDT")
    unrelated = ScopeKey("nobitex", "paper", "USDT")
    state = ScopeVersion(1, 2, 3, "a" * 64)
    version = StateComponentRef(0, "0" * 64)
    scopes = {key: state, unrelated: state}
    header = DecisionFrameHeader("shadow", "L2_DEPTH", 15, 30, *([version] * 8),
                                 scope_component_ref(1, scopes))
    frame = DecisionFrame(header, scopes)
    scopes[unrelated] = replace(state, ledger_seq=2)
    assert frame.scopes[unrelated] == state
    assert frame.scopes_match((key,), scopes)
    assert not frame.scopes_match((key, unrelated), scopes)
    with pytest.raises(ValueError, match="scope state digest"):
        DecisionFrame(header, scopes)
    assert DecisionFrame(replace(header, feature_artifacts_ref=replace(version, version=2)),
                         frame.scopes).frame_id != frame.frame_id


def request(**changes):
    rules = VenueInstrumentRules(
        "wallex", "wallex:BTCUSDT", "BTC", "USDT", 3, 2, 5, D(".05"),
        5, None, D("1"), None, None, None, "quote", None, None, D("-.0002"),
        D(".0016"), True, 3,
    )
    book = FeasibilityBook(((D("99"), D("2")),),
                           ((D("100"), D("1")), (D("100.1"), D("10"))), 4)
    return replace(OrderFeasibilityRequest(
        rules, "paper", OrderSide.BUY, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
        D("100.049"), D("2"), book, 20, {("wallex", "paper", "USDT"): 10000},
    ), **changes)


def test_feasibility_lot_depth_and_exact_partial_fee_bounds():
    with localcontext() as context:
        context.prec = 2
        result = evaluate_order_feasibility(request())
    assert result.tick_valid_price == D("100")
    assert result.executable_qty == D(".995")
    assert result.reservations[0].principal_quanta == 9950
    assert result.reservations[0].worst_fee_quanta == 18
    assert result.total_quote_spend_bound == D("99.68")
    assert evaluate_order_feasibility(request(limit_price=D("99.999"))).rejection_code == (
        "UNCROSSABLE_WITHIN_LIMIT_BOUND"
    )
    assert evaluate_order_feasibility(request(max_book_age_ms=3)).rejection_code == "STALE_BOOK"
    with pytest.raises(ValueError, match="quote asset mismatch"):
        evaluate_order_feasibility(request(owner_floor=QuoteFloor("TMN", D(5))))


def test_post_only_rebate_and_third_asset_fee_are_never_spendable_cash():
    base = request()
    maker = replace(base, price_intent=PriceIntentMode.PASSIVE_POST_ONLY, limit_price=D(99))
    result = evaluate_order_feasibility(maker)
    assert result.liquidity_assumption == "GUARANTEED_MAKER_POST_ONLY"
    assert result.reservations[0].worst_fee_quanta == 0
    assert evaluate_order_feasibility(replace(maker, limit_price=D(100))).rejection_code == "POST_ONLY_NOT_GUARANTEED"
    third = replace(base, rules=replace(base.rules, fee_mode="third_asset", third_fee_asset="BNB",
                                       third_fee_exponent=3), third_fee_quote_per_unit=D(20))
    assert evaluate_order_feasibility(third).rejection_code == "INSUFFICIENT_THIRD_FEE_ASSET"
    funded = replace(third, available_balances={**third.available_balances, ("wallex", "paper", "BNB"): 10})
    assert evaluate_order_feasibility(funded).reservations[1].worst_fee_quanta == 10


def test_combiner_decays_stale_edge_and_keeps_unavailable_share_in_cash():
    combiner = DecayedShrinkageCombiner(("a", "b", "c"), half_life=2,
                                      min_weight=Fraction(1, 10), max_weight=Fraction(1, 2))
    combiner.update(1, {"a": 0.1, "b": -0.1})
    full, cash = combiner.weights(qualified={"a", "b"}, available={"a", "b", "c"})
    assert Fraction(1, 10) <= full["b"] < full["a"] <= Fraction(1, 2)
    assert full["c"] == 0 and cash > 0
    partial, held = combiner.weights(qualified={"a", "b"}, available={"b"})
    assert partial["b"] == full["b"]
    assert held == cash + full["a"]
    assert sum(partial.values()) + held == 1
    combiner.update(21, {})
    aged, _ = combiner.weights(qualified={"a", "b"}, available={"a", "b"})
    assert 0 < aged["a"] - aged["b"] < full["a"] - full["b"]
    with pytest.raises(ValueError, match="advance"):
        combiner.update(21, {"a": 0.1})


def test_manifest_covers_nested_imports_but_excludes_unrelated_sources(tmp_path):
    root = tmp_path / "demo"
    nested = root / "nested"
    nested.mkdir(parents=True)
    (root / "__init__.py").touch()
    (nested / "__init__.py").touch()
    (root / "start.py").write_text("from .nested import core\n", "utf-8")
    source = nested / "core.py"
    source.write_text("from .. import start\n", "utf-8")
    (root / "unused.py").touch()
    lock = tmp_path / "uv.lock"
    lock.write_text("first", "utf-8")
    expected = compute_reproducibility_manifest(root, ("demo.start",), lockfile=lock)
    assert set(expected["source_sha256"]) == {"__init__.py", "start.py", "nested/__init__.py", "nested/core.py"}
    source.write_text("from .. import start\nX = 2\n", "utf-8")
    changed = compute_reproducibility_manifest(root, ("demo.start",), lockfile=lock)
    assert expected["manifest_sha256"] != changed["manifest_sha256"]
    assert expected["uv_lock_sha256"] == changed["uv_lock_sha256"]
