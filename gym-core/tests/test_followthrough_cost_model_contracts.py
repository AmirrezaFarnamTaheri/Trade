"""Independent accepted-domain, serialized-identity and volatility-sizing oracles."""
from datetime import timedelta
from decimal import Decimal as D
from decimal import localcontext

import pytest

from gym.domain.sim import CostModel
from tests.test_impact_cost_models import hourly_profile, impact_profile


@pytest.mark.parametrize("name", ["max_participation", "max_fraction", "vol_target"])
def test_cost_fraction_domains_include_one_and_exclude_zero_or_out_of_range(name):
    assert getattr(CostModel(**{name: D(1)}), name) == 1
    for bad in (D(0), D("-.01"), D("1.01"), D("NaN"), D("Infinity")):
        with pytest.raises(ValueError):
            CostModel(**{name: bad})


@pytest.mark.parametrize("lookback", [5, 500])
def test_cost_lookback_inclusive_supported_boundaries(lookback):
    assert CostModel(vol_lookback=lookback).vol_lookback == lookback


@pytest.mark.parametrize("lookback", [4, 501, 5.0, True])
def test_cost_lookback_is_an_integer_within_the_supported_history_budget(lookback):
    with pytest.raises(ValueError):
        CostModel(vol_lookback=lookback)


def test_maker_fee_includes_zero_but_cannot_consume_the_whole_received_asset():
    assert CostModel(maker_fee_rate=D(0)).maker_fee == 0
    for bad in (D("-.01"), D(1), D("1.5"), D("NaN"), D("Infinity")):
        with pytest.raises(ValueError):
            CostModel(maker_fee_rate=bad)


def test_calibration_provenance_has_a_bounded_plain_record_contract():
    header = len(str({"source": ""}))
    accepted = {"source": "x" * (1024 - header)}
    rejected = {"source": "x" * (1025 - header)}
    assert len(str(accepted)) == 1024 and len(str(rejected)) == 1025
    assert CostModel(calibration=accepted).calibration == accepted
    assert CostModel(calibration={"source": "observed", "independent": False}).calibration["independent"] is False
    for bad in (rejected, [], {"source": 17}, {"source": None}):
        with pytest.raises(ValueError):
            CostModel(calibration=bad)


def _rates(value="0"):
    return {"maker": value, "taker": value}


def test_account_fee_schedule_accepts_exactly_one_thousand_valid_market_rows():
    table = {f"S{index:04}": _rates() for index in range(1000)}
    assert len(CostModel(market_fees=table).market_fees) == 1000
    with pytest.raises(ValueError):
        CostModel(market_fees={**table, "S1000": _rates()})
    for bad in ([], 0):
        with pytest.raises(ValueError):
            CostModel(market_fees=bad)


@pytest.mark.parametrize("symbol", ["AB", "A" * 32])
def test_account_fee_symbols_include_both_length_boundaries(symbol):
    assert CostModel(market_fees={symbol: _rates()}).for_market(symbol).fee_rate == 0


@pytest.mark.parametrize("symbol", ["A", "A" * 33, 17, "BTC-USDT", "آب"])
def test_account_fee_symbols_reject_invalid_types_alphabet_or_length(symbol):
    with pytest.raises(ValueError):
        CostModel(market_fees={symbol: _rates()})


def test_account_fee_values_are_exact_strings_below_one_including_literal_zero():
    zero = CostModel(market_fees={"AB": _rates("0")}).for_market("AB")
    assert zero.fee_rate == zero.maker_fee == 0
    for bad in (0, D(0), "1", "1.5", "-.1", "NaN", "0." + "1" * 63):
        with pytest.raises(ValueError):
            CostModel(market_fees={"AB": _rates(bad)})


def test_opt_in_cost_description_is_an_exact_reconstructable_run_identity():
    profile = {"BTCUSDT": impact_profile()}
    hourly = {"BTCUSDT": hourly_profile()}
    calibration = {"source": "synthetic-test", "independent_order_latency": False}
    model = CostModel(
        fee_rate=D(".003"), maker_fee_rate=D(".002"), latency=timedelta(milliseconds=700),
        max_wait=timedelta(seconds=30), max_participation=D(".4"), walk_depth=True,
        carry_remainder=True, max_fraction=D(".25"), vol_target=D(".05"), vol_lookback=5,
        volatility_model="parkinson-ewma", order_type="limit", calibration=calibration,
        impact_models=profile, hourly_costs=hourly,
        market_fees={"BTCUSDT": {"maker": "0.0007", "taker": "0.0018"}},
    )
    expected = {
        "fee_rate": "0.003", "latency_ms": 700, "max_wait_s": 30.0,
        "fee_assumption": "fee-in-received-asset", "max_participation": "0.4",
        "walk_depth": True, "carry_remainder": True, "max_fraction": "0.25",
        "vol_target": "0.05", "vol_lookback": 5, "volatility_model": "parkinson-ewma",
        "order_type": "limit", "maker_fee_rate": "0.002", "limit_fill_model": "queue-capacity/2",
        "calibration": calibration, "impact_models": profile, "hourly_costs": hourly,
        "market_fees": {"BTCUSDT": {"maker": "0.0007", "taker": "0.0018"}},
    }
    assert model.describe() == expected
    assert CostModel.from_description(expected) == model
    assert CostModel.from_description(expected).describe() == expected
    with pytest.raises(ValueError):
        CostModel.from_description({**expected, "limit_fill_model": "unknown/99"})


def test_close_return_sizing_uses_only_the_requested_trailing_sample_variance():
    # Five returns: +.1,-.1,+.1,-.1,+.1. Mean=.02; squared
    # deviations total=.048; sample variance=.012; .05/sqrt(.012)
    # truncated to six places is .456435.
    closes = [D(x) for x in ("100", "110", "99", "108.9", "98.01", "107.811")]
    model = CostModel(vol_target=D(".05"), vol_lookback=5)
    assert model.size(D(1), closes) == D(".456435")
    assert model.size(D(1), [D(1000), *closes]) == D(".456435")
    assert model.size(D(1), closes[:-1]) == 0
    capped = CostModel(vol_target=D(".05"), vol_lookback=5, max_fraction=D(".25"))
    assert capped.size(D(1), closes) == D(".25")
    assert model.size(D(".1"), closes) == D(".1")


def test_flat_close_returns_preserve_the_existing_close_std_policy_without_dividing_by_zero():
    model = CostModel(vol_target=D(".05"), vol_lookback=5, max_fraction=D(".25"))
    assert model.size(D(".8"), [D(100)] * 6) == D(".25")


def test_close_variance_translation_is_not_assumed_exact_after_decimal_rounding():
    # Accepted Decimal inputs at explicit precision28: each down move is
    # -1e-28; each reciprocal up move rounds to zero. Five returns therefore
    # have sample variance3e-57. Target1e-29 / sqrt(3e-57) floors to.182574.
    # Translating the rounded returns before centering can erase these moves.
    with localcontext() as context:
        context.prec = 28
        below_one = D("0." + "9" * 28)
        closes = [D(1), below_one, D(1), below_one, D(1), below_one]
        model = CostModel(vol_target=D("1e-29"), vol_lookback=5)
        assert model.size(D(1), closes) == D(".182574")
