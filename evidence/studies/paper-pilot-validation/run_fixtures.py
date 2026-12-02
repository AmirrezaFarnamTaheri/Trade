"""Reproduce the registered paper-pilot study using only synthetic inputs."""

import argparse
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
import hashlib
import importlib.util
from itertools import product
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from gym.domain.accounting.valuation import CashFlowMark, cash_flow_metrics
from gym.domain.execution.depth_replay import DepthOrder, ReplayLatencies, simulate_depth_orders


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASELINE = "44a025f"
SOURCES = (
    "gym-core/scripts/instant_gate_check.py",
    "gym-core/src/gym/domain/execution/depth_replay.py",
    "gym-core/src/gym/domain/accounting/valuation.py",
)


def load_evaluator():
    spec = importlib.util.spec_from_file_location("instant_gate_study", ROOT / SOURCES[0])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def candle_store(symbols, resolution, closes):
    """Supply the real reader with its two SQLite tables and fixture prices."""
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE instruments (instrument_id TEXT PRIMARY KEY, symbol TEXT);"
        "CREATE TABLE venue_candles (instrument_id TEXT, resolution TEXT, t TEXT, "
        "o REAL, h REAL, l REAL, c REAL);"
    )
    db.executemany("INSERT INTO instruments VALUES (?, ?)", [(symbol, symbol) for symbol in symbols])
    db.executemany(
        "INSERT INTO venue_candles VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (symbol, resolution, at.isoformat(), price, price, price, price)
            for symbol in symbols
            for at, price in closes
        ],
    )
    return db


def entry_exit(gate):
    symbols = [coin + quote for coin in gate.DUAL_QUOTED_COINS for quote in ("TMN", "USDT")]
    dates = [gate.HOLDOUT_CUTOFF + timedelta(hours=i) for i in range(216)]
    entry_index = 210
    entry, exit_at = dates[entry_index], dates[entry_index + 1]

    class ScriptedSignal:
        def __init__(self, **_):
            pass

        def update(self, *, as_of, **_):
            return SimpleNamespace(
                forecast_usdt_leg=int(as_of == dates[entry_index - 1]),
                z_score=int(as_of != entry),
            )

    cases = []
    for pre_move, held_move in product((-10, 0, 10), repeat=2):
        entry_price = 100 + pre_move
        exit_price = entry_price * (1 + held_move / 100)
        closes = [
            (at, 100 if at < entry else entry_price if at < exit_at else exit_price)
            for at in dates
        ]
        with closing(candle_store(symbols, "1h", closes)) as db, patch.multiple(
            gate, KalmanBasisFilter=ScriptedSignal,
            leave_one_out_fx_interval=lambda *args, **kwargs: SimpleNamespace(fx_center=Decimal(1)),
        ):
            result = gate.eval_candidate_a_hourly_causal(db)

        assert result["holdout_trades"] == len(gate.DUAL_QUOTED_COINS)
        expected = round(held_move - 0.30, 2)
        observed = result["holdout_metrics"]["ret_pct"]
        trade_net = round(result["holdout_wlx_net_bps"] / (100 * result["holdout_trades"]), 2)
        assert abs(trade_net - expected) <= 0.02
        cases.append({
            "before_entry_pct": pre_move,
            "while_held_pct": held_move,
            "measured_pct": observed,
            "expected_pct": expected,
            "trade_net_pct": trade_net,
            "matches": abs(observed - expected) <= 0.02,
        })
    return cases


