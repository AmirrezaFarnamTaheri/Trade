"""Produce historical gross S1+S5 forecasts from decision-time candle vintages."""

import json
from contextlib import closing
from dataclasses import asdict, replace
from datetime import UTC, timedelta
from hashlib import sha256
from math import isfinite, sqrt
from pathlib import Path

from ...adapters.candle_reader import (
    open_readonly_market_db,
    readonly_snapshot,
    reference_candle_vintages,
)
from ...domain.covariance_models import s1_s5_gross_return
from ...domain.model import iso, parse_ts
from ...domain.strategy import digest
from ...domain.strategy_sleeves import compute_slow_sleeves
from ...domain.target_portfolio import conditioned_target_covariance_root
from ...domain.timeframe_panel import build_bar_points_from_rows
from .reference_target_inputs import ReferenceGrossForecast

_DAY = timedelta(days=1)
_WARMUP = 128
_HISTORY = 256


def _updates(conn, instruments, start, end):
    for instrument in instruments:
        for row in reference_candle_vintages(conn, instrument, "1d", start - (_HISTORY + 1) * _DAY, end, end):
            opened, known = parse_ts(row[0]), parse_ts(row[1])
            if known >= opened + _DAY and opened == opened.replace(hour=0, minute=0, second=0, microsecond=0):
                yield known, instrument, opened, row


def _forecast(instruments, current, cutoff, horizon_days):
    end = cutoff - _DAY
    previous = end - _DAY
    if not all(end in current[instrument] for instrument in instruments):
        end = previous
    times = []
    for i in range(_HISTORY):
        at = end - i * _DAY
        if not all(at in current[instrument] for instrument in instruments):
            break
        times.append(at)
    if len(times) < _WARMUP:
        return None
    rows = {instrument: [current[instrument][at] for at in reversed(times)] for instrument in instruments}
    symbols = tuple(instrument.removeprefix("wallex:") for instrument in instruments)
    panel = {}
    for symbol, instrument in zip(symbols, instruments, strict=True):
        values = [(row[0], *row[2:]) for row in rows[instrument]]
        bars = build_bar_points_from_rows(symbol, "1d", values)
        if len(bars) != len(times) or not bars[-1].entry_eligible:
            return None
        if any(not all(map(isfinite, (bar.open, bar.high, bar.low, bar.close, bar.volume))) for bar in bars):
            raise ValueError("nonfinite archived forecast candle")
        panel[symbol] = bars
    signals = compute_slow_sleeves(panel, symbols)[end + _DAY]
    expected = tuple(s1_s5_gross_return(signals[symbol], horizon_days, s1=signals[symbol].s1_trend) for symbol in symbols)
    pin = digest({"method": "S1_S5_GROSS_256_DAILY_V1", "cutoff": iso(cutoff), "horizon_days": horizon_days,
                  "instruments": instruments, "candle_vintages": rows})
    return ReferenceGrossForecast(instruments, cutoff, cutoff, horizon_days, expected, (), pin, cutoff + _DAY)


def _close_vector(instruments, current, at):
    rows = tuple(current[instrument].get(at - _DAY) for instrument in instruments)
    if any(row is None for row in rows):
        return None
    prices = tuple(float(row[5]) for row in rows)
    if any(not isfinite(price) or price <= 0 for price in prices):
        raise ValueError("forecast calibration requires positive finite closing prices")
    return prices, digest(rows)


def _fit_uncertainty(forecast, prior, current, samples):
    horizon = forecast.horizon_periods * _DAY
    errors, receipts = [], []
    # Resolve both benchmark closes in the fitting snapshot. Forecasts are
    # fixed at issuance, while benchmark prices can be reported afterward.
    for offset in range(1, samples + 3):
        opened = forecast.effective_at - offset * horizon
        old = prior.get(opened)
        opening_mark = _close_vector(forecast.instrument_ids, current, opened)
        realized = _close_vector(forecast.instrument_ids, current, opened + horizon)
        if old is None or opening_mark is None or realized is None:
            continue
        opening, start_pin = opening_mark
        ending, outcome_pin = realized
        errors.append(tuple(last / first - 1 - predicted
                            for first, last, predicted in zip(opening, ending, old.gross_returns, strict=True)))
        receipts.append((iso(opened), old.research_sha256, start_pin, outcome_pin))
        if len(errors) == samples:
            break
    if len(errors) < samples:
        return None
    scale = sqrt(samples)
    root = tuple(tuple(value / scale for value in row) for row in conditioned_target_covariance_root(errors, .01))
    pin = digest({"forecast": forecast.research_sha256, "estimator": "NONOVERLAPPING_CLOSE_BENCHMARK_ERROR_MEAN_LW_V2",
                  "error_receipts": receipts, "conditioning_floor": .01})
    return replace(forecast, uncertainty_root=root, research_sha256=pin)


def collect_reference_gross_forecasts(db_path, instruments, start, end, horizon_days, *, calibration_samples=None):
    instruments = tuple(instruments)
    if (not instruments or len(set(instruments)) != len(instruments)
            or any(not item.startswith("wallex:") or not item.endswith("USDT") or item == "wallex:USDT" for item in instruments)):
        raise ValueError("reference forecast export requires unique Wallex USDT spot instruments")
    if type(horizon_days) is not int or horizon_days <= 0 or any(at.utcoffset() is None for at in (start, end)):
        raise ValueError("reference forecast export requires a positive horizon and zoned decision cutoffs")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if start > end or any(at != at.replace(hour=0, minute=0, second=0, microsecond=0) for at in (start, end)):
        raise ValueError("reference forecast decision cutoffs must be ordered UTC midnights")
    if calibration_samples is not None and (type(calibration_samples) is not int or calibration_samples < 3):
        raise ValueError("forecast uncertainty requires at least three resolved samples")
    first = start if calibration_samples is None else start - (calibration_samples + 2) * horizon_days * _DAY
    with closing(open_readonly_market_db(Path(db_path))) as conn, readonly_snapshot(conn):
        updates = sorted(_updates(conn, instruments, first, end))
    current = {instrument: {} for instrument in instruments}
    prior = {}
    forecasts = []
    index = 0
    for offset in range((end - first).days + 1):
        cutoff = first + offset * _DAY
        while index < len(updates) and updates[index][0] <= cutoff:
            _, instrument, opened, row = updates[index]
            current[instrument][opened] = row
            index += 1
        forecast = _forecast(instruments, current, cutoff, horizon_days)
        if forecast is None:
            continue
        if calibration_samples is not None:
            prior[cutoff] = forecast
            if cutoff >= start:
                forecast = _fit_uncertainty(forecast, prior, current, calibration_samples)
        if cutoff >= start and forecast is not None:
            forecasts.append(forecast)
    return tuple(forecasts)


def write_reference_research_archive(path, forecasts):
    forecasts = tuple(forecasts)
    if not forecasts or any(not isinstance(row, ReferenceGrossForecast) for row in forecasts):
        raise ValueError("research archive requires typed gross forecast receipts")
    body = {"schema": "REFERENCE_TARGET_RESEARCH_V1", "rows": [
        {**asdict(row), "effective_at": iso(row.effective_at), "available_at": iso(row.available_at),
         "valid_until": iso(row.valid_until)} for row in forecasts
    ]}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("reference research archive exceeds replay byte limit")
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(raw)
    return {"file": path.name, "sha256": sha256(raw).hexdigest()}
