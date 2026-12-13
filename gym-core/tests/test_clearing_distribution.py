"""Cumulative signed distribution and independently retained clearing anchors."""

import sqlite3
from contextlib import closing

import pytest

from gym.domain.paper_clearing_lifecycle import STATEMENT_SCHEMA, statement_bytes
from gym.services import paper_clearing
from tests.test_persistent_paper_clearing import apply, cash, closure, read
from tests.test_persistent_paper_clearing import group as _clearing_group

# Register the shared parametrized fixture without shadowing an imported name.
group = _clearing_group


def distribution(group, pending, status, *, seconds, paid, received, returned=0, written_off=0):
    packet = closure(group, pending, "SETTLED", seconds=seconds)
    body = packet["statement"]
    body.update(schema=STATEMENT_SCHEMA.replace("/1", "/2"), status=status)
    for row in body["positions"]:
        key = row["account_id"]
        row.update(paid_quanta=paid if key == "a" else 0,
                   received_quanta=received.get(key, 0), returned_quanta=returned if key == "a" else 0,
                   written_off_quanta=written_off if key == "a" else 0)
    packet["signature"] = group[-2].sign(statement_bytes(body)).hex()
    return packet


def test_partial_distribution_stays_locked_and_mixed_terminal_resolution_is_exact(group):
    pending = apply(group)
    first = distribution(group, pending, "PARTIAL", seconds=601, paid=12, received={"b": 12})
    partial = apply(group, first)
    assert partial["status"] == "SUSPENSE"
    assert partial["receipt"]["reconciliation"]["statement_matches"]
    assert cash(partial, "a", "SUSPENSE_UNRECONCILED") == 18
    assert cash(partial, "b", "CLEARING_UNSETTLED") == 12
    assert [cash(partial, key) for key in ("a", "b", "c")] == [100, 100, 100]
    assert apply(group, first) == partial
    final_packet = distribution(group, pending, "RESOLVED", seconds=602, paid=20,
                                received={"b": 12, "c": 8}, returned=10)
    final = apply(group, final_packet)
    assert final["status"] == "RESOLVED"
    assert [cash(final, key) for key in ("a", "b", "c")] == [110, 112, 108]
    for key in ("a", "b", "c"):
        assert cash(final, key, "SUSPENSE_UNRECONCILED") == cash(final, key, "CLEARING_UNSETTLED") == 0
    assert [cash(final, key, "EXPENSE_TRANSFER") for key in ("a", "b", "c")] == [2, 3, 4]
    assert read(group) == final and apply(group, first) == partial


def test_partial_distribution_refuses_regression_and_v1_reset(group):
    pending = apply(group)
    partial = apply(group, distribution(group, pending, "PARTIAL", seconds=601, paid=12, received={"b": 12}))
    mismatch = apply(group, distribution(group, pending, "PARTIAL", seconds=602, paid=11, received={"b": 11}))
    assert mismatch["status"] == "SUSPENSE" and not mismatch["receipt"]["reconciliation"]["statement_matches"]
    assert mismatch["receipt"]["reconciliation"]["distribution"] == partial["receipt"]["reconciliation"]["distribution"]
    assert cash(mismatch, "a", "SUSPENSE_UNRECONCILED") == 18
    assert cash(mismatch, "b", "CLEARING_UNSETTLED") == 12
    with pytest.raises(ValueError, match="cumulative"):
        apply(group, closure(group, pending, "SETTLED", seconds=603))
    assert read(group) == mismatch


def test_partial_default_requires_recorded_default_before_writeoff(group):
    pending = apply(group)
    invalid = apply(group, distribution(group, pending, "RESOLVED", seconds=601, paid=10,
                                      received={"b": 10}, written_off=20))
    assert invalid["status"] == "SUSPENSE" and cash(invalid, "a", "SUSPENSE_UNRECONCILED") == 30
    defaulted = apply(group, distribution(group, pending, "DEFAULTED", seconds=602, paid=10, received={"b": 10}))
    assert defaulted["status"] == "DEFAULTED" and cash(defaulted, "a", "SUSPENSE_UNRECONCILED") == 20
    final = apply(group, distribution(group, pending, "RESOLVED", seconds=603, paid=10,
                                    received={"b": 10}, returned=5, written_off=15))
    assert cash(final, "a") == 105 and cash(final, "a", "EXPENSE_WRITEOFF") == 15
    assert cash(final, "b") == 110 and cash(final, "c") == 100


@pytest.mark.parametrize("group", [True], indirect=True)
def test_external_head_detects_simultaneous_rollback_of_all_journals(group, tmp_path):
    pending = apply(group)
    roots = group[0]
    backups = []
    for i, root in enumerate(roots):
        path = root / "experiments.sqlite3"
        backup = tmp_path / f"prior-{i}.sqlite"
        with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        backups.append((path, backup))
    final = apply(group, closure(group, pending, "SETTLED"))
    packet = {"schema": pending["schema"], "operation": "READ", "owner_id": "owner", "mandate_id": "mandate", "clearing_id": "cycle"}
    expected = final["receipt_sha256"]
    assert paper_clearing.apply_paper_clearing(roots[0], packet, peer_roots=roots[1:], expected_group_head=expected) == final
    for path, backup in backups:
        with closing(sqlite3.connect(backup)) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)
    assert read(group) == pending
    with pytest.raises(ValueError, match="external.*head"):
        paper_clearing.apply_paper_clearing(roots[0], packet, peer_roots=roots[1:], expected_group_head=expected)


def test_stale_external_head_refuses_new_write_without_money_effect(group):
    pending = apply(group)
    partial = apply(group, distribution(group, pending, "PARTIAL", seconds=601, paid=12, received={"b": 12}))
    final = distribution(group, pending, "RESOLVED", seconds=602, paid=20, received={"b": 12, "c": 8}, returned=10)
    roots = group[0]
    with pytest.raises(ValueError, match="external.*head"):
        paper_clearing.apply_paper_clearing(roots[0], final, peer_roots=roots[1:], expected_group_head=pending["receipt_sha256"])
    assert read(group) == partial
    result = paper_clearing.apply_paper_clearing(roots[0], final, peer_roots=roots[1:], expected_group_head=partial["receipt_sha256"])
    assert result["status"] == "RESOLVED"


def test_cumulative_claims_must_conserve_all_principal_and_remain_bounded(group):
    pending = apply(group)
    invalid = apply(group, distribution(group, pending, "PARTIAL", seconds=601, paid=12, received={"b": 13}))
    assert not invalid["receipt"]["reconciliation"]["statement_matches"]
    assert cash(invalid, "a", "SUSPENSE_UNRECONCILED") == 30
    assert cash(invalid, "b", "CLEARING_UNSETTLED") == 0
    invalid = apply(group, distribution(group, pending, "RESOLVED", seconds=602, paid=21, received={"b": 21}, returned=9))
    assert not invalid["receipt"]["reconciliation"]["statement_matches"]
    assert read(group) == invalid


def test_external_checkpoint_cli_is_a_read_only_compare_and_swap(group, tmp_path, capsys):
    import json

    from gym.cli import main

    pending = apply(group)
    roots = group[0]
    packet = {"schema": pending["schema"], "operation": "READ", "owner_id": "owner", "mandate_id": "mandate", "clearing_id": "cycle"}
    path = tmp_path / "read.json"
    path.write_text(json.dumps(packet), encoding="utf-8")
    arguments = ["workbench", "paper-clearing", str(roots[0]), str(path), "--expected-clearing-head", pending["receipt_sha256"]]
    for root in roots[1:]:
        arguments.extend(("--peer-root", str(root)))
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out) == pending
