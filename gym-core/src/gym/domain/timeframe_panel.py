"""Pure multi-timeframe bar types and UTC-aligned resampling rules (no I/O)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .model import parse_ts


@dataclass(frozen=True)
class BarPoint:
    symbol: str
    ts_start: datetime
    ts_avail: datetime                # bar closing time when bar becomes causally observable
    open: float
    high: float
    low: float
    close: float
    volume: float
    bar_source: str                   # "NATIVE_1D" | "NATIVE_1H" | "RESAMPLED_1H" | "RESAMPLED_1M"
    clock_complete: bool
    nonzero_volume_fraction: float
    last_trade_age_bars: int
    entry_eligible: bool
    mark_status: str                  # "FRESH" | "STALE_MARK"


def resolution_timedelta(resolution: str) -> timedelta:
    mapping = {"1min": timedelta(minutes=1), "1h": timedelta(hours=1), "1d": timedelta(days=1)}
    if resolution not in mapping:
        raise ValueError(f"unsupported native resolution: {resolution!r}")
    return mapping[resolution]


def complete_bucket_clock(bars: list[BarPoint], start: datetime, count: int, step: timedelta) -> bool:
    """Require every distinct expected child clock and its causal closed state."""
    end = start + count * step
    return (len(bars) == count
            and {bar.ts_start for bar in bars} == {start + i * step for i in range(count)}
            and len({bar.symbol for bar in bars}) == 1
            and all(bar.clock_complete and bar.ts_start + step <= bar.ts_avail <= end for bar in bars))


def build_bar_points_from_rows(
    symbol: str,
    resolution: str,
    raw_rows: list[tuple],
) -> list[BarPoint]:
    """Convert chronologically ordered (t, o, h, l, c, v) tuples into BarPoint records."""
    delta = resolution_timedelta(resolution)
    source = f"NATIVE_{resolution.upper()}"
    out: list[BarPoint] = []
    stale_age = 0
    for ts_s, o, h, lo, c, v in raw_rows:
        if None in (o, h, lo, c):
            continue
        fo, fh, fl, fc = float(o), float(h), float(lo), float(c)
        fv = float(v) if v is not None else 0.0
        if fo <= 0 or fh <= 0 or fl <= 0 or fc <= 0:
            continue
        t_start = parse_ts(ts_s)
        has_trade = fv > 0.0
        stale_age = 0 if has_trade else stale_age + 1
        out.append(
            BarPoint(
                symbol=symbol,
                ts_start=t_start,
                ts_avail=t_start + delta,
                open=fo,
                high=fh,
                low=fl,
                close=fc,
                volume=fv,
                bar_source=source,
                clock_complete=True,
                nonzero_volume_fraction=1.0 if has_trade else 0.0,
                last_trade_age_bars=stale_age,
                entry_eligible=has_trade,
                mark_status="FRESH" if has_trade else "STALE_MARK",
            )
        )
    return out


def resample_hourly_to_bucket(
    hourly_bars: list[BarPoint],
    hours: int,
    *,
    offset_hours: int = 0,
) -> list[BarPoint]:
    """Lossless UTC-aligned resampling of hourly bars into 2h/3h/4h/6h/12h/24h buckets with strict completeness."""
    if hours not in (2, 3, 4, 6, 12, 24):
        raise ValueError("hours must be one of (2, 3, 4, 6, 12, 24)")
    if not (0 <= offset_hours < hours):
        raise ValueError("offset_hours must satisfy 0 <= offset_hours < hours")
    if not hourly_bars:
        return []

    buckets: dict[datetime, list[BarPoint]] = {}
    for bar in sorted(hourly_bars, key=lambda b: b.ts_start):
        epoch_h = int(bar.ts_start.timestamp() // 3600)
        shifted = ((epoch_h - offset_hours) // hours) * hours + offset_hours
        b_start = datetime.fromtimestamp(shifted * 3600, tz=bar.ts_start.tzinfo)
        buckets.setdefault(b_start, []).append(bar)

    out: list[BarPoint] = []
    stale_age = 0
    for b_start in sorted(buckets):
        sub = buckets[b_start]
        complete = complete_bucket_clock(sub, b_start, hours, timedelta(hours=1))
        nz = sum(1 for x in sub if x.volume > 0)
        nz_frac = nz / len(sub)
        vol = sum(x.volume for x in sub)
        has_trade = vol > 0.0
        stale_age = 0 if has_trade else stale_age + 1
        out.append(
            BarPoint(
                symbol=sub[0].symbol,
                ts_start=b_start,
                ts_avail=b_start + timedelta(hours=hours),
                open=sub[0].open,
                high=max(x.high for x in sub),
                low=min(x.low for x in sub),
                close=sub[-1].close,
                volume=vol,
                bar_source="RESAMPLED_1H",
                clock_complete=complete,
                nonzero_volume_fraction=nz_frac,
                last_trade_age_bars=stale_age,
                entry_eligible=(complete and has_trade and nz_frac >= 0.5),
                mark_status="FRESH" if has_trade else "STALE_MARK",
            )
        )
    return out


def resample_1min_to_minutes(
    minute_bars: list[BarPoint],
    minutes: int,
    *,
    offset_minutes: int = 0,
) -> list[BarPoint]:
    """Lossless UTC-aligned resampling of 1min bars into 5m/15m/30m buckets with completeness tracking."""
    if minutes not in (5, 15, 30):
        raise ValueError("minutes must be one of (5, 15, 30)")
    if not (0 <= offset_minutes < minutes):
        raise ValueError("offset_minutes must satisfy 0 <= offset_minutes < minutes")
    if not minute_bars:
        return []

    step_s = minutes * 60
    off_s = offset_minutes * 60
    buckets: dict[datetime, list[BarPoint]] = {}
    for bar in sorted(minute_bars, key=lambda b: b.ts_start):
        ep = int(bar.ts_start.timestamp())
        shifted = ((ep - off_s) // step_s) * step_s + off_s
        b_start = datetime.fromtimestamp(shifted, tz=bar.ts_start.tzinfo)
        buckets.setdefault(b_start, []).append(bar)

    out: list[BarPoint] = []
    stale_age = 0
    for b_start in sorted(buckets):
        sub = buckets[b_start]
        complete = complete_bucket_clock(sub, b_start, minutes, timedelta(minutes=1))
        nz = sum(1 for x in sub if x.volume > 0)
        nz_frac = nz / len(sub)
        vol = sum(x.volume for x in sub)
        has_trade = vol > 0.0
        stale_age = 0 if has_trade else stale_age + 1
        out.append(
            BarPoint(
                symbol=sub[0].symbol,
                ts_start=b_start,
                ts_avail=b_start + timedelta(minutes=minutes),
                open=sub[0].open,
                high=max(x.high for x in sub),
                low=min(x.low for x in sub),
                close=sub[-1].close,
                volume=vol,
                bar_source="RESAMPLED_1M",
                clock_complete=complete,
                nonzero_volume_fraction=nz_frac,
                last_trade_age_bars=stale_age,
                entry_eligible=(complete and has_trade and nz_frac >= 0.3),
                mark_status="FRESH" if has_trade else "STALE_MARK",
            )
        )
    return out
