"""CLI runner for freezing GRU-Ignition weights, recording Champion Ensemble forward shadow journal, and scoring live forward NAV."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from gym.services.forward.champion_forward_journal import (
    record_champion_ensemble_journal,
    score_champion_forward_journal,
    train_and_freeze_gru_ignition,
    write_json_atomic,
)
from gym.services.forward.evidence_contract import resolve_registered_fee


def main() -> int:
    parser = argparse.ArgumentParser(description="Record & score v1 Champion Ensemble prospective forward paper journal")
    parser.add_argument("--db", type=Path, default=Path("../data/live/market.db"))
    parser.add_argument("--multi-venue-db", type=Path, default=Path("../data/live/multi_venue_quotes.sqlite3"))
    parser.add_argument("--journal", type=Path, default=Path("../data/live/allocation/champion-ensemble-journal.jsonl"))
    parser.add_argument("--model", type=Path, default=Path("../data/live/models/gru-ignition-v1.json"))
    parser.add_argument(
        "--registration",
        type=Path,
        default=Path("../evidence/forward/champion-v1-registration.json"),
    )
    parser.add_argument(
        "--score-out",
        type=Path,
        default=Path("../evidence/forward/champion-v1-forward-score.json"),
    )
    parser.add_argument("--gold-symbol", type=str, default="XAUTUSDT")
    parser.add_argument("--leg-fee-bps", type=float, default=None,
                        help="Explicit per-filled-leg paper fee assumption; required for a new registration, frozen on resume")
    parser.add_argument("--freeze-model", action="store_true", help="Train and freeze GRU-Ignition JSON weights first")
    args = parser.parse_args()
    fee_bps = resolve_registered_fee(args.registration, args.leg_fee_bps)
    if args.registration.is_file() and not args.model.is_file():
        parser.error("registered model is missing; restore its exact bytes before resuming the cohort")
    if args.freeze_model and args.registration.is_file():
        parser.error("a registered model cannot be re-frozen in place; choose a new model, registration and cohort")

    if args.freeze_model or not args.model.is_file():
        frozen = train_and_freeze_gru_ignition(args.db, args.model, gold_symbol=args.gold_symbol)
        print("FROZEN MODEL:", json.dumps({k: v for k, v in frozen.items() if k != "metadata"}, indent=2))

    rec = record_champion_ensemble_journal(
        args.db,
        args.journal,
        args.model,
        multi_venue_db=args.multi_venue_db,
        registration_path=args.registration,
        gold_symbol=args.gold_symbol,
        leg_fee_bps=fee_bps,
    )
    registered_cohort = json.loads(args.registration.read_text(encoding="utf-8"))["cohort_id"]
    score = score_champion_forward_journal(args.journal, args.db, cohort_id=registered_cohort, allow_mixed_cohorts=False)
    write_json_atomic(args.score_out, score)
    print("RECORD:", json.dumps({"status": rec.get("status"), "slot_key": rec.get("slot_key"), "cash_weight": rec.get("cash_weight"), "triggers": rec.get("ignition_triggers", [])}, indent=2))
    print("SCORE:", json.dumps(score, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
