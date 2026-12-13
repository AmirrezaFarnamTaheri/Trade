"""Failures on either transfer leg leave both authoritative accounts intact."""

import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.services import paper_account_transfers as transfers
from gym.services import paper_treasury_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_paper_treasury_actions import balances


@pytest.mark.parametrize("account_id", ["case-1", "destination"])
def test_failure_after_either_state_insert_never_exposes_one_transfer_leg(tmp_path, monkeypatch, account_id):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    pending = transfers.apply_paper_account_transfer(root, transfer_request(clock))
    request = acknowledgement(clock)
    original, fired = ExperimentRegistry.append, [False]

    def interrupt(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("record_type") == "ACCOUNT_STATE" and body["account_id"] == account_id and not fired[0]:
            fired[0] = True
            raise KeyboardInterrupt("interrupted between paired state publications")
        return result

    monkeypatch.setattr(ExperimentRegistry, "append", interrupt)
    with pytest.raises(KeyboardInterrupt):
        transfers.apply_paper_account_transfer(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == pending["source"]
    assert persistent_paper.read_paper_account(root, "destination") == pending["destination"]
    recovered = transfers.apply_paper_account_transfer(root, request)
    assert balances(recovered["destination"])["USDT", "ASSET_AVAILABLE", ""] == 110000001
    assert recovered["source"]["revision"] == recovered["destination"]["revision"] == 3


def test_lost_publication_acknowledgement_returns_complete_historical_pair(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    request = transfer_request(clock)
    original, fired = ExperimentRegistry.__init__, [False]

    class LostCommit:
        def __init__(self, conn):
            self.conn = conn

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def commit(self):
            self.conn.commit()
            row = self.conn.execute("SELECT 1 FROM events WHERE json_extract(body,'$.record_type')='ACCOUNT_TRANSFER_RESULT'").fetchone()
            if row and not fired[0]:
                fired[0] = True
                raise KeyboardInterrupt("lost return after both states committed")

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.conn = LostCommit(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", initialize)
    with pytest.raises(KeyboardInterrupt):
        transfers.apply_paper_account_transfer(root, request)
    monkeypatch.setattr(transfers, "_simulate_side", lambda *args: pytest.fail("replayed committed financial effect"))
    clock[0] -= timedelta(seconds=2)
    result = transfers.apply_paper_account_transfer(root, request)
    assert result["source"]["revision"] == result["destination"]["revision"] == 2


def test_concurrent_exact_requests_settle_the_pair_once(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    transfers.apply_paper_account_transfer(root, transfer_request(clock))
    request = acknowledgement(clock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: transfers.apply_paper_account_transfer(root, request), range(2)))
    assert results[0] == results[1]
    assert balances(results[0]["destination"])["USDT", "ASSET_AVAILABLE", ""] == 110000001


@pytest.mark.parametrize("side", ["source", "destination"])
def test_pending_pair_blocks_other_operations_but_allows_explicit_return(tmp_path, monkeypatch, side):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    initial = transfer_request(clock)
    pending = transfers.apply_paper_account_transfer(root, initial)
    request = acknowledgement(clock, outcome="RETURNED")
    action = {"schema": "tradinggym-paper-treasury-action/1", "request_id": "unrelated-action",
              "owner_id": initial["owner_id"], **initial[side], "expected_account_revision": 2,
              "as_of": request["as_of"], "expires_at": request["expires_at"],
              "max_fact_age_seconds": 60, "facts": request[side + "_facts"],
              "operation": {"type": "SET_RESERVE", "treasury": pending[side]["treasury"]["contract"],
                            "reason_ref": "unrelated"}}
    with pytest.raises(ValueError, match="unfinished"):
        paper_treasury_actions.apply_paper_treasury_action(root, action)
    request["source_facts"]["status"] = "FROZEN"
    request["destination_facts"]["status"] = "FROZEN"
    result = transfers.apply_paper_account_transfer(root, request)
    assert balances(result["source"])["USDT", "ASSET_AVAILABLE", ""] == 999999998


def test_single_account_acknowledgement_cannot_bypass_the_destination_leg(tmp_path, monkeypatch):
    from gym.domain.paper_account_transfers import source_request

    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    pending = transfers.apply_paper_account_transfer(root, transfer_request(clock))
    ack = acknowledgement(clock)
    with pytest.raises(ValueError, match="paired account action"):
        paper_treasury_actions.apply_paper_treasury_action(root, source_request(ack))
    assert persistent_paper.read_paper_account(root, "case-1") == pending["source"]
    assert persistent_paper.read_paper_account(root, "destination") == pending["destination"]


def test_unfinished_pair_rejects_changed_inputs_clock_rollback_and_runtime_change(tmp_path, monkeypatch):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    request = transfer_request(clock)
    original = transfers._simulate_side
    monkeypatch.setattr(transfers, "_simulate_side", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        transfers.apply_paper_account_transfer(root, request)
    monkeypatch.setattr(transfers, "_simulate_side", original)
    changed = copy.deepcopy(request)
    changed["operation"]["amount"] = "101"
    with pytest.raises(ValueError, match="bound to different inputs"):
        transfers.apply_paper_account_transfer(root, changed)
    clock[0] -= timedelta(seconds=1)
    with pytest.raises(ValueError, match="receipt cutoff"):
        transfers.apply_paper_account_transfer(root, request)
    clock[0] += timedelta(seconds=1)
    identity = transfers._engine_identity
    monkeypatch.setattr(transfers, "_engine_identity", lambda: {"manifest_sha256": "0" * 64})
    with pytest.raises(ValueError, match="registered source and runtime"):
        transfers.apply_paper_account_transfer(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination
    monkeypatch.setattr(transfers, "_engine_identity", identity)
    result = transfers.apply_paper_account_transfer(root, request)
    assert result["source"]["revision"] == 2


def test_net_settlement_rolls_back_both_states_and_exact_retry_recovers(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import net_request

    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    request = net_request(clock)
    original = ExperimentRegistry.append
    def interrupt(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("record_type") == "ACCOUNT_STATE" and body["account_id"] == "destination":
            raise KeyboardInterrupt("interrupted net settlement")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(ExperimentRegistry, "append", interrupt)
        with pytest.raises(KeyboardInterrupt, match="interrupted net settlement"):
            transfers.apply_paper_account_transfer(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination
    other = net_request(clock, 2, source_revision=1, destination_revision=1)
    other["transfer_id"] = "different-netting-set"
    with pytest.raises(ValueError, match="unfinished"):
        transfers.apply_paper_account_transfer(root, other)
    result = transfers.apply_paper_account_transfer(root, request)
    assert balances(result["destination"])["USDT", "ASSET_AVAILABLE", ""] == 10999997
    assert transfers.apply_paper_account_transfer(root, request) == result


def test_net_settlement_read_rejects_counterpart_without_exact_native_effect(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import net_request

    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    request = net_request(clock)
    original = transfers._simulate_side

    def corrupt_destination(batch, side, previous):
        if side == "destination":
            current, _, _, _ = original(batch, side, previous)
            # Model a forged completion: the planned treasury state and receipt
            # are intact, but the second native journal never received cash.
            return current, previous["financial_journal_snapshot"], previous["report"]["account"], []
        return original(batch, side, previous)

    with monkeypatch.context() as patch:
        patch.setattr(transfers, "_simulate_side", corrupt_destination)
        # Bypass the publisher's ordinary final verification only in this test
        # to construct the invalid append-only record set.
        patch.setattr(transfers, "_response", lambda *args: None)
        transfers.apply_paper_account_transfer(root, request)
    with pytest.raises(ValueError, match="financial effect"):
        persistent_paper.read_paper_account(root, "case-1")
