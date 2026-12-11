"""Runnable explicit synthetic price example with a pinned real retained venue study."""

import csv
import io
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from ..domain.model import iso
from .local_data_files import canonical, read_pinned, safe_path

# Only this retained aggregate is used by the demonstration. It is not a current
# feed, and its discounted all-in cost and savings fields are never consumed.
EXAMPLE_STUDY_SHA256 = "c8b3b547b48aba4538bd9d6ff0ce8037859aca0d3531e04e6e878c99a8f5a438"


def _write(path, raw):
    pin = sha256(raw).hexdigest()
    if path.exists() or path.is_symlink():
        read_pinned(path, pin)
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return pin


def _prices(symbol):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["start", "open", "high", "low", "close", "volume"])
    origin = datetime(2026, 11, 30, tzinfo=UTC)
    base = 60000 if symbol == "BTCUSDT" else 2000
    for index in range(30):
        close = base * (1000 + index * 2 + index % 4) * 1000
        prices = [f"{amount // 1_000_000}.{amount % 1_000_000:06d}" for amount in (
            close, close * 1001 // 1000, close * 999 // 1000, close)]
        writer.writerow([iso(origin + timedelta(hours=index)), *prices, "10" if symbol == "BTCUSDT" else "100"])
    return stream.getvalue().encode("ascii")


def create_local_data_example(directory, *, study_path):
    """Write 30 hourly synthetic bars per asset and a fully explicit request."""
    root = safe_path(directory, directory=True, create=True)
    study, _ = read_pinned(study_path, EXAMPLE_STUDY_SHA256)
    datasets, scenarios = [], []
    for symbol in ("BTCUSDT", "ETHUSDT"):
        path = root / ("synthetic-" + symbol.lower() + ".csv")
        source_pin = _write(path, _prices(symbol))
        datasets.append({"path": str(path), "sha256": source_pin, "format": "OHLCV_CSV_V1", "source_venue": "synthetic",
                         "symbol": symbol, "base": symbol[:-4], "quote": "USDT", "source_price_unit": "USDT",
                         "volume_unit": "BASE", "period_seconds": 3600,
                         "columns": {key: key for key in ("start", "open", "high", "low", "close", "volume")}
                         | {"received_at": None, "available_at": None},
                         "time_format": "ISO8601", "availability": {"mode": "MODELED_PERIOD_END", "lag_seconds": 0}})
        scenarios.append({"scenario_id": "wallex-" + symbol, "venue": "wallex", "symbol": symbol,
                          "spread_multiplier": "1.5", "depth_multiplier": "0.5", "participation_rate": "0.25",
                          "max_order_quote": "100", "max_price_age_seconds": 60, "volume_cap": "COMPLETED_BAR_PROXY",
                          "fee": {"maker_rate": "0.0010", "taker_rate": "0.0013", "known_at": "2026-11-29T00:00:00Z",
                                  "basis": "DECLARED_SCENARIO"},
                          "specification": {"price_decimals": 6, "qty_decimals": 8, "min_qty": "0.00000001",
                                            "min_notional": "1", "known_at": "2026-11-29T00:00:00Z", "basis": "DECLARED_SCENARIO"}})
    request = {"schema": "tradinggym-local-data-adaptation/1", "datasets": datasets,
               "study": {"path": str(study), "sha256": EXAMPLE_STUDY_SHA256, "format": "VENUE_EXECUTION_COST_JSON",
                         "known_at": "2026-11-28T12:00:00Z"}, "scenarios": scenarios,
               "synthetic_quotes": True, "calibration_application": "CAUSAL_FROM_KNOWN_AT", "purpose": "PAPER_EXECUTION_SCENARIO"}
    path = root / "adaptation-request.json"
    request_pin = _write(path, canonical(request))
    _write(root / "README.md", b"# Synthetic local adaptation example\n\n"
           b"All BTC and ETH prices and volumes here are invented deterministic demonstration inputs. "
           b"Their period-end availability, fee and lot terms are explicit scenario assumptions. "
           b"Only the pinned November 24 venue spread/depth aggregate is retained study evidence; "
           b"it supplies neither measured fills nor a current market or account fee.\n")
    return {"request": request, "request_path": str(path), "request_sha256": request_pin,
            "synthetic_price_series": True, "retained_study_sha256": EXAMPLE_STUDY_SHA256}
