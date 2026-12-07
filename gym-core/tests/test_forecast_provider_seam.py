"""B2: the provider seam, so adding a forecast provider needs no copy of the pipeline.

`test_expected_return_boundary.py` proves the score-to-expected-return *number* lives in one place.
This file proves the *seam* around it: a provider is a `provider_id` plus one method returning a
mapping of numbers, it registers and is looked up by id, and the existing boundary plugs into the
same seam as one provider without restating the formula.

The interesting assertion is `test_a_provider_the_test_itself_defines_calls_nothing_downstream`: the
provider below is written entirely in this file and its compiled code objects name nothing at all,
which is the strongest available statement that it contains no allocation, order-verification or
accounting call.
"""

import inspect
import math
from types import CodeType

import pytest

from gym.domain.convex_optimizer import forecast_to_expected_return_bps
from gym.domain.forecasts.expected_return import gross_horizon_return, horizon_vol_bps
from gym.domain.forecasts.provider import (
    REFERENCE_PROVIDER_ID,
    DuplicateProviderError,
    ForecastProvider,
    ProviderRegistrationError,
    ProviderRegistry,
    ReferenceSleeveProvider,
    UnknownProviderError,
    reference_registry,
)
from tests.support import START

VOL = 0.6
HORIZON_DAYS = 20.0

#: Downstream machinery a provider must never reach for. Allocation sizes a portfolio against the
#: covariance, order verification checks feasibility at the venue, accounting books the result.
FORBIDDEN_IN_A_PROVIDER = (
    "allocat", "target_weight", "convex_optimiz", "portfolio_policy", "rebalance", "hrp",
    "verify", "feasib", "instrumentmaster", "venue", "order",
    "ledger", "account", "journal", "post_", "book_", "fill", "settle",
)


class ScriptedScoreProvider:
    """A provider written entirely in this test: one fixed score per symbol, nothing else."""

    provider_id = "test/scripted"

    def expected_returns(self, as_of, symbols, **inputs):
        return {symbol: 0.25 for symbol in symbols}


def recorded_reference(s1, s5, annualised_vol, horizon_days):
    """The expression the old call sites carried before B2, kept as the recorded old output."""
    parts = [value for value in (s1, s5) if value is not None]
    raw = sum(parts) / len(parts) if parts else 0.0
    return forecast_to_expected_return_bps(
        raw * 20.0, ic_prior=0.08,
        horizon_vol_bps=annualised_vol * math.sqrt(horizon_days) * 10000.0,
    ) / 10000.0


def code_objects(code):
    """`code` and every code object nested inside it, so a comprehension cannot hide a call."""
    yield code
    for const in code.co_consts:
        if isinstance(const, CodeType):
            yield from code_objects(const)


def test_a_provider_the_test_itself_defines_conforms_registers_and_is_retrievable():
    provider = ScriptedScoreProvider()
    assert isinstance(provider, ForecastProvider), "one id plus one mapping method is the whole contract"

    registry = ProviderRegistry()
    assert registry.register(provider) is registry, "registration is a registry call that chains"
    assert registry.get(ScriptedScoreProvider.provider_id) is provider
    assert ScriptedScoreProvider.provider_id in registry
    assert registry.ids() == (ScriptedScoreProvider.provider_id,)
    assert provider.expected_returns(START, ["BTCUSDT", "ETHUSDT"]) == {"BTCUSDT": 0.25, "ETHUSDT": 0.25}


def test_a_provider_the_test_itself_defines_calls_nothing_downstream():
    """A provider supplies numbers only: proven from the compiled code, not from its docstring."""
    source = inspect.getsource(ScriptedScoreProvider).lower()
    assert [token for token in FORBIDDEN_IN_A_PROVIDER if token in source] == []

    called = [name for code in code_objects(ScriptedScoreProvider.expected_returns.__code__)
              for name in code.co_names]
    assert called == [], "the provider names no global or attribute, so it calls no allocator, verifier or ledger"

    result = ScriptedScoreProvider().expected_returns(START, ["BTCUSDT"])
    assert all(isinstance(value, float) for value in result.values())


def test_the_pipeline_a_provider_must_not_touch_is_present_elsewhere():
    """Guards the test above from passing because the forbidden names never existed."""
    from gym.domain.accounting.double_entry_ledger import AccountingInvariantError
    from gym.domain.convex_optimizer import verify_post_solve_orders
    from gym.domain.portfolio_policy import reference_allocation

    assert callable(reference_allocation) and callable(verify_post_solve_orders)
    assert issubclass(AccountingInvariantError, ValueError)


def test_duplicate_registration_is_refused():
    registry = reference_registry()
    with pytest.raises(DuplicateProviderError) as refused:
        registry.register(ReferenceSleeveProvider())
    assert refused.value.provider_id == REFERENCE_PROVIDER_ID
    assert registry.ids() == (REFERENCE_PROVIDER_ID,), "the first registration still stands"
    assert len(registry) == 1