def checkpoint_cases(gate):
    scenarios = (
        ("passing_control", 0.96, 0.01, 0.25, True, 365),
        ("placebo_boundary", 0.96, 0.05, 0.25, True, 365),
        ("placebo_fails", 0.96, 0.20, 0.25, True, 365),
        ("holdout_dsr_fails", 0.91, 0.01, 0.25, True, 365),
        ("overfit_boundary", 0.96, 0.01, 0.50, True, 365),
        ("missing_pbo", 0.96, 0.01, None, True, 365),
        ("causality_fails", 0.96, 0.01, 0.25, False, 365),
        ("insufficient_held_out", 0.96, 0.01, 0.25, True, 2),
        ("rows_after_fixed_end", 0.96, 0.01, 0.25, True, 367),
    )
    symbols = gate.CRYPTO_4YR
    covariance = tuple(tuple(0.001 if i == j else 0.0 for j in range(len(symbols))) for i in range(len(symbols)))
    rows = []
    for name, dsr, placebo, pbo, causal, days in scenarios:
        samples = []

        def measurements(returns):
            # Candidate B requests development, held-out and full-sample metrics in that order.
            samples.append(list(returns))
            return {
                "n": len(returns), "dsr": dsr if len(samples) == 2 else 0.99,
                "ann_sharpe": 1.0 if len(returns) >= 5 else 0.0,
            }

        price = 100.0
        closes = []
        for day in range(-219, days):
            # Distinct changes bracket both sides of the written test window.
            price *= 1 + {-1: 0.01, 0: 0.02, 364: 0.03, 365: 0.04, 366: 0.05}.get(day, 0.0)
            closes.append((gate.HOLDOUT_CUTOFF + timedelta(days=day), price))
        with closing(candle_store(symbols, "1d", closes)) as db, patch.multiple(
            gate, _metrics=measurements,
            coarse_bar_shrunk_covariance=lambda *args, **kwargs: (symbols, covariance),
            align_covariance_to_symbols=lambda *args: covariance,
            yang_zhang_volatility=lambda _: 0.10,
            solve_convex_portfolio=lambda _: SimpleNamespace(weights=(0.15,) * len(symbols)),
            pbo_rank_logit=lambda *args, **kwargs: {"pbo": pbo},
            run_path_preserving_placebo=lambda *args, **kwargs: SimpleNamespace(p_value=placebo),
            check_causality_perturbation=lambda *args, **kwargs: causal,
        ):
            result = gate.eval_candidate_b_sealed_holdout(db)

        assert len(samples) == 3 and result["status"] == "OK"
        expected = days >= 365 and dsr >= 0.95 and placebo < 0.05 and pbo is not None and pbo < 0.50 and causal
        actual_days = len(samples[1])
        first = round(samples[1][0], 6)
        last = round(samples[1][-1], 6)
        assert first == 0.012, (first, name)
        assert round(samples[0][-1], 6) == 0.006, name
        rows.append({
            "case": name,
            "held_out_dsr_fixture": dsr,
            "full_dsr_fixture": 0.99,
            "placebo_p_fixture": placebo,
            "pbo_fixture": pbo,
            "causality_fixture": causal,
            "observed_pass": result["passes_g2_instant"],
            "expected_pass": expected,
            "observed_holdout_days": actual_days,
            "expected_holdout_days": min(days, 365),
            "first_selected_return": first,
            "last_selected_return": last,
        })
    return rows


def depth_cases(start):
    decision = start + timedelta(seconds=1)
    delays = ReplayLatencies(0, 0, 1_000_000, 0, 0, 0)
    first = DepthOrder("order-1", "BUY", decision, Decimal(101), Decimal(8), None)
    second = DepthOrder("order-2", "BUY", decision, Decimal(101), Decimal(8), None)
    original = (start, 0, "snapshot", (("bid", (("100", "10"),)), ("ask", (("101", "10"),))), None)
    moved = (
        start + timedelta(milliseconds=1500), 1, "snapshot",
        (("bid", (("102", "10"),)), ("ask", (("103", "10"),))), None,
    )
    cases = []
    for name, book, orders, expected in (
        ("stable_book", [original], [first], (8,)),
        ("quote_moves_before_arrival", [original, moved], [first], (0,)),
        ("two_orders_one_book", [original], [first, second], (8, 2)),
    ):
        records = simulate_depth_orders(book, orders, delays, start, start + timedelta(seconds=10), timedelta(seconds=5))
        units = tuple(int(sum(quantity for _, quantity in row[-1])) for row in records)
        cases.append({"case": name, "filled_units": units, "expected_units": expected, "matches": units == expected})
    return cases


