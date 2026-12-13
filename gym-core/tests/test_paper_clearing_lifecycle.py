"""Clearing evidence and cash custody are independent of simulated finality."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ObservedFactCommand,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from gym.domain.paper_clearing_lifecycle import (
    STATEMENT_SCHEMA,
    clearing_step,
    match_statement,
    statement_bytes,
)
from gym.domain.paper_instruments import cash_scale
from gym.domain.strategy import digest

AT = datetime(2026, 12, 13, tzinfo=UTC)
POSITIONS = [dict(node_id=key, net_payable_quanta=pay, net_receivable_quanta=receive, fee_quanta=fee)
             for key, pay, receive, fee in (("a", 30, 0, 2), ("b", 0, 20, 3), ("c", 0, 10, 4))]


def origin(key):
    return {"plan": {"clearing_venue_id": "venue", "asset": "USDT"}, "positions": POSITIONS,
            "venue_public_key": key.public_key().public_bytes_raw().hex(), "initiated_at": AT.isoformat(),
            "settlement_due_at": (AT + timedelta(minutes=1)).isoformat()}


def statement(source, key, status="SETTLED", *, second=61):
    at = (AT + timedelta(seconds=second)).isoformat()
    body = {"schema": STATEMENT_SCHEMA, "statement_id": f"statement-{second}", "clearing_sha256": digest(source),
            "venue_id": "venue", "asset": "USDT", "observed_at": at, "known_at": at, "status": status,
            "positions": [{"account_id": row["node_id"],
                           "paid_quanta": row["net_payable_quanta"] if status != "RETURNED" else 0,
                           "received_quanta": row["net_receivable_quanta"] if status == "SETTLED" else 0,
                           "fee_quanta": row["fee_quanta"]} for row in POSITIONS]}
    return body, key.sign(statement_bytes(body)).hex()


def reconcile(source, key, status="SETTLED", *, before="PENDING", prior=None, second=61):
    body, signature = statement(source, key, status, second=second)
    at = AT + timedelta(seconds=second)
    return match_statement(source, before, prior, body, signature, at, at)


@pytest.mark.parametrize("status", ["SETTLED", "RETURNED", "DEFAULTED", "UNMATCHED"])
def test_signed_statement_matches_only_exact_terminal_outcomes(status):
    key = Ed25519PrivateKey.generate()
    result = reconcile(origin(key), key, status)
    assert result["status"] == ("SUSPENSE" if status == "UNMATCHED" else status)
    assert result["statement_matches"] == (status in ("SETTLED", "RETURNED"))


@pytest.mark.parametrize("mutation", ["missing", "wrong-fee", "wrong-principal", "unknown-account"])
def test_signed_mismatch_never_releases_credit(mutation):
    key = Ed25519PrivateKey.generate()
    source = origin(key)
    body, _ = statement(source, key)
    if mutation == "missing":
        body["positions"].pop()
    elif mutation == "wrong-fee":
        body["positions"][0]["fee_quanta"] = 0
    elif mutation == "wrong-principal":
        body["positions"][0]["paid_quanta"] = 29
    else:
        body["positions"][0]["account_id"] = "foreign"
    at = AT + timedelta(seconds=61)
    result = match_statement(source, "PENDING", None, body, key.sign(statement_bytes(body)).hex(), at, at)
    assert result["status"] == "SUSPENSE" and not result["statement_matches"]
    assert result["differences"]


@pytest.mark.parametrize("mutation", ["wrong-key", "wrong-venue", "wrong-asset", "wrong-batch", "duplicate", "future", "invalid-int"])
def test_reconciliation_rejects_untrusted_or_invalid_statement(mutation):
    key = Ed25519PrivateKey.generate()
    source = origin(key)
    body, _ = statement(source, key)
    if mutation == "wrong-key":
        key = Ed25519PrivateKey.generate()
    elif mutation == "wrong-venue":
        body["venue_id"] = "other"
    elif mutation == "wrong-asset":
        body["asset"] = "USD"
    elif mutation == "wrong-batch":
        body["clearing_sha256"] = "0" * 64
    elif mutation == "duplicate":
        body["positions"].append(body["positions"][0])
    elif mutation == "future":
        body["known_at"] = (AT + timedelta(seconds=62)).isoformat()
    else:
        body["positions"][0]["paid_quanta"] = True
    at = AT + timedelta(seconds=61)
    with pytest.raises(ValueError):
        match_statement(source, "PENDING", None, body, key.sign(statement_bytes(body)).hex(), at, at)


def test_default_requires_due_clock_and_writeoff_requires_default():
    key = Ed25519PrivateKey.generate()
    source = origin(key)
    with pytest.raises(ValueError, match="deadline"):
        reconcile(source, key, "DEFAULTED", second=59)
    with pytest.raises(ValueError, match="default"):
        reconcile(source, key, "WRITTEN_OFF")
    assert reconcile(source, key, "WRITTEN_OFF", before="DEFAULTED")["status"] == "WRITTEN_OFF"
    assert reconcile(source, key, "UNMATCHED", before="DEFAULTED")["status"] == "DEFAULTED"


def test_later_evidence_can_resolve_suspense_but_cannot_reopen_completion():
    key = Ed25519PrivateKey.generate()
    source = origin(key)
    prior, _ = statement(source, key, "UNMATCHED")
    with pytest.raises(ValueError, match="advance"):
        reconcile(source, key, prior=prior, before="SUSPENSE")
    assert reconcile(source, key, prior=prior, before="SUSPENSE", second=62)["status"] == "SETTLED"
    with pytest.raises(ValueError, match="closed"):
        reconcile(source, key, before="SETTLED", second=62)


@pytest.mark.parametrize("asset", ["USDT", "USD", "IRR", "TMN"])
@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED", "WRITTEN_OFF"])
def test_native_lifecycle_conserves_principal_fees_and_suspense(tmp_path, asset, outcome):
    scale = cash_scale(asset)
    store = FinancialStore(tmp_path / "ledger.sqlite")
    scopes = {row["node_id"]: LedgerScope(FinancialEnvironment.PAPER, "paper", row["node_id"]) for row in POSITIONS}
    for key, available in (("a", 32), ("b", 3), ("c", 4)):
        store.commit_transaction(AccountingTransaction(scopes[key], "opening", "OPENING", transfer(
            scale, available, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE)), committed_at=AT)
    identity = "a" * 64
    before = "NEW"
    for ordinal, after in enumerate(("PENDING", "SUSPENSE", "DEFAULTED", outcome)):
        for row in POSITIONS:
            scope = scopes[row["node_id"]]
            balances = FinancialStore.scope_snapshot(store.path, scope).balances
            steps = clearing_step(scale, row, identity, before, after, balances)
            if steps:
                step, = steps
                key = f"clearing-{ordinal}-{row['node_id']}"
                tx = AccountingTransaction(scope, key, step.kind, step.postings, origin_frame_id=identity)
                at = AT + timedelta(seconds=ordinal)
                command = (ObservedFactCommand(tx, key, b"signed-evidence", at) if step.acknowledged else
                           ProposalAdmissionCommand(tx, store.scope_sequence(scope)))
                store.commit_transaction(command, committed_at=at)
        before = after
        if after == "PENDING":
            assert store.balance(scopes["a"], LedgerAccount(scale, AccountClass.ASSET_IN_TRANSIT, "paper-clearing:" + identity)) == 30
            assert all(store.balance(scope, LedgerAccount(scale, AccountClass.ASSET_AVAILABLE)) == 0 for scope in scopes.values())
        if after == "SUSPENSE":
            assert store.balance(scopes["a"], LedgerAccount(scale, AccountClass.SUSPENSE_UNRECONCILED, "paper-clearing:" + identity)) == 30
    expected = {"SETTLED": [0, 20, 10], "RETURNED": [30, 0, 0], "WRITTEN_OFF": [0, 0, 0]}[outcome]
    assert [store.balance(scope, LedgerAccount(scale, AccountClass.ASSET_AVAILABLE)) for scope in scopes.values()] == expected
    assert [store.balance(scope, LedgerAccount(scale, AccountClass.EXPENSE_TRANSFER)) for scope in scopes.values()] == [2, 3, 4]
    assert store.balance(scopes["a"], LedgerAccount(scale, AccountClass.EXPENSE_WRITEOFF)) == (30 if outcome == "WRITTEN_OFF" else 0)
    for scope in scopes.values():
        for cls in (AccountClass.ASSET_IN_TRANSIT, AccountClass.SUSPENSE_UNRECONCILED):
            assert store.balance(scope, LedgerAccount(scale, cls, "paper-clearing:" + identity)) == 0
    assert sum(store.balance(scope, LedgerAccount(scale, AccountClass.EQUITY_EXTERNAL_FLOW)) for scope in scopes.values()) == 0
    store.verify()


def test_missing_or_extra_custody_is_not_silently_spent():
    scale = cash_scale("USDT")
    position = POSITIONS[0]
    with pytest.raises(ValueError, match="prefund"):
        clearing_step(scale, position, "a" * 64, "NEW", "PENDING", ((LedgerAccount(scale, AccountClass.ASSET_AVAILABLE), 31),))
    with pytest.raises(ValueError, match="custody"):
        clearing_step(scale, position, "a" * 64, "PENDING", "SETTLED", ())
