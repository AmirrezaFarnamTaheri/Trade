"""Persistent canonical paper balances, recovery and no implicit recapitalization."""

import copy

import pytest

from gym.domain.persistent_paper import (
    ACCOUNT_SCHEMA,
    SCHEMA,
    validate_decision,
    validate_opening,
)
from gym.services.persistent_paper_snapshots import (
    account_projection,
    capture_journal,
    opening_journal,
    restore_journal,
)
from tests.support import START
from tests.test_decision_workflow import request as isolated_request


def opening():
    return {"schema": ACCOUNT_SCHEMA, "initialization_id": "starting-account", "owner_id": "declared-owner",
            "mandate_id": "research-mandate", "account_id": "case-1", "venue_id": "paper", "quote_asset": "USDT",
            "opened_at": START.isoformat(), "opening_cash": "1000", "opening_positions": []}


def decision():
    value = isolated_request()
    value.update(schema=SCHEMA, expected_account_revision=1)
    del value["mandate"]["opening_cash"]
    return value


def test_opening_requires_exact_declared_scope_quanta_and_basis():
    validate_opening(opening())
    mutations = [lambda x: x.update(venue_id="wallex"), lambda x: x.update(opening_cash="0.0000001"),
                 lambda x: x.update(opening_cash="0"), lambda x: x.update(owner_id=""),
                 lambda x: x.update(opening_positions=[{"symbol": "BTCUSDT", "quantity": "1"}]),
                 lambda x: x.update(opening_positions=[{"symbol": "SOLUSDT", "quantity": "1", "cost_basis_quote": "1"}]),
                 lambda x: x.update(opening_positions=[{"symbol": "BTCUSDT", "quantity": "0", "cost_basis_quote": "1"}])]
    for mutate in mutations:
        value = opening()
        mutate(value)
        with pytest.raises(ValueError):
            validate_opening(value)
    value = opening()
    value.update(opening_cash="0", opening_positions=[{"symbol": "BTCUSDT", "quantity": "1.25", "cost_basis_quote": "100"}])
    validate_opening(value)


def test_continuation_rejects_cash_reset_and_requires_predecessor():
    value = decision()
    validate_decision(value)
    for change in ({"expected_account_revision": True}, {"expected_account_revision": 0},
                   {"expected_account_revision": 128}, {"schema": ACCOUNT_SCHEMA}):
        with pytest.raises(ValueError):
            validate_decision({**value, **change})
    value["mandate"]["opening_cash"] = "2000"
    with pytest.raises(ValueError, match="reset"):
        validate_decision(value)


def test_opening_snapshot_rebuilds_cash_positions_and_cost_basis(tmp_path):
    value = opening()
    value["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "1.25", "cost_basis_quote": "100"}]
    store, scope = opening_journal(tmp_path / "working.db", value)
    artifact = capture_journal(store, scope, tmp_path / "snapshot.db")
    state = restore_journal(artifact, "case-1", tmp_path / "restored.db")
    assert state.head.seq == 1 and state.scope_seq == 1 and state.reconciliation_breaks == 0
    projection = account_projection(tmp_path / "restored.db", "case-1")
    balances = {(row["asset"], row["class"]): int(row["quanta"]) for row in projection["balances"]}
    assert balances[("USDT", "ASSET_AVAILABLE")] == 1000000000
    assert balances[("BTC", "ASSET_AVAILABLE")] == 125000000
    assert projection["lots"][0]["cost_basis_quanta"] == 100000000
    assert projection["lots"][0]["open_quanta"] == 125000000
    assert projection["funded_authority"] is False
    bad = copy.deepcopy(artifact)
    bad["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="identity"):
        restore_journal(bad, "case-1", tmp_path / "wrong.db")
    with pytest.raises(ValueError, match="scope"):
        restore_journal(artifact, "other-account", tmp_path / "other.db")


def test_initialization_is_once_and_readback_verifies_the_canonical_state(tmp_path, monkeypatch):
    from gym.services import persistent_paper as workflow

    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    value = opening()
    initial = workflow.initialize_paper_account(tmp_path, value)
    assert initial == workflow.initialize_paper_account(tmp_path, value)
    assert initial == workflow.read_paper_account(tmp_path, value["account_id"])
    assert initial["revision"] == 1 and initial["previous_state_id"] is None
    changed = {**value, "opening_cash": "2000"}
    with pytest.raises(ValueError, match="different declared inputs"):
        workflow.initialize_paper_account(tmp_path, changed)
    with pytest.raises(ValueError, match="not initialized"):
        workflow.read_paper_account(tmp_path, "unrelated")
    with pytest.raises(ValueError, match="not initialized"):
        workflow.read_paper_account(tmp_path, "case-1", store="live")
