"""Register the D1 forward trial before any of its results are collected.

Plan `D1` asks that the experiment be frozen first: one spot venue, one daily decision schedule, a
dated investable universe, the account sizes, an identical starting state, Astra as the primary
control plus an exposure-matched benchmark, a cost policy, the limits, an uncertainty method, an
estimand and a chronological train / tune / held-out-test split with a reserved label gap
(`docs/architecture/tradinggym-consolidation-and-profitability-plan.md:206-214`). This command
declares exactly that and hands it to `trial_design.freeze_trial`, which appends one immutable
`TRIAL_DESIGN` event to the experiment registry and refuses a design with any structural problem.

Where a value comes from
------------------------
The plan and the pinned replay state most of them; the ones they do not state are declared defaults
taken from an existing contract in this checkout and named as defaults in `SOURCES` (printed with
every report and summarised in `--help`). Nothing here is a measurement and no number below is a
result.

What this command does not do
-----------------------------
Registering a design collects no data. It opens no reserved window, runs no backtest, reads no market
database, places no order, allocates no capital and cannot fund a strategy. The trial it describes
has produced no evidence at the moment it is registered, and the components' own `authority`,
`funded_authority` and `independent_final_evidence` fields are printed unchanged from the components
that set them.

Running it twice
----------------
A second run of the same declaration reports the existing registration (design id, event id and the
reconstructed record) and appends nothing. A *different* declaration for the same strategy is refused
by name (`DESIGN_CONFLICT`), because a second design for one strategy is a second trial and the plan
requires every attempted variant to be counted (`:211`). A stored `TRIAL_DESIGN` that cannot be
decoded is also refused (`UNREADABLE_REGISTRATION`) rather than ignored: the command cannot otherwise
prove the trial is not already registered.

Known limitation: the experiment registry has no uniqueness constraint on a design id and no lock, so
two *concurrent* runs can each append. Sequential runs are idempotent as described.

Usage:
    python -m scripts.register_forward_trial --data D:\\GitHub\\Trade\\data
    python -m scripts.register_forward_trial --data D:\\GitHub\\Trade\\data --store demo
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from gym.commands.common import default_data_root, store_root
from gym.commands.qualification_status import _decode_event, _registry_rows
from gym.domain.model import iso
from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS
from gym.domain.venue_contracts import wallex_l1_fee_schedule
from gym.services.evidence_protocol import digest_payload
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import (
    ObservedCohort,
    TrialDesign,
    assess_cohort,
    freeze_trial,
    reconstruct_trial,
)
from gym.services.research_protocol import _engine_digest

SCHEMA = "forward-trial-registration/1"
NO_DATA_LINE = ("Registering a design collects no data: no reserved window was opened, no backtest ran, "
                "no market database was touched, no order was placed and no evidence exists yet.")

# --- the declared trial ---------------------------------------------------------------------------
# Every constant below names its source in SOURCES; the plan line numbers are from
# docs/architecture/tradinggym-consolidation-and-profitability-plan.md.
STRATEGY_ID = "astra-linear-challenger"
CONTROL_ID = "reference_spot_v1_frozen"
EXPOSURE_MATCHED_BENCHMARK = "exposure_matched_trend"
VENUE = "wallex"
DECISION_SCHEDULE = "DAILY_OPEN_UTC"
QUOTE_ASSET = "USDT"
PRIMARY_OUTCOME = "NET_RETURN_SAME_CALENDAR"
ACCOUNT_SIZES_QUOTE = (Decimal("1000"), Decimal("10000"), Decimal("100000"))
STARTING_STATE_QUOTE = Decimal("1000")
COST_POLICY_BPS = 40
MIN_NET_IMPROVEMENT_BPS = Decimal("5")
MAX_DRAWDOWN_FRACTION = Decimal("0.15")
CAPACITY_QUOTE = Decimal("100000")
UNCERTAINTY_METHOD = "BLOCK_BOOTSTRAP"
MIN_POWER = 0.80
TARGET_PER_PERIOD_SHARPE = 0.04
ESTIMAND_KIND = "TIME_SERIES_HAC"
# The pinned C1/A2 replay window: `astra-paper --lookback-days 120 --paper-cash 1000`, 2026-08-07..2026-12-05.
PINNED_REPLAY_FROM = datetime(2026, 8, 7, tzinfo=UTC)
PINNED_REPLAY_TO = datetime(2026, 12, 5, tzinfo=UTC)
UNIVERSE_AS_OF = PINNED_REPLAY_TO
TUNE_DAYS = 30
TEST_DAYS = 30
LABEL_OVERLAP_GAP_DAYS = 5

SOURCES = {
    "strategy_id": "stated default name for the D2 challenger (plan :218 'Train a regularized linear "
                   "model first'); no artifact is registered under this id yet",
    "control_id": "plan :208 'Use Astra as the primary control'; canonical frozen-reference id in "
                  "services/governance/qualification.py:16 (arm REFERENCE_SPOT_V1, "
                  "services/trading/promoted_portfolio.py:340)",
    "exposure_matched_benchmark": "plan :208 'add a simple exposure-matched benchmark to check whether "
                                  "gains come from holding more market risk'; id from "
                                  "services/governance/qualification.py:16",
    "venue": "pinned replay: the C1/A2 replay runs on wallex (docs/architecture/"
             "consolidation-a1-a2-inventory.md:143; LedgerScope(..., 'wallex', ...) in "
             "services/trading/reference_v2.py:67)",
    "decision_schedule": "pinned replay fills at the daily opening price "
                         "(docs/architecture/astra-review/market-extension/CAPITAL_EXECUTION_REVIEW.md:3) "
                         "and the reference arm decides on each 00:00 UTC daily bar "
                         "(services/trading/promoted_portfolio.py:236-239); plan :221 keeps marks and "
                         "fills fixed between the arms",
    "universe_symbols": "BASE_13_SYMBOLS (domain/strategies/forward_signals.py:12), the universe the "
                        "Astra reference scores",
    "universe_as_of": "stated default: the last day of the pinned replay window (2026-12-05), the newest "
                      "market day this checkout has observed; per-symbol listing/availability is NOT "
                      "re-derived by this command",
    "account_sizes_quote": "plan :11 and :210 and CAPITAL_EXECUTION_REVIEW.md:7 (1,000 / 10,000 / 100,000 "
                           "USDT); the pinned replay uses --paper-cash 1000",
    "starting_state_quote": "stated default: the pinned replay's --paper-cash 1000, with a flat book (no "
                            "holdings, no open orders) — the identical starting state every arm at every "
                            "size begins from",
    "quote_asset": "plan :11 and the pinned replay (USDT)",
    "primary_outcome": "plan :210 'Define the primary outcome as improvement in net return on the same "
                       "calendar'",
    "benchmarks": "plan :208 — the control and the exposure-matched benchmark, both from "
                  "services/governance/qualification.py:16",
    "cost_policy_bps": "plan :11 'the 512-day, 40-basis-point scenario' (CAPITAL_EXECUTION_REVIEW.md:7); "
                       "above the declared Wallex L1 taker rate 0.13%/side = 26 bps round trip "
                       "(domain/venue_contracts.py:157)",
    "min_net_improvement_bps": "stated default: the qualification contract's own min_economic_edge_bps = "
                               "5.0 (services/governance/qualification.py:152)",
    "max_drawdown_fraction": "stated default: the portfolio policy's own max_drawdown = 0.15 "
                             "(services/trading/promoted_portfolio.py:175, domain/quant_v3_gates.py:178)",
    "capacity_quote": "stated default: the largest declared account (100,000 USDT) — no larger account is "
                      "claimed supportable by this design",
    "uncertainty_method": "plan :211; the weekly block bootstrap the Astra review reports "
                          "(CAPITAL_EXECUTION_REVIEW.md:7)",
    "min_power": "the qualification contract default 0.80 (services/governance/qualification.py:91,153)",
    "target_per_period_sharpe": "the qualification contract default 0.04 "
                                "(services/governance/qualification.py:91,154) — a declared target, not a "
                                "measured Sharpe",
    "estimand_kind": "plan :211 'treat coincident market episodes and overlapping return windows as "
                     "dependent observations'",
    "split": "plan :212 — train is the pinned replay window, tune and test are prospective, and "
             "label_overlap_gap_days is reserved at both boundaries",
    "label_overlap_gap_days": "stated default 5 days (one daily forecast horizon plus a margin); the plan "
                              "(:212) requires the gap but states no number",
    "data_digest": "digest of the DECLARED data selection (venue, schedule, universe, universe_as_of, "
                   "windows) — no store is opened, so this is not a digest of stored rows",
    "code_digest": "services/research_protocol.py:31 _engine_digest(), the same digest "
                   "ExperimentRegistry.run records as engine_digest",
    "fee_digest": "digest of the declared Wallex L1 schedule and the declared cost policy "
                  "(observed_at excluded, so a re-run is deterministic)",
}


def declared_design(*, label_gap_days: int = LABEL_OVERLAP_GAP_DAYS,
                    cost_policy_bps: int = COST_POLICY_BPS) -> TrialDesign:
    """Build the trial this command registers; deterministic for a given checkout and gap.

    The tune and test windows are derived from `label_gap_days` so an overridden gap stays actually
    reserved instead of silently breaking the split.
    """
    gap = timedelta(days=label_gap_days)
    train_from, train_to = PINNED_REPLAY_FROM, PINNED_REPLAY_TO
    tune_from = train_to + gap
    tune_to = tune_from + timedelta(days=TUNE_DAYS)
    test_from = tune_to + gap
    test_to = test_from + timedelta(days=TEST_DAYS)
    return TrialDesign(
        strategy_id=STRATEGY_ID,
        control_id=CONTROL_ID,
        venue=VENUE,
        decision_schedule=DECISION_SCHEDULE,
        universe_symbols=BASE_13_SYMBOLS,
        universe_as_of=UNIVERSE_AS_OF,
        account_sizes_quote=ACCOUNT_SIZES_QUOTE,
        starting_state_quote=STARTING_STATE_QUOTE,
        quote_asset=QUOTE_ASSET,
        primary_outcome=PRIMARY_OUTCOME,
        benchmarks=(CONTROL_ID, EXPOSURE_MATCHED_BENCHMARK),
        exposure_matched_benchmark=EXPOSURE_MATCHED_BENCHMARK,
        cost_policy_bps=cost_policy_bps,
        min_net_improvement_bps=MIN_NET_IMPROVEMENT_BPS,
        max_drawdown_fraction=MAX_DRAWDOWN_FRACTION,
        capacity_quote=CAPACITY_QUOTE,
        uncertainty_method=UNCERTAINTY_METHOD,
        min_power=MIN_POWER,
        target_per_period_sharpe=TARGET_PER_PERIOD_SHARPE,
        estimand_kind=ESTIMAND_KIND,
        train_from=train_from,
        train_to=train_to,
        tune_from=tune_from,
        tune_to=tune_to,
        test_from=test_from,
        test_to=test_to,
        label_overlap_gap_days=label_gap_days,
        data_digest=_data_digest(train_from, train_to, tune_from, tune_to, test_from, test_to),
        code_digest=_engine_digest(),
        fee_digest=_fee_digest(cost_policy_bps),
    )


def _data_digest(train_from, train_to, tune_from, tune_to, test_from, test_to) -> str:
    """Digest the declared data selection. No market store is opened; see `SOURCES`."""
    return digest_payload({
        "schema": "declared-data-selection/1",
        "venue": VENUE,
        "decision_schedule": DECISION_SCHEDULE,
        "quote_asset": QUOTE_ASSET,
        "universe_symbols": list(BASE_13_SYMBOLS),
        "universe_as_of": iso(UNIVERSE_AS_OF),
        "windows": {
            "train": [iso(train_from), iso(train_to)],
            "tune": [iso(tune_from), iso(tune_to)],
            "test": [iso(test_from), iso(test_to)],
        },
    })


def _fee_digest(cost_policy_bps: int) -> str:
    """Digest the declared fee contract and cost policy; `observed_at` is metadata, so it is excluded."""
    schedule = wallex_l1_fee_schedule(QUOTE_ASSET)
    return digest_payload({
        "schema": "declared-fee-policy/1",
        "venue": schedule.venue,
        "venue_kind": schedule.venue_kind,
        "quote_asset": schedule.quote_asset,
        "tiers": [{
            "level": tier.level,
            "min_30d_quote_volume": None if tier.min_30d_quote_volume is None else str(tier.min_30d_quote_volume),
            "maker_rate": str(tier.maker_rate),
            "taker_rate": str(tier.taker_rate),
        } for tier in schedule.tiers],
        "permanent_discount": str(schedule.permanent_discount),
        "fee_in_received_asset": schedule.fee_in_received_asset,
        "source": schedule.source,
        "declared_cost_policy_bps": cost_policy_bps,
    })


def _stored_designs(root: Path, store: str) -> list[tuple[str, TrialDesign]]:
    """Every readable registration in this store; an unreadable one is refused, never skipped."""
    rows = _registry_rows(root, store)
    if rows is None:
        return []
    stored: list[tuple[str, TrialDesign]] = []
    for row in rows:
        try:
            stored.append((row[0], _decode_event(row, store)))
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            raise ValueError(f"UNREADABLE_REGISTRATION:{row[0]}: {error}") from error
    return stored


def _differences(registered: TrialDesign, candidate: TrialDesign) -> dict:
    """Field-level diff, so a refusal names what moved rather than only that something did."""
    old, new = registered.as_record(), candidate.as_record()
    return {key: {"registered": old.get(key), "declared": new.get(key)}
            for key in old if old.get(key) != new.get(key)}


def register_trial(root: Path, store: str, design: TrialDesign) -> dict:
    """Freeze `design` into `root`/`store`, or report/refuse what is already registered there."""
    problems = design.structural_problems()
    if problems:
        raise ValueError("invalid trial design: " + ",".join(problems))
    with ExperimentRegistry(root, store=store) as registry:
        declared = registry.listing()
        authority = {"registry_funded_authority": declared["funded_authority"],
                     "registry_independent_custody": declared["independent_custody"]}
        stored = _stored_designs(root, store)
        for event_id, existing in stored:
            if existing.design_id == design.design_id:
                return _report("ALREADY_REGISTERED", existing, event_id, store, authority)
        for event_id, existing in stored:
            if existing.strategy_id == design.strategy_id:
                raise ValueError(
                    f"DESIGN_CONFLICT:{design.strategy_id} is already registered as {existing.design_id} "
                    f"(event {event_id}); a second declaration for the same strategy is a second trial: "
                    + json.dumps(_differences(existing, design), sort_keys=True, default=str))
        frozen = freeze_trial(registry, design)
        rebuilt = reconstruct_trial(registry.read(frozen["event_id"]), expected_design_id=frozen["design_id"])
    return _report("REGISTERED", rebuilt, frozen["event_id"], store, authority)


def _report(status: str, design: TrialDesign, event_id: str, store: str, authority: dict) -> dict:
    """The registration as a reader can check it: ids, the reconstructed record, and no claim of data."""
    cohort = assess_cohort(design, ObservedCohort(decision_slots=0, complete=False))
    return {
        "schema": SCHEMA,
        "status": status,
        "store": store,
        "design_id": design.design_id,
        "event_id": event_id,
        "reconstructed_identical": reconstruct_trial(
            {"design": design.as_record()}, expected_design_id=design.design_id) == design,
        "design": design.as_record(),
        "sources": SOURCES,
        "collects_no_data": True,
        "trial_state": "DESIGN_REGISTERED_ONLY",
        "evidence": "NONE",
        "authority": {
            "authority": cohort["authority"],
            "funded_authority": cohort["funded_authority"],
            "independent_final_evidence": cohort["independent_final_evidence"],
            **authority,
            "authorizes": "NOTHING",
        },
        "cohort_sufficiency_for_an_empty_cohort": cohort,
        "note": NO_DATA_LINE,
    }


def build_parser() -> argparse.ArgumentParser:
    """The command line, with the declared defaults and their sources in `--help`."""
    parser = argparse.ArgumentParser(
        prog="register_forward_trial",
        description=__doc__.splitlines()[0],
        epilog=("declared values and where they come from (STATED DEFAULT = the plan states no value, so "
                "an existing contract in this checkout supplies one):\n"
                + "\n".join(f"  {name}: {source}" for name, source in SOURCES.items())
                + f"\n\n{NO_DATA_LINE}"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--data", default=str(default_data_root()),
                        help="data root; the registry is read from <data>/<store> (default: the checkout's data/)")
    parser.add_argument("--store", choices=("live", "demo"), default="live",
                        help="experiment store to register into (default: live)")
    parser.add_argument("--label-gap-days", type=int, default=LABEL_OVERLAP_GAP_DAYS,
                        help=f"reserved label-overlap gap in days, applied at both split boundaries "
                             f"(stated default {LABEL_OVERLAP_GAP_DAYS})")
    parser.add_argument("--cost-policy-bps", type=int, default=COST_POLICY_BPS,
                        help=f"declared cost policy in bps (stated default {COST_POLICY_BPS})")
    return parser


def _store_root(args) -> Path:
    """`commands.common.store_root`'s data/<store> layout, reused rather than re-derived."""
    return store_root(SimpleNamespace(data=args.data, demo=args.store == "demo"))


def main(argv=None) -> int:
    """Register the D1 forward trial design; 0 registered or already registered, 2 refused."""
    args = build_parser().parse_args(argv)
    root, store = _store_root(args), args.store
    try:
        design = declared_design(label_gap_days=args.label_gap_days, cost_policy_bps=args.cost_policy_bps)
        report = register_trial(root, store, design)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(json.dumps({"schema": SCHEMA, "status": "REFUSED", "store": store, "root": str(root),
                          "reason": str(error), "collects_no_data": True, "authorizes": "NOTHING"},
                         ensure_ascii=False, default=str))
        print(NO_DATA_LINE, file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    print(NO_DATA_LINE, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