def cash_flow_cases(start):
    cases = []
    fixtures = (
        ("flat_control", ((1000, 0), (1000, 0), (1000, 0)), ((1000, 0, 0),) * 3, 0.0),
        ("external_deposit", ((1000, 0), (1000, 100), (1100, 0)), ((1000, 0, 0), (1100, 0, 0), (1100, 0, 0)), 0.0),
        ("internal_transfer", ((1000, 0), (999, 0), (999, 0)), ((1000, 0, 0), (799, 200, 0), (799, 0, 200)), -0.1),
    )
    for name, values, scopes, expected in fixtures:
        marks = [CashFlowMark(start + timedelta(days=i), nav, ext, 0) for i, (nav, ext) in enumerate(values)]
        result = cash_flow_metrics(marks)
        assert [sum(scoped) for scoped in scopes] == [nav + ext for nav, ext in values]
        measured = float(result["twr"] * 100)
        cases.append({
            "case": name,
            "balances": [{"venue_a": a, "in_transit": x, "venue_b": b} for a, x, b in scopes],
            "nav_change_pct": round((values[-1][0] / values[0][0] - 1) * 100, 4),
            "investment_return_pct": measured, "expected_pct": expected, "matches": measured == expected,
        })
    return cases


def recovery_cases():
    """Compare two resume rules against deliberately constructed on-disk crash states."""
    intents = (("slot-1/1", 100), ("slot-1/2", 200))
    cases = []
    with TemporaryDirectory() as temp_dir:
        for name, committed, expired in (
            ("uninterrupted", 2, False),
            ("after_decision", 0, False),
            ("after_first_effect", 1, False),
            ("after_second_effect_before_reply", 2, False),
            ("second_intent_expired", 1, True),
        ):
            path = Path(temp_dir) / f"{name}.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript(
                    "CREATE TABLE decisions (slot TEXT PRIMARY KEY);"
                    "CREATE TABLE effects (intent TEXT PRIMARY KEY, principal INTEGER, fee INTEGER);"
                )
                db.execute("INSERT INTO decisions VALUES ('slot-1')")
                db.executemany("INSERT INTO effects VALUES (?, ?, 1)", intents[:committed])
            with closing(sqlite3.connect(path)) as db, db:
                already_seen = db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
                slot_only = db.execute("SELECT COUNT(*) FROM effects").fetchone()[0]
                assert already_seen == 1
                outcomes = []
                for intent, principal in intents:
                    prior = db.execute("SELECT 1 FROM effects WHERE intent = ?", (intent,)).fetchone()
                    if prior:
                        outcomes.append("applied")
                    elif expired:
                        outcomes.append("expired")
                    else:
                        db.execute("INSERT INTO effects VALUES (?, ?, 1)", (intent, principal))
                        outcomes.append("applied")
            with closing(sqlite3.connect(path)) as db:
                effects = db.execute("SELECT * FROM effects ORDER BY intent").fetchall()
            balance = 1000 - sum(principal + fee for _, principal, fee in effects)
            expected = 1 if expired else 2
            cases.append({
                "case": name, "slot_only_effects": slot_only, "resumed_effects": len(effects),
                "expected_effects": expected, "outcomes": outcomes, "ending_cash": balance,
                "matches": len(effects) == expected
                and balance == (899 if expired else 698)
                and outcomes == (["applied", "expired"] if expired else ["applied", "applied"]),
            })
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    protocol = HERE / "protocol.md"
    protocol_revision = subprocess.check_output(
        ["git", "log", "-1", "--format=%H", "--", str(protocol.relative_to(ROOT))], cwd=ROOT, text=True,
    ).strip()
    if not protocol_revision:
        raise RuntimeError("The study protocol must be committed before running fixtures.")
    if subprocess.check_output(["git", "status", "--porcelain", "--", *SOURCES], cwd=ROOT, text=True):
        raise RuntimeError("Use the committed source files for this run.")
    subprocess.run(["git", "diff", "--exit-code", BASELINE, "HEAD", "--", *SOURCES], cwd=ROOT, check=True)
    gate = load_evaluator()
    results = {
        "study": "TradingGYM paper-pilot validation",
        "application_baseline": BASELINE,
        "protocol_commit": protocol_revision,
        "synthetic_data": True,
        "source_sha256": {file: hashlib.sha256((ROOT / file).read_bytes()).hexdigest() for file in SOURCES},
        "entry_exit": entry_exit(gate),
        "checkpoint": checkpoint_cases(gate),
        "depth": depth_cases(gate.HOLDOUT_CUTOFF),
        "cash_flows": cash_flow_cases(gate.HOLDOUT_CUTOFF),
        "recovery_prototype": recovery_cases(),
    }
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    for key in ("entry_exit", "checkpoint", "depth", "cash_flows", "recovery_prototype"):
        print(f"{key}: {len(results[key])} scenarios")


if __name__ == "__main__":
    main()
