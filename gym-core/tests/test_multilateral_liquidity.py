"""Independent multilateral clearing witnesses; netting is not settlement authority."""

import copy
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import pytest

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_contracts import (
    DatedLiability,
    DatedTransfer,
    LiquidityAccount,
)
from gym.services.treasury.liquidity_io import (
    LIQUIDITY_CLEARING_SCHEMA,
    evaluate_liquidity_body,
)

AT = datetime(2026, 12, 13, tzinfo=UTC)
USD = AssetScaleSpec("USD", 2)


def at(hours):
    return AT + timedelta(hours=hours)


def encode(row):
    return json.loads(json.dumps(asdict(row), default=lambda value: value.isoformat()))


def account(node, cash):
    return encode(LiquidityAccount(node, LedgerScope(FinancialEnvironment.PAPER, node, "treasury"),
                                   "owner", USD, cash, "snapshot-" + node))


def transfer(key, source, destination, amount, fee):
    return encode(DatedTransfer(key, source, destination, "owner", USD, amount, fee,
                                at(0), at(2), at(3), "rights-" + key))


def liability(key, node, amount, due):
    return encode(DatedLiability(key, node, "owner", USD, amount, at(due), "bill-" + key))


def packet():
    return {"schema": LIQUIDITY_CLEARING_SCHEMA, "as_of": AT.isoformat(), "evidence_kind": "SYNTHETIC",
            "accounts": [account("a", 32), account("b", 3), account("c", 4)], "liabilities": [],
            "transfers": [transfer("ab", "a", "b", 100, 2), transfer("bc", "b", "c", 80, 3),
                          transfer("ca", "c", "a", 70, 4)],
            "clearing_sets": [{"netting_id": "cycle", "clearing_venue_id": "declared-clearing-venue",
                               "participant_nodes": ["a", "b", "c"], "transfer_ids": ["ab", "bc", "ca"],
                               "agreement_evidence_ref": "agreement", "agreement_observed_at": at(-2).isoformat(),
                               "agreement_known_at": at(-1).isoformat(), "agreement_expires_at": at(3).isoformat()}]}


def balances(result):
    return {row["node_id"]: row["available_quanta"] for row in result["balances"]}


def clearing(result):
    return result["multilateral_clearing"]["latest_settlement"]


def test_multilateral_clearing_preserves_principal_and_all_fees_without_changing_gross_report():
    raw = packet()
    result = evaluate_liquidity_body(raw)
    net = clearing(result)
    row, = net["clearings"]
    assert row["status"] == "SETTLED_IN_SCENARIO"
    assert row["gross_principal_quanta"] == 250 and row["net_principal_quanta"] == 30
    assert row["gross_fees_quanta"] == row["fees_charged_quanta"] == 9
    assert row["prefunding_shortfalls"] == {}
    positions = {item["node_id"]: item for item in row["positions"]}
    assert {node: (pos["net_payable_quanta"], pos["net_receivable_quanta"], pos["fee_quanta"])
            for node, pos in positions.items()} == {"a": (30, 0, 2), "b": (0, 20, 3), "c": (0, 10, 4)}
    assert balances(net) == {"a": 0, "b": 20, "c": 10}
    assert sum(balances(net).values()) + row["fees_charged_quanta"] == 39
    assert all(t["status"] == "NETTED_IN_SCENARIO" for t in net["transfers"])
    assert all(t["status"] == "INSUFFICIENT_ACCESSIBLE_CASH" for t in result["latest_settlement"]["transfers"])
    gross = evaluate_liquidity_body({**{k: v for k, v in raw.items() if k != "clearing_sets"},
                                    "schema": "tradinggym-liquidity-ladder/2"})
    for key in ("baseline", "earliest_settlement", "latest_settlement"):
        assert result[key] == gross[key]
    assert not result["multilateral_clearing"]["agreement_verified"]
    assert not result["multilateral_clearing"]["settlement_executed"]
    assert not result["multilateral_clearing"]["funded_authority"]


