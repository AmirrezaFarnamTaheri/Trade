"""Build replay target models from pinned, availability-timed research and market rows."""

from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from math import fsum, isfinite, prod
from statistics import median, stdev

from ...domain.forecasts.decision_frame import _check_sha256
from ...domain.strategy import digest
from ...domain.target_portfolio import (
    HistoricalTargetReturn,
    NormalizedTargetProblem,
    bootstrap_target_scenarios,
    conditioned_target_covariance_root,
)
from .reference_target_schedule import ReferenceTargetVintage

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _time(at):
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("target source clocks must be timezone aware")
    return at.astimezone(UTC)


def _ns(at):
    delta = _time(at) - _EPOCH
    return ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 1000


def _vector(values, size):
    result = tuple(values)
    if len(result) != size or any(type(value) not in (int, float) or not isfinite(value) for value in result):
        raise ValueError("target source vectors must be finite and aligned to the pinned universe")
    return result


@dataclass(frozen=True, slots=True)
class ReferenceGrossForecast:
    instrument_ids: tuple[str, ...]
    effective_at: datetime
    available_at: datetime
    horizon_periods: int
    gross_returns: tuple[float, ...]
    uncertainty_root: tuple[tuple[float, ...], ...]
    research_sha256: str
    valid_until: datetime | None = None

    def __post_init__(self):
        _check_sha256(self.research_sha256)
        if type(self.horizon_periods) is not int or self.horizon_periods <= 0:
            raise ValueError("forecast horizon must be a positive number of periods")
        instruments = tuple(self.instrument_ids)
        object.__setattr__(self, "instrument_ids", instruments)
        object.__setattr__(self, "effective_at", _time(self.effective_at))
        object.__setattr__(self, "available_at", _time(self.available_at))
        if self.valid_until is not None:
            object.__setattr__(self, "valid_until", _time(self.valid_until))
            if self.valid_until <= max(self.effective_at, self.available_at):
                raise ValueError("forecast validity must extend beyond both input clocks")
        object.__setattr__(self, "gross_returns", _vector(self.gross_returns, len(instruments)))
        object.__setattr__(self, "uncertainty_root", tuple(_vector(row, len(instruments)) for row in self.uncertainty_root))


@dataclass(frozen=True, slots=True)
class ReferenceMarketReturn:
    instrument_ids: tuple[str, ...]
    period_end: datetime
    available_at: datetime
    simple_returns: tuple[float, ...]
    traded_quote_volumes: tuple[float, ...]
    market_sha256: str

    def __post_init__(self):
        _check_sha256(self.market_sha256)
        instruments = tuple(self.instrument_ids)
        object.__setattr__(self, "instrument_ids", instruments)
        object.__setattr__(self, "period_end", _time(self.period_end))
        object.__setattr__(self, "available_at", _time(self.available_at))
        returns = _vector(self.simple_returns, len(instruments))
        volumes = _vector(self.traded_quote_volumes, len(instruments))
        if not returns or min(returns) < -1 or min(volumes) < 0 or self.period_end > self.available_at:
            raise ValueError("invalid target return, volume, or availability clock")
        object.__setattr__(self, "simple_returns", returns)
        object.__setattr__(self, "traded_quote_volumes", volumes)


