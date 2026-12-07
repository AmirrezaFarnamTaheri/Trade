"""Verify earlier leveraged paper cases and coverage for a matched leverage study."""

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from gym.services.margin import margin_action
from market_tape import SYMBOLS, WINDOWS

CASES = ("4adee6ed84554f5e", "b76fb5b17a0376fe", "8e3c515b0680a65f")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    directory = args.live / "margin"
    records = {p.stem: json.loads(p.read_bytes()) for p in directory.glob("*.json")}
    count = Counter(record["kind"] for record in records.values())
    previews = [
        p
        for p in records.values()
        if p["kind"] == "PREVIEW" and p["rule"]["symbol"] in SYMBOLS
    ]
    lower, upper = WINDOWS["test"]
    heldout = [p for p in previews if lower <= p["received_at"] < upper]
    replays = []
    with patch("gym.services.margin._save", side_effect=lambda root, report: report):
        for case in CASES:
            previous = records[case]
            preview = records[previous["inputs"]["preview_id"]]
            payload = {**previous["inputs"], "depth_valuation": True}
            result = margin_action(args.live, "margin-replay", payload, store="live")
            value = result["result"]
            equity = value["equity_quote"]
            collateral = Decimal(preview["request"]["collateral"])
            replays.append(
                {
                    "previous_receipt": case,
                    "preview_receipt": payload["preview_id"],
                    "window_start": payload["from"],
                    "symbol": preview["rule"]["symbol"],
                    "side": preview["request"]["side"],
                    "credit_coefficient": preview["request"]["risk_coef"],
                    "collateral_usdt": str(collateral),
                    "state": value["state"],
                    "observations": result["observations"],
                    "paper_pnl_usdt": str(Decimal(equity) - collateral)
                    if equity is not None
                    else None,
                    "extension_periods": value["extension_periods"],
                    "fees_by_currency": value["fees_by_currency"],
                    "data_digest": result["data_digest"],
                    "limitations": result["limitations"],
                }
            )
    args.out.write_text(
        json.dumps(
            {
                "catalogue_counts": count,
                "paired_heldout_previews": len(heldout),
                "latest_preview_by_market": {
                    symbol: max(
                        (
                            p["received_at"]
                            for p in previews
                            if p["rule"]["symbol"] == symbol
                        ),
                        default=None,
                    )
                    for symbol in SYMBOLS
                },
                "forensic_cases_on_a_different_window": replays,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