@pytest.mark.parametrize("node, amount, expected", [("a", 31, {"a": 1}), ("b", 2, {"b": 1}), ("c", 0, {"c": 4})])
def test_multilateral_insufficient_prefunding_rejects_all_legs_and_never_uses_future_credit(node, amount, expected):
    raw = packet()
    next(row for row in raw["accounts"] if row["node_id"] == node)["available_quanta"] = amount
    result = clearing(evaluate_liquidity_body(raw))
    row, = result["clearings"]
    assert row["status"] == "INSUFFICIENT_ACCESSIBLE_CASH"
    assert row["prefunding_shortfalls"] == expected
    assert row["fees_charged_quanta"] == 0
    assert balances(result) == {item["node_id"]: item["available_quanta"] for item in raw["accounts"]}
    assert all(t["status"] == "CLEARING_REJECTED" and t["fee_quanta"] == 0 for t in result["transfers"])


def test_multilateral_clearing_cannot_spend_reservations_or_minimum_cash_buffer():
    raw = packet()
    raw["accounts"][0].update(reserved_quanta=1000, minimum_buffer_quanta=1)
    result = clearing(evaluate_liquidity_body(raw))
    assert result["clearings"][0]["prefunding_shortfalls"] == {"a": 1}
    assert balances(result) == {"a": 32, "b": 3, "c": 4}
    assert result["balances"][0]["reserved_quanta"] == 1000


def test_multilateral_credit_arrives_only_after_departure_and_cannot_rewrite_deadlines():
    raw = packet()
    raw["liabilities"] = [liability("b-due", "b", 20, 2), liability("c-early", "c", 10, 1)]
    result = clearing(evaluate_liquidity_body(raw))
    obligations = {row["liability_id"]: row for row in result["liabilities"]}
    assert obligations["b-due"]["paid_on_time_quanta"] == 20
    assert obligations["c-early"]["paid_on_time_quanta"] == 0
    assert obligations["c-early"]["paid_late_quanta"] == 10
    assert obligations["c-early"]["missed_at_due_quanta"] == 10
    assert not result["feasible_on_declared_deadlines"]


def test_due_liability_precedes_group_send_and_other_transfer_cannot_overcommit_cash():
    raw = packet()
    raw["liabilities"] = [liability("a-due", "a", 1, 0)]
    result = clearing(evaluate_liquidity_body(raw))
    assert result["clearings"][0]["prefunding_shortfalls"] == {"a": 1}
    assert result["liabilities"][0]["paid_on_time_quanta"] == 1
    raw = packet()
    raw["transfers"].append(transfer("a-first", "a", "c", 1, 0))
    result = clearing(evaluate_liquidity_body(raw))
    assert result["clearings"][0]["prefunding_shortfalls"] == {"a": 1}
    assert balances(result) == {"a": 31, "b": 3, "c": 5}


def test_multiple_clearing_groups_share_cash_without_reusing_same_time_credit():
    raw = packet()
    raw["transfers"].extend([transfer("ab2", "a", "b", 100, 2), transfer("bc2", "b", "c", 80, 3),
                             transfer("ca2", "c", "a", 70, 4)])
    raw["clearing_sets"].append({**raw["clearing_sets"][0], "netting_id": "second", "transfer_ids": ["ab2", "bc2", "ca2"]})
    result = clearing(evaluate_liquidity_body(raw))
    assert [row["status"] for row in result["clearings"]] == ["SETTLED_IN_SCENARIO", "INSUFFICIENT_ACCESSIBLE_CASH"]
    assert result["clearings"][1]["prefunding_shortfalls"] == {"a": 32, "b": 3, "c": 4}
    assert balances(result) == {"a": 0, "b": 20, "c": 10}


