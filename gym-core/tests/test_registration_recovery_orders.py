"""Registration recovery across commit orders (R1).

The experiment registry and the trial ledger are separate databases, so a matched comparison writes
to two stores that cannot commit together. These cases interrupt the real flow at each order the
plan names - before the registry write, after the registry write, after the ledger commit, and
before the receipt is published - and require that a restart converges exactly once.

A retry reuses the same attempt identifiers, so recovery must never raise the counted denominators.
"""

from datetime import timedelta

import pytest

from gym.domain.strategy import digest
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.prospective_comparisons import (
    evaluate_comparison,
    reconcile_comparison_receipts,
    register_comparison,
)
from gym.services.research_receipts import (
    ReceiptState,
    begin_registration,
    fail_registration,
    pending_receipts,
    read_receipt,
    reconcile_receipts,
)
from gym.services.trial_ledger import TrialLedger
from tests.support import START

NOW = START - timedelta(minutes=1)


def request():
    return {
        "symbol": "BTCUSDT",
        "candidates": [
            {"strategy": "ema-trend", "params": {"fast": 2, "slow": 3}},
            {"strategy": "ema-trend", "params": {"fast": 3, "slow": 5}},
        ],
        "selection_end": (START - timedelta(hours=1)).isoformat(),
        "test_from": START.isoformat(),
        "test_to": (START + timedelta(minutes=40)).isoformat(),
        "resolution": "1min",
        "cash": "1000",
        "fee_rate": "0.001",
        "trial_budget": 3,
    }


def attempts(root):
    with TrialLedger(root) as ledger:
        return ledger.conn.execute("SELECT COUNT(*) FROM trial_attempts").fetchone()[0]


def only_comparison_receipt(root):
    receipt, = pending_receipts(root, kind="comparison")
    return receipt


def test_a_matched_registration_publishes_one_finalized_receipt(tmp_path):
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        frozen = register_comparison(registry, request(), now=NOW)

    receipt = read_receipt(tmp_path, digest(frozen["configuration"]))
    assert receipt.state is ReceiptState.FINALIZED
    assert receipt.kind == "comparison"
    assert receipt.attempts_recorded == 2
    assert attempts(tmp_path) == 2
    assert pending_receipts(tmp_path) == ()


def test_an_interruption_before_the_registry_write_leaves_a_visible_receipt(tmp_path, monkeypatch):
    def interrupt(self, *args, **kwargs):
        raise RuntimeError("interrupted before the registry write")

    with monkeypatch.context() as patch:
        patch.setattr(ExperimentRegistry, "append", interrupt)
        with ExperimentRegistry(tmp_path, store="demo") as registry:
            with pytest.raises(RuntimeError, match="interrupted before the registry write"):
                register_comparison(registry, request(), now=NOW)

    assert only_comparison_receipt(tmp_path).state is ReceiptState.PENDING
    assert attempts(tmp_path) == 0

    with ExperimentRegistry(tmp_path, store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone() == (0,)
        reconciled = reconcile_comparison_receipts(registry)

    assert [row["state"] for row in reconciled] == [ReceiptState.FAILED.value]
    assert reconciled[0]["reason"] == "DANGLING_ATTEMPT_WITHOUT_REGISTRATION"
    assert attempts(tmp_path) == 0


def test_a_ledger_commit_without_its_registry_commit_is_reported_not_hidden(tmp_path, monkeypatch):
    """The exact window the receipt exists for: durable attempts, no registration behind them."""
    native = TrialLedger.record_group

    def commit_then_die(self, **kwargs):
        native(self, **kwargs)
        raise RuntimeError("interrupted after the ledger commit")

    with monkeypatch.context() as patch:
        patch.setattr(TrialLedger, "record_group", commit_then_die)
        with ExperimentRegistry(tmp_path, store="demo") as registry:
            with pytest.raises(RuntimeError, match="interrupted after the ledger commit"):
                register_comparison(registry, request(), now=NOW)

    receipt = only_comparison_receipt(tmp_path)
    assert receipt.state is ReceiptState.PENDING
    assert attempts(tmp_path) == 2, "the ledger is append-only; the attempts stay"

    with ExperimentRegistry(tmp_path, store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone() == (0,)
        reconciled = reconcile_comparison_receipts(registry)

    assert [row["state"] for row in reconciled] == [ReceiptState.FAILED.value]
    assert reconciled[0]["reason"] == "DANGLING_ATTEMPT_WITHOUT_REGISTRATION"

    # A retry reuses the same attempt identifiers, so recovery does not count the trials twice.
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        register_comparison(registry, request(), now=NOW)

    converged = read_receipt(tmp_path, receipt.evaluation_id)
    assert converged.state is ReceiptState.FINALIZED
    assert converged.attempts_recorded == 2
    assert attempts(tmp_path) == 2


def test_an_interruption_before_publication_converges_with_its_exact_attempt_count(tmp_path, monkeypatch):
    def interrupt(*args, **kwargs):
        raise RuntimeError("interrupted before publication")

    with monkeypatch.context() as patch:
        patch.setattr("gym.services.prospective_comparisons.finalize_registration", interrupt)
        with ExperimentRegistry(tmp_path, store="demo") as registry:
            with pytest.raises(RuntimeError, match="interrupted before publication"):
                register_comparison(registry, request(), now=NOW)

    assert only_comparison_receipt(tmp_path).state is ReceiptState.PENDING

    with ExperimentRegistry(tmp_path, store="demo") as registry:
        assert registry.conn.execute(
            "SELECT COUNT(*) FROM events WHERE kind='PROSPECTIVE_COMPARE'").fetchone() == (1,)
        reconciled = reconcile_comparison_receipts(registry)

    assert [row["state"] for row in reconciled] == [ReceiptState.FINALIZED.value]
    assert reconciled[0]["attempts_recorded"] == 2
    assert attempts(tmp_path) == 2


def test_a_comparison_reconcile_never_touches_an_evaluation_receipt(tmp_path):
    """Both flows share one receipt directory, so a pass must stay inside its own flow."""
    other = "b" * 64
    begin_registration(tmp_path, other)

    with ExperimentRegistry(tmp_path, store="demo") as registry:
        register_comparison(registry, request(), now=NOW)
        assert reconcile_comparison_receipts(registry) == ()

    assert read_receipt(tmp_path, other).state is ReceiptState.PENDING

    # The evaluation flow still claims it, so the receipt was filtered rather than lost.
    reconciled = reconcile_receipts(
        tmp_path,
        has_registration=lambda key: False,
        has_attempt=lambda key: False,
        record_attempt=lambda key: pytest.fail("an attempt cannot be recorded without a registration"),
        kind="evaluation",
    )
    assert [row.evaluation_id for row in reconciled] == [other]
    assert reconciled[0].state is ReceiptState.FAILED


def test_evaluation_refuses_a_comparison_whose_receipt_failed(tmp_path):
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        frozen = register_comparison(registry, request(), now=NOW)
        fail_registration(tmp_path, digest(frozen["configuration"]), "DANGLING_ATTEMPT_WITHOUT_REGISTRATION")

        with pytest.raises(ValueError, match="registration receipt is unresolved: "
                                              "DANGLING_ATTEMPT_WITHOUT_REGISTRATION"):
            evaluate_comparison(registry, frozen["id"], None, now=START + timedelta(hours=2))
