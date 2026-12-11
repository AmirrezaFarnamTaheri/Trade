"""Independent, deterministic two-account cash-budget review witnesses.

Run from gym-core with PYTHONPATH=src using the project's Python environment.
Only synthetic in-memory inputs are used. No journal, credentials or network.
"""

import itertools
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_contracts import (
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
)
from gym.services.treasury.liquidity_ladder import evaluate_liquidity_ladder
from gym.services.treasury.treasury_service import VenueOperationalStatus as Access


def main():
    now = datetime(2026, 12, 9, tzinfo=UTC)
    scale = AssetScaleSpec("USD", 0)
    cases, scenarios, transcript = 0, 0, sha256()
    grid = itertools.product((0, 12, 100), (0, 5), (0, 20), (5, 30), (0, 4),
                             (Access.ACTIVE, Access.FROZEN, Access.WITHDRAWAL_HALTED), (None, 3))
    for source_cash, bank_cash, claim, bill, rights_hours, access, latest in grid:
        def at(hours):
            return now + timedelta(hours=hours)

        accounts = tuple(LiquidityAccount(
            key, LedgerScope(FinancialEnvironment.PAPER, key, "review"), "owner", scale,
            cash, "urn:synthetic:review", receivable_quanta=claim if key == "source" else 0,
            reserved_quanta=99, minimum_buffer_quanta=2 if key == "source" else 1,
            status=access if key == "source" else Access.ACTIVE, observed_at=now,
        ) for key, cash in (("source", source_cash), ("bank", bank_cash)))
        debts = (DatedLiability("source-bill", "source", "owner", scale, 3, at(1), "urn:synthetic:source-bill"),
                 DatedLiability("bank-bill", "bank", "owner", scale, bill, at(2), "urn:synthetic:bank-bill"))
        receipts = (DatedReceivable("claim", "source", claim, now, None if latest is None else at(latest),
                                    "urn:synthetic:claim"),) if claim else ()
        transfers = (DatedTransfer("move", "source", "bank", "owner", scale, 10, 2,
                                   at(1), at(2), at(rights_hours), "urn:synthetic:transfer"),)
        inputs = dict(as_of=now, accounts=accounts, liabilities=debts, receivables=receipts,
                      transfers=transfers, evidence_kind="SYNTHETIC")
        result = evaluate_liquidity_ladder(**inputs)
        assert not result.funded_authority
        assert result == evaluate_liquidity_ladder(**{
            **inputs, "accounts": accounts[::-1], "liabilities": debts[::-1],
        })
        for scenario in (result.baseline, result.earliest_settlement, result.latest_settlement):
            receipts_paid = claim if scenario.name == "EARLIEST_SETTLEMENT" or (
                scenario.name == "LATEST_SETTLEMENT" and latest is not None
            ) else 0
            closing_cash = sum(row.available_quanta for row in scenario.balances)
            debts_paid = sum(row.paid_on_time_quanta + row.paid_late_quanta for row in scenario.liabilities)
            transfer_fees = sum(row.fee_quanta for row in scenario.transfers)
            assert source_cash + bank_cash + receipts_paid == closing_cash + debts_paid + transfer_fees
            assert all(row.available_quanta >= 0 and row.reserved_quanta == 99 for row in scenario.balances)
            assert all(row.amount_quanta == row.paid_on_time_quanta + row.paid_late_quanta + row.remaining_quanta
                       and row.missed_at_due_quanta == row.amount_quanta - row.paid_on_time_quanta
                       for row in scenario.liabilities)
            assert all(row.fee_quanta == (2 if row.status == "SETTLED_IN_SCENARIO" else 0)
                       for row in scenario.transfers)
            scenarios += 1
        transcript.update(json.dumps(asdict(result), sort_keys=True, default=str).encode())
        cases += 1
    print(json.dumps({
        "schema": "independent-cash-review/1", "cases": cases, "scenarios": scenarios,
        "checks": ["aggregate cash budget", "nonnegative cash", "reserved funds unchanged",
                   "liability conservation", "late payment never erases missed deadline",
                   "fees only on settled scenario transfers", "input permutation invariance", "authority remains false"],
        "result_sha256": transcript.hexdigest(), "script_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "result": "PASS", "evidence": "SYNTHETIC_ONLY", "funded_authority": False,
    }, indent=2))


if __name__ == "__main__":
    main()