@pytest.mark.parametrize("mutation, message", [
    ("missing-member", "participants"), ("duplicate-member", "participants"),
    ("repeated-transfer", "distinct"), ("unknown-transfer", "known transfers"),
    ("overlap", "unused"), ("different-window", "settlement window"),
    ("future-agreement", "cutoff"), ("expired-agreement", "settlement window"),
    ("expired-rights", "settlement window"), ("movement-id-collision", "identity"),
    ("old-schema", "schema"), ("foreign-owner", "owners"), ("different-denomination", "denominations"),
])
def test_multilateral_requires_exact_agreement_and_obligation_identity(mutation, message):
    raw = packet()
    group = raw["clearing_sets"][0]
    if mutation == "missing-member":
        group["participant_nodes"].pop()
    elif mutation == "duplicate-member":
        group["participant_nodes"][1] = "a"
    elif mutation == "repeated-transfer":
        group["transfer_ids"][1] = "ab"
    elif mutation == "unknown-transfer":
        group["transfer_ids"][1] = "unknown"
    elif mutation == "overlap":
        raw["clearing_sets"].append({**group, "netting_id": "other"})
    elif mutation == "different-window":
        raw["transfers"][0]["arrive_at"] = at(1).isoformat()
    elif mutation == "future-agreement":
        group["agreement_known_at"] = at(1).isoformat()
    elif mutation == "expired-agreement":
        group["agreement_expires_at"] = at(2).isoformat()
    elif mutation == "expired-rights":
        raw["transfers"][0]["rights_expires_at"] = at(2).isoformat()
    elif mutation == "movement-id-collision":
        group["netting_id"] = "ab"
    elif mutation == "old-schema":
        raw["schema"] = "tradinggym-liquidity-ladder/2"
    elif mutation == "foreign-owner":
        raw["accounts"][0]["owner_id"] = "foreign"
    elif mutation == "different-denomination":
        raw["accounts"][0]["scale"]["asset"] = "EUR"
    with pytest.raises(ValueError, match=message):
        evaluate_liquidity_body(raw)


@pytest.mark.parametrize("changes", [{"status": "FROZEN"}, {"access_expires_at": at(2).isoformat()}])
def test_multilateral_access_must_cover_all_participants_through_arrival(changes):
    raw = packet()
    raw["accounts"][2].update(changes)
    result = clearing(evaluate_liquidity_body(raw))
    assert result["clearings"][0]["status"] == "PARTICIPANT_ACCESS_UNAVAILABLE"
    assert balances(result) == {"a": 32, "b": 3, "c": 4}


def test_multilateral_allows_zero_net_principal_but_still_charges_gross_fees():
    raw = packet()
    for row in raw["transfers"]:
        row["amount_quanta"] = 100
    result = clearing(evaluate_liquidity_body(raw))
    row, = result["clearings"]
    assert row["net_principal_quanta"] == 0
    assert row["fees_charged_quanta"] == 9
    assert balances(result) == {"a": 30, "b": 0, "c": 0}


def test_multilateral_report_is_deterministic_for_permuted_participants_and_obligations():
    raw = packet()
    original = evaluate_liquidity_body(raw)
    other = copy.deepcopy(raw)
    other["accounts"].reverse()
    other["transfers"].reverse()
    other["clearing_sets"][0]["transfer_ids"].reverse()
    other["clearing_sets"][0]["participant_nodes"].reverse()
    result = evaluate_liquidity_body(other)
    assert result["input_sha256"] != original["input_sha256"]
    assert result["multilateral_clearing"] == original["multilateral_clearing"]


def test_clearing_feasibility_is_separate_from_liability_deadlines():
    raw = packet()
    raw["accounts"][0]["available_quanta"] = 0
    result = clearing(evaluate_liquidity_body(raw))
    assert result["feasible_on_declared_deadlines"]  # no declared liabilities
    assert not result["all_clearing_sets_settled"]
    assert clearing(evaluate_liquidity_body(packet()))["all_clearing_sets_settled"]


def test_clearing_earliest_receipt_can_fund_net_debit_but_late_receipt_cannot():
    from gym.services.treasury.liquidity_contracts import DatedReceivable

    raw = packet()
    raw["accounts"][0].update(available_quanta=2, receivable_quanta=30)
    raw["receivables"] = [encode(DatedReceivable("receipt", "a", 30, at(0), at(1), "declared-receipt"))]
    result = evaluate_liquidity_body(raw)["multilateral_clearing"]
    assert result["earliest_settlement"]["all_clearing_sets_settled"]
    assert not result["latest_settlement"]["all_clearing_sets_settled"]
    assert result["latest_settlement"]["clearings"][0]["prefunding_shortfalls"] == {"a": 30}
    assert balances(result["latest_settlement"]) == {"a": 32, "b": 3, "c": 4}


def test_multilateral_cli_uses_the_same_read_only_report(tmp_path, capsys):
    from gym.cli import main

    raw = packet()
    path = tmp_path / "clearing.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert main(["workbench", "liquidity", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == evaluate_liquidity_body(raw)
