"""The forecast-provider seam in front of the one score-to-expected-return boundary.

B2 of the consolidation plan. `expected_return.py` already single-sources the *number*: a sleeve
score becomes an expected gross horizon return in exactly one place. What was still missing was a
*seam*: a named contract for "who supplies the numbers", so that adding a provider does not tempt a
copy of the pipeline that consumes them.

The contract is deliberately one method wide:

    A provider supplies numbers only. It must not allocate, verify orders, or post accounting.

Everything downstream — sizing a portfolio against the covariance, checking that the resulting
orders are feasible at the venue, booking the fills — stays in the allocation, execution and
accounting modules. A provider that finds itself importing any of them has left its job.

`ReferenceSleeveProvider` is the existing `expected_return` boundary expressed as one registered
provider. It composes `horizon_vol_bps` and `gross_horizon_return` from `expected_return.py` rather
than restating the score scale or the information-coefficient prior, so a further provider is an
addition next to it, not a second copy of it.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Protocol, runtime_checkable

from .expected_return import gross_horizon_return, horizon_vol_bps

#: Provider id of the reference sleeve mapping, the one the library already used.
REFERENCE_PROVIDER_ID = "reference-sleeve-v1"


class ProviderRegistrationError(ValueError):
    """A provider cannot join a registry as asked: no id, or an id already taken."""


class DuplicateProviderError(ProviderRegistrationError):
    """A second provider claimed an id that is already registered."""

    def __init__(self, provider_id: str) -> None:
        self.provider_id = provider_id
        super().__init__(f"a forecast provider is already registered as {provider_id!r}")


class UnknownProviderError(LookupError):
    """A lookup named a provider id that was never registered."""

    def __init__(self, provider_id: str, known: tuple[str, ...] = ()) -> None:
        self.provider_id = provider_id
        self.known = known
        detail = f"; registered: {', '.join(known)}" if known else "; the registry is empty"
        super().__init__(f"no forecast provider registered as {provider_id!r}{detail}")


@runtime_checkable
class ForecastProvider(Protocol):
    """A supplier of expected returns at a decision instant, and nothing else.

    Implementations carry a stable `provider_id` (the registry key and the audit label) and one
    method returning a decimal gross horizon return per symbol. Missing symbols and `None` values
    mean "no forecast", not "a flat zero" — the caller decides what to do with an absent number.

    A provider must not allocate, verify orders, or post accounting. It receives point-in-time
    inputs and returns a plain mapping; it does not know the portfolio, the venue or the ledger.
    """

    provider_id: str

    def expected_returns(
        self, as_of: datetime, symbols: Iterable[str], **inputs: object
    ) -> dict[str, float]:
        """Decimal gross horizon returns for `symbols`, as visible at the `as_of` decision instant."""
        ...


class ProviderRegistry:
    """The one place providers are named, so consumers look them up instead of importing them.

    Duplicates and empty ids are refused at registration, and an unknown id raises
    `UnknownProviderError`, so a typo cannot silently fall back to some other provider's numbers.
    `ids()` is sorted, so listings, audit output and replay manifests are deterministic regardless
    of registration order.
    """

    def __init__(self) -> None:
        self._providers: dict[str, ForecastProvider] = {}

    def register(self, provider: ForecastProvider) -> ProviderRegistry:
        """Register `provider` under its own id, refusing a repeat; returns this registry."""
        provider_id = getattr(provider, "provider_id", None)
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ProviderRegistrationError(
                f"a forecast provider needs a non-empty provider_id, got {provider_id!r}"
            )
        if not callable(getattr(provider, "expected_returns", None)):
            raise ProviderRegistrationError(
                f"forecast provider {provider_id!r} does not implement expected_returns"
            )
        if provider_id in self._providers:
            raise DuplicateProviderError(provider_id)
        self._providers[provider_id] = provider
        return self

    def get(self, provider_id: str) -> ForecastProvider:
        """The provider registered as `provider_id`, exactly as registered."""
        try:
            return self._providers[provider_id]
        except KeyError:
            raise UnknownProviderError(provider_id, self.ids()) from None

    def ids(self) -> tuple[str, ...]:
        """Registered ids, sorted: deterministic listing for replay and audit."""
        return tuple(sorted(self._providers))

    def __contains__(self, provider_id: object) -> bool:
        return provider_id in self._providers

    def __len__(self) -> int:
        return len(self._providers)


class ReferenceSleeveProvider:
    """The existing `expected_return` boundary, expressed as one registered provider.

    It builds the horizon volatility with `horizon_vol_bps` and converts with `gross_horizon_return`,
    so it shares the score scale, the information-coefficient prior and the clamp with every other
    routed site. Nothing is reimplemented here; the inputs are only arranging.

    Per-symbol sleeve values arrive as mappings; a symbol absent from them is a sleeve in warmup
    (`None`), which the boundary excludes rather than treating as flat. A symbol with no volatility
    is omitted from the result rather than defaulted, because a return without a risk scale is not
    a forecast. `as_of` is recorded as provenance: the inputs must already be point-in-time as of it.

    Supply either `horizon_vol_bps_by_symbol`, or `year_vol` together with `horizon_days`.
    """

    provider_id = REFERENCE_PROVIDER_ID

    def expected_returns(
        self,
        as_of: datetime,
        symbols: Iterable[str],
        *,
        s1_trend: Mapping[str, float | None] | None = None,
        s5_defensive_gold: Mapping[str, float | None] | None = None,
        year_vol: Mapping[str, float] | None = None,
        horizon_days: float | None = None,
        horizon_vol_bps_by_symbol: Mapping[str, float] | None = None,
        ic_prior: float | None = None,
    ) -> dict[str, float]:
        if not isinstance(as_of, datetime):
            raise TypeError(f"as_of must be a decision instant, got {as_of!r}")
        if (year_vol is None) == (horizon_vol_bps_by_symbol is None):
            raise ValueError("supply exactly one of year_vol or horizon_vol_bps_by_symbol")
        if year_vol is not None and horizon_days is None:
            raise ValueError("year_vol needs horizon_days to reach the forecast horizon")
        if s1_trend is None:
            s1_trend = {}
        if s5_defensive_gold is None:
            s5_defensive_gold = {}
        returns: dict[str, float] = {}
        for symbol in symbols:
            if horizon_vol_bps_by_symbol is not None:
                symbol_vol_bps = horizon_vol_bps_by_symbol.get(symbol)
            else:
                annualised = year_vol[symbol] if year_vol is not None and symbol in year_vol else None
                symbol_vol_bps = (
                    None if annualised is None or horizon_days is None
                    else horizon_vol_bps(annualised, horizon_days)
                )
            if symbol_vol_bps is None:
                continue
            returns[symbol] = gross_horizon_return(
                s1_trend=s1_trend.get(symbol),
                s5_defensive_gold=s5_defensive_gold.get(symbol),
                horizon_vol_bps=symbol_vol_bps,
                ic_prior=ic_prior,
            )
        return returns


def reference_registry() -> ProviderRegistry:
    """A registry holding just the reference sleeve provider, the starting point for callers."""
    return ProviderRegistry().register(ReferenceSleeveProvider())