@dataclass(frozen=True, slots=True)
class ReferenceTargetInputs:
    template: NormalizedTargetProblem
    forecasts: tuple[ReferenceGrossForecast, ...]
    markets: tuple[ReferenceMarketReturn, ...]
    period: timedelta
    horizon_periods: int
    history_periods: int
    scenario_count: int
    mean_block_length: float
    seed: int
    eigen_floor_ratio: float

    def __post_init__(self):
        if not isinstance(self.template, NormalizedTargetProblem):
            raise ValueError("target inputs require a normalized policy template")
        if (not isinstance(self.period, timedelta) or self.period <= timedelta(0) or type(self.seed) is not int
                or any(type(n) is not int or n <= 0 for n in (self.horizon_periods, self.history_periods, self.scenario_count))
                or self.history_periods < self.horizon_periods + 2
                or not isfinite(self.mean_block_length) or self.mean_block_length < 1
                or not 0 < self.eigen_floor_ratio <= 1):
            raise ValueError("invalid target history or bootstrap configuration")
        instruments = tuple(asset.instrument_id for asset in self.template.assets)
        forecasts = tuple(self.forecasts)
        markets = tuple(self.markets)
        if not all(isinstance(row, ReferenceGrossForecast) for row in forecasts) or not all(
                isinstance(row, ReferenceMarketReturn) for row in markets):
            raise ValueError("target inputs require typed forecasts and market returns")
        if any(row.instrument_ids != instruments for row in (*forecasts, *markets)):
            raise ValueError("target sources must share the exact instrument order")
        if any(row.horizon_periods != self.horizon_periods for row in forecasts):
            raise ValueError("forecast horizon must match the target model horizon")
        object.__setattr__(self, "forecasts", _ordered(forecasts, "effective_at"))
        object.__setattr__(self, "markets", _ordered(markets, "period_end"))

    def select(self, at):
        at = _time(at)
        forecast = next((row for row in self.forecasts if max(row.effective_at, row.available_at) <= at), None)
        history = self._history(at)
        if forecast is None or (forecast.valid_until is not None and forecast.valid_until <= at) or len(history) < self.history_periods:
            return None
        horizon_returns, volumes = self._horizon_inputs(history)
        if min(volumes) <= 0:
            return None
        scenarios = bootstrap_target_scenarios(
            tuple(HistoricalTargetReturn(_ns(row.period_end), _ns(row.available_at), row.simple_returns) for row in history),
            _ns(at), period_ns=_ns(_EPOCH + self.period), horizon_periods=self.horizon_periods,
            count=self.scenario_count, mean_block_length=self.mean_block_length, seed=self.seed,
        )
        assets = tuple(replace(asset, expected_return=forecast.gross_returns[i], volume_quote=volumes[i],
                               horizon_volatility=stdev(row[i] for row in horizon_returns))
                       for i, asset in enumerate(self.template.assets))
        model = replace(self.template, assets=assets, forecast_covariance_root=forecast.uncertainty_root,
                        covariance_root=conditioned_target_covariance_root(horizon_returns, self.eigen_floor_ratio),
                        scenarios=scenarios.scenarios)
        forecast_evidence = asdict(forecast)
        if forecast.valid_until is None:
            forecast_evidence.pop("valid_until")
        pin = digest({"forecast": forecast_evidence, "market": [asdict(row) for row in history],
                      "scenario_history_sha256": scenarios.source_sha256, "period_ns": scenarios.period_ns,
                      "horizon_periods": self.horizon_periods, "scenario_count": self.scenario_count,
                      "mean_block_length": self.mean_block_length, "seed": self.seed, "eigen_floor_ratio": self.eigen_floor_ratio})
        available = max(forecast.available_at, *(row.available_at for row in history))
        return ReferenceTargetVintage(at, available, model, input_sha256=pin)

    def _history(self, at):
        resolved = {}
        for row in self.markets:
            if row.available_at <= at:
                resolved.setdefault(row.period_end, row)
        ends = sorted(resolved, reverse=True)
        if not ends:
            return ()
        history = []
        for i, end in enumerate(ends[:self.history_periods]):
            if end != ends[0] - i * self.period:
                break
            history.append(resolved[end])
        return tuple(reversed(history))

    def _horizon_inputs(self, history):
        width = len(self.template.assets)
        horizon = self.horizon_periods
        windows = [history[i:i + horizon] for i in range(len(history) - horizon + 1)]
        returns = tuple(tuple(prod(1 + row.simple_returns[j] for row in window) - 1 for j in range(width))
                        for window in windows)
        volumes = tuple(median(fsum(row.traded_quote_volumes[j] for row in window) for window in windows)
                        for j in range(width))
        return returns, volumes


def _ordered(rows, effective_field):
    def key(row):
        return getattr(row, effective_field), row.available_at

    if len({key(row) for row in rows}) != len(rows):
        raise ValueError("target sources require a unique receipt per pair of clocks")
    return tuple(sorted(rows, key=key, reverse=True))
