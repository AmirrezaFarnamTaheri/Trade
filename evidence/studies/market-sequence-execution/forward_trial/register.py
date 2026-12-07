"""Freeze the local weekly paper protocol and record Binance feed readiness."""

import argparse
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from binance_bars import SYMBOLS
from gym.domain.strategy import digest as record_digest
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import WEEKLY_MONDAY_UTC
from receipts import digest

from .binance_spot import FEE_RATE, FEE_SOURCE, MarketUnavailable, capture
from .preflight import ARMS, BAND, START_CASH

KIND = "WEEKLY_PAPER_PROTOCOL"


def declaration():
    here = Path(__file__).parent
    sources = {
        "binance_spot.py": here / "binance_spot.py",
        "preflight.py": here / "preflight.py",
        "register.py": here / "register.py",
        "low_turnover.py": here.parent / "low_turnover.py",
        "strategy_features.py": here.parent / "strategy_features.py",
    }
    return {
        "schema": "weekly-paper-protocol/1",
        "venue": "binance_spot",
        "schedule": WEEKLY_MONDAY_UTC,
        "symbols": list(SYMBOLS),
        "arms": list(ARMS),
        "per_asset_start_usdt": str(START_CASH),
        "rebalance_band": str(BAND),
        "paper_fee_rate": FEE_RATE,
        "paper_fee_source": FEE_SOURCE,
        "paper_fee_basis": "published regular spot taker rate, no rebates or discounts",
        "fill_source": "recorded executable venue quotes, compared on the same calendar",
        "minimum_delay_seconds": 300,
        "outcomes": [
            "net_return",
            "marked_drawdown",
            "fees",
            "spread",
            "missed_and_partial_fills",
        ],
        "code_sha256": {name: digest(path) for name, path in sources.items()},
    }


def freeze(root, protocol):
    protocol_id = record_digest(protocol)
    with ExperimentRegistry(root, store="demo") as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        previous = registry.conn.execute(
            """SELECT id, body FROM events WHERE kind = ? AND json_extract(body, '$.store') = ?
               AND json_extract(body, '$.protocol_id') = ?""",
            (KIND, registry.store, protocol_id),
        ).fetchone()
        if previous is not None:
            event = registry.read_record(*previous)
            if event["protocol"] != protocol:
                raise ValueError("Frozen protocol disagrees with its identity")
        else:
            event = registry.append(
                KIND,
                None,
                {
                    "protocol_id": protocol_id,
                    "protocol": protocol,
                    "funded_authority": False,
                },
            )
        registry.conn.commit()
        return event


def readiness(fetch=capture):
    at = datetime.now(UTC).isoformat()
    try:
        observed = asdict(fetch(SYMBOLS))
        observed["server_time"] = observed["server_time"].isoformat()
    except MarketUnavailable as error:
        return {
            "checked_at": at,
            "status": "BLOCKED",
            "endpoint": error.path,
            "reason": error.reason,
            "http_status": error.status,
        }
    except (ValueError, KeyError, TypeError, ArithmeticError, IndexError) as error:
        return {
            "checked_at": at,
            "status": "BLOCKED",
            "reason": "INVALID_MARKET_INPUT",
            "detail": str(error),
        }
    return {"checked_at": at, "status": "PUBLIC_INPUTS_OBSERVED", "capture": observed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry-root",
        type=Path,
        required=True,
        help="Local demo registry directory",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    protocol = declaration()
    event = freeze(args.registry_root, protocol)
    report = {
        "schema": "weekly-paper-registration-readiness/1",
        "protocol_event_id": event["id"],
        "protocol_id": event["protocol_id"],
        "protocol": protocol,
        "registry_store": "demo",
        "forward_scoring_window": None,
        "funded_authority": False,
        "feed": readiness(),
    }
    args.out.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return 2 if report["feed"]["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
