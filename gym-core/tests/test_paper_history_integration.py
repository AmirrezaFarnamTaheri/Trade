"""Paged native history remains usable by account-bound research and paired transfers."""

from gym.services import paper_account_transfers, persistent_paper
from gym.services import portfolio_horizon_review as horizons
from gym.services.paper_history_storage import migrate_paper_history
from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_portfolio_horizon_review import advance, setup


def migrate(root, account_id, revision=1):
    return migrate_paper_history(root, {
        "schema": "tradinggym-paper-history-migration/1", "request_id": f"migrate-{account_id}",
        "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": account_id,
        "expected_account_revision": revision})


def test_paged_horizon_review_publishes_reads_retries_and_inspects_without_account_mutation(tmp_path, monkeypatch):
    root, _, request, clock = setup(tmp_path, monkeypatch)
    migrate(root, "case-1")
    latest = advance(root, clock)
    request["expected_account_revision"] = 2
    request["as_of"] = clock["at"].isoformat()
    saved = horizons.assess_portfolio_horizons(root, request)
    assert horizons.read_portfolio_horizon_review(root, saved["record_id"]) == saved
    assert horizons.assess_portfolio_horizons(root, request) == saved
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        registry.conn.execute("BEGIN")
        history = persistent_paper._history(registry, "case-1")
        activity = horizons.horizon_activity(registry, history, clock["at"])
    assert activity["matches_current_revision"] and activity["observational_only"]
    assert persistent_paper.read_paper_account(root, "case-1") == latest


def test_paged_paired_transfer_terminal_states_clear_both_native_pending_barriers(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    migrate(root, "case-1")
    migrate(root, "destination")
    initiation = transfer_request(clock)
    pending = paper_account_transfers.apply_paper_account_transfer(root, initiation)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        assert persistent_paper.pending_account_operations(registry, "destination") == [pending["batch_id"]]
    completion = acknowledgement(clock)
    settled = paper_account_transfers.apply_paper_account_transfer(root, completion)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        for account_id in ("case-1", "destination"):
            assert persistent_paper.pending_account_operations(registry, account_id) == []
    assert paper_account_transfers.apply_paper_account_transfer(root, completion) == settled
    assert paper_account_transfers.apply_paper_account_transfer(root, initiation) == pending


def test_paged_net_settlement_retains_both_account_histories_and_no_barrier(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import net_request

    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    for account_id in ("case-1", "destination"):
        migrate(root, account_id)
    request = net_request(clock)
    result = paper_account_transfers.apply_paper_account_transfer(root, request)
    for side in ("source", "destination"):
        state = result[side]
        assert state["report"]["financial_journal"]["format"] == "SQLITE3_PAGESET_V1"
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
        with ReadOnlyExperimentRegistry(root, store="demo") as registry:
            assert persistent_paper.pending_account_operations(registry, state["account_id"]) == []
    assert paper_account_transfers.apply_paper_account_transfer(root, request) == result