def test_registration_refuses_an_empty_id_and_a_provider_without_the_method():
    class Nameless:
        provider_id = "  "

        def expected_returns(self, as_of, symbols, **inputs):
            return {}

    class IdOnly:
        provider_id = "test/id-only"

    registry = ProviderRegistry()
    with pytest.raises(ProviderRegistrationError):
        registry.register(Nameless())
    with pytest.raises(ProviderRegistrationError):
        registry.register(IdOnly())
    assert registry.ids() == ()


def test_an_unknown_id_raises_the_named_error_with_the_known_ids():
    registry = reference_registry()
    with pytest.raises(UnknownProviderError) as unknown:
        registry.get("nobody-registered-me")
    assert unknown.value.provider_id == "nobody-registered-me"
    assert unknown.value.known == (REFERENCE_PROVIDER_ID,), "the error can say what is registered"
    assert REFERENCE_PROVIDER_ID in str(unknown.value)
    assert not isinstance(unknown.value, KeyError), "a miss is a named lookuperror, not a bare KeyError"


def test_listing_is_deterministic_regardless_of_registration_order():
    forward, backward = ProviderRegistry(), ProviderRegistry()
    forward.register(ScriptedScoreProvider()).register(ReferenceSleeveProvider())
    backward.register(ReferenceSleeveProvider()).register(ScriptedScoreProvider())
    assert forward.ids() == backward.ids() == (REFERENCE_PROVIDER_ID, "test/scripted")


@pytest.mark.parametrize(("s1", "s5"), [(0.4, 0.2), (None, 0.7), (-0.9, 0.0), (None, None)])
def test_the_reference_adapter_reproduces_the_existing_boundary_exactly(s1, s5):
    adapter = ReferenceSleeveProvider()
    actual = adapter.expected_returns(
        START, ["BTCUSDT"],
        s1_trend={"BTCUSDT": s1}, s5_defensive_gold={"BTCUSDT": s5},
        year_vol={"BTCUSDT": VOL}, horizon_days=HORIZON_DAYS,
    )
    boundary = gross_horizon_return(
        s1_trend=s1, s5_defensive_gold=s5, horizon_vol_bps=horizon_vol_bps(VOL, HORIZON_DAYS)
    )
    assert actual == {"BTCUSDT": boundary}, "the adapter is the boundary, not a second opinion"
    assert actual == {"BTCUSDT": recorded_reference(s1, s5, VOL, HORIZON_DAYS)}


def test_the_adapter_accepts_the_horizon_volatility_directly_and_omits_unpriced_symbols():
    vol_bps = horizon_vol_bps(VOL, HORIZON_DAYS)
    adapter = ReferenceSleeveProvider()
    one = adapter.expected_returns(
        START, ["BTCUSDT", "ETHUSDT"],
        s1_trend={"BTCUSDT": 0.4}, s5_defensive_gold={"BTCUSDT": 0.2},
        horizon_vol_bps_by_symbol={"BTCUSDT": vol_bps},
    )
    assert one == {"BTCUSDT": gross_horizon_return(
        s1_trend=0.4, s5_defensive_gold=0.2, horizon_vol_bps=vol_bps)}
    assert "ETHUSDT" not in one, "no volatility means no forecast, never a defaulted number"


def test_the_adapter_refuses_ambiguous_or_underdetermined_volatility_inputs():
    adapter = ReferenceSleeveProvider()
    with pytest.raises(ValueError):
        adapter.expected_returns(START, ["BTCUSDT"])  # neither vol input
    with pytest.raises(ValueError):
        adapter.expected_returns(START, ["BTCUSDT"], year_vol={"BTCUSDT": VOL},
                                 horizon_vol_bps_by_symbol={"BTCUSDT": 1000.0})
    with pytest.raises(ValueError):
        adapter.expected_returns(START, ["BTCUSDT"], year_vol={"BTCUSDT": VOL})
    with pytest.raises(TypeError):
        adapter.expected_returns("2026-10-29", ["BTCUSDT"], horizon_vol_bps_by_symbol={"BTCUSDT": 1000.0})


def test_a_caller_reaches_the_boundary_through_the_seam_without_importing_the_formula():
    """Whoever holds the registry gets the numbers; only the provider knows where they come from."""
    registry = reference_registry()
    provider = registry.get(REFERENCE_PROVIDER_ID)
    assert isinstance(provider, ForecastProvider)
    numbers = provider.expected_returns(
        START, ["BTCUSDT", "SOLUSDT"],
        s1_trend={"BTCUSDT": 0.4, "SOLUSDT": None}, s5_defensive_gold={"BTCUSDT": 0.2, "SOLUSDT": 0.6},
        year_vol={"BTCUSDT": VOL, "SOLUSDT": VOL}, horizon_days=HORIZON_DAYS,
    )
    assert numbers == {
        "BTCUSDT": recorded_reference(0.4, 0.2, VOL, HORIZON_DAYS),
        "SOLUSDT": recorded_reference(None, 0.6, VOL, HORIZON_DAYS),
    }
