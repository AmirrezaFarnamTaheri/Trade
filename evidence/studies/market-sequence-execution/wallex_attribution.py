"""Reconcile signal, spread, depth, timing, fees and residuals on the frozen Wallex study."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import replay
from forecasts import AMOUNT, get_examples, predict_all
from market_tape import STEP
from receipts import check_manifest


def explain(tape, markets, indices, trade, mask):
    indices, markets = indices[mask], markets[mask]
    original_fill = replay.marketable
    legs = []

    def observe(*args, **kwargs):
        quantity, gross = original_fill(*args, **kwargs)
        legs.append((quantity.copy(), gross.copy()))
        return quantity, gross

    with patch.object(replay, "marketable", side_effect=observe):
        result = tape.trade(markets, indices, AMOUNT)
    if not legs:
        raise ValueError("Attribution needs at least one entry")
    bought, paid = legs[0]
    arrival = replay.PRIMARY.arrival
    fee = replay.PRIMARY.fee
    entry_book = tape.levels[markets, indices, arrival, :, 0, 0]
    entry_mid = entry_book.mean(axis=1)
    spread = bought * (entry_book[:, 1] - entry_mid)
    depth = paid - bought * entry_book[:, 1]
    sold = np.zeros_like(paid)
    sold_mid = np.zeros_like(paid)
    sold_cash = np.zeros_like(paid)
    for offset, (quantity, cash) in enumerate(legs[1:], start=replay.EXIT_START):
        book = tape.levels[markets, indices + offset, arrival, :, 0, 0]
        midpoint = book.mean(axis=1)
        spread += quantity * (midpoint - book[:, 0])
        depth += quantity * book[:, 0] - cash
        sold += quantity
        sold_mid += quantity * midpoint
        sold_cash += cash
    mark_tick = result["release"] - result["mark_age_seconds"] // STEP
    mark_book = tape.levels[markets, mark_tick, arrival, :, 0, 0]
    marked = np.where(result["unresolved"], np.maximum(bought * (1 - fee) - sold, 0), 0)
    mark_mid = mark_book.mean(axis=1)
    spread += marked * (mark_mid - mark_book[:, 0])
    fees = fee * (bought * entry_mid + sold_cash + marked * mark_book[:, 0])
    dust = np.maximum(0, bought * (1 - fee) - sold - marked) * entry_mid
    accounted_units = sold + marked
    gross_market_move = sold_mid + marked * mark_mid - accounted_units * entry_mid
    net = gross_market_move - spread - depth - fees - dust
    np.testing.assert_allclose(net, result["pnl"], rtol=0, atol=1e-8)
    np.testing.assert_allclose(result["pnl"], trade["pnl"][mask], rtol=0, atol=1e-8)
    decision_mid = tape.mid[markets, indices]
    planned_mid = tape.mid[markets, indices + replay.EXIT_START]
    clean = planned_mid > 0
    intended_signal = accounted_units * (planned_mid - decision_mid)
    entry_drift = accounted_units * (decision_mid - entry_mid)
    exit_drift = sold_mid + marked * mark_mid - accounted_units * planned_mid
    np.testing.assert_allclose(
        (intended_signal + entry_drift + exit_drift)[clean],
        gross_market_move[clean],
        rtol=0,
        atol=1e-8,
    )
    nominal_signal = AMOUNT * (planned_mid[clean] / decision_mid[clean] - 1)
    return {
        "entries_attempted": len(indices),
        "partial_entries": int(result["entry_partial"].sum()),
        "entry_misses": int((bought == 0).sum()),
        "open_inventory_marks": int(result["unresolved"].sum()),
        "closed_after_intended_exit": int(
            (result["closed"] & (result["release"] > indices + replay.EXIT_START)).sum()
        ),
        "estimated_pnl_usdt": float(net.sum()),
        "matched_unit_market_move_usdt": float(gross_market_move.sum()),
        "book_spread_usdt": float(spread.sum()),
        "depth_walk_usdt": float(depth.sum()),
        "fees_usdt_at_mid_on_buy_usdt": float(fees.sum()),
        "unrecoverable_lot_dust_usdt": float(dust.sum()),
        "horizon_quote_present": int(clean.sum()),
        "horizon_quote_missing": int((~clean).sum()),
        "signal_at_midpoints_matched_units_on_observed_horizons_usdt": float(
            intended_signal[clean].sum()
        ),
        "entry_and_exit_drift_on_observed_horizons_usdt": float(
            (entry_drift + exit_drift)[clean].sum()
        ),
        "undivided_movement_when_horizon_unobserved_usdt": float(
            gross_market_move[~clean].sum()
        ),
        "nominal_80_midpoint_results_on_observed_horizons_usdt": float(
            nominal_signal.sum()
        ),
        "entry_quote_cap_filled_fraction": float(paid.sum() / (AMOUNT * len(paid))),
        "nonnegative_pnl_count": int((net >= 0).sum()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    receipt = check_manifest(args.work, "forecast", Path(__file__).parent)
    tape, markets, indices, x, _ = get_examples(args.work / "test.npz", 1800)
    trade = tape.trade(markets, indices, AMOUNT)
    results = {}
    for name, predicted in predict_all(args.work, x):
        original = predicted >= receipt["models"][name]["threshold_bps"]
        mask = replay.available_entries(markets, indices, original, trade)
        positive = replay.available_entries(markets, indices, predicted > 0, trade)
        results[name] = {
            **explain(tape, markets, indices, trade, mask),
            "frozen_net_forecast_min_bps": float(predicted.min()),
            "frozen_net_forecast_max_bps": float(predicted.max()),
            "retrospective_positive_edge_gate": {
                "entries_attempted": int(positive.sum()),
                "estimated_pnl_usdt": float(trade["pnl"][positive].sum()),
            },
        }
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
