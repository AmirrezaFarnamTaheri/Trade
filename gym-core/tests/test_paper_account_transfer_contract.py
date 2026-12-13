"""Invalid paired transfer declarations cannot reserve or create account cash."""

import copy
from datetime import timedelta

import pytest

from gym.services import paper_account_transfers as transfers
from gym.services import persistent_paper
from tests.support import START
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_paper_treasury_actions import records
from tests.test_persistent_paper import opening


@pytest.mark.parametrize("change", [
    {"owner_id": "foreign-owner"}, {"asset": "TMN"},
    {"source": {"account_id": "case-1", "mandate_id": "foreign-mandate", "expected_account_revision": 1}},
    {"destination": {"account_id": "missing", "mandate_id": "declared-mandate", "expected_account_revision": 1}},
    {"destination": {"account_id": "case-1", "mandate_id": "declared-mandate", "expected_account_revision": 1}},
    {"operation": {"type": "INITIATE", "amount": "1000", "fee": "0.000001"}},
    {"operation": {"type": "INITIATE", "amount": "0.0000001", "fee": "0"}},
    {"operation": {"type": "INITIATE", "amount": "-1", "fee": "0"}},
    {"operation": {"type": "INITIATE", "amount": "1", "fee": "-1"}},
])
def test_invalid_initial_instructions_leave_both_accounts_and_journal_unchanged(tmp_path, monkeypatch, change):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    value = transfer_request(clock)
    value.update(copy.deepcopy(change))
    before = records(root)
    with pytest.raises(ValueError):
        transfers.apply_paper_account_transfer(root, value)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination


@pytest.mark.parametrize("side", ["source", "destination"])
@pytest.mark.parametrize("mode", ["frozen", "stale", "future", "expired-access", "old-revision"])
def test_both_participants_need_current_admissible_initial_facts(tmp_path, monkeypatch, side, mode):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    value = transfer_request(clock)
    facts = value[side + "_facts"]
    if mode == "frozen":
        facts["status"] = "FROZEN"
    elif mode == "stale":
        clock[0] += timedelta(seconds=61)
    elif mode == "future":
        facts["known_at"] = (clock[0] + timedelta(seconds=1)).isoformat()
    elif mode == "expired-access":
        facts["access_expires_at"] = value["as_of"]
    else:
        value[side]["expected_account_revision"] = 2
    before = records(root)
    with pytest.raises(ValueError):
        transfers.apply_paper_account_transfer(root, value)
    assert records(root) == before


def test_fresh_cutoff_must_follow_later_destination_publication(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    clock[0] = START + timedelta(seconds=20)
    persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "late-destination",
        "initialization_id": "late-opening", "opening_cash": "10", "opening_positions": []})
    request = transfer_request(clock, 1)
    request["destination"]["account_id"] = "late-destination"
    clock[0] = START + timedelta(seconds=21)
    before = records(root)
    with pytest.raises(ValueError, match="account availability"):
        transfers.apply_paper_account_transfer(root, request)
    assert records(root) == before


@pytest.mark.parametrize("change", ["amount", "destination", "source", "owner", "early-observation"])
def test_acknowledgement_is_bound_to_exact_original_pair(tmp_path, monkeypatch, change):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    pending = transfers.apply_paper_account_transfer(root, transfer_request(clock))
    value = acknowledgement(clock)
    if change == "amount":
        value["operation"]["acknowledgement"]["amount"] = "99"
    elif change in ("destination", "source"):
        value[change]["account_id"] = "other-account"
    elif change == "owner":
        value["owner_id"] = "other-owner"
    else:
        value["operation"]["acknowledgement"]["observed_at"] = START.isoformat()
    before = records(root)
    with pytest.raises(ValueError):
        transfers.apply_paper_account_transfer(root, value)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == pending["source"]
    assert persistent_paper.read_paper_account(root, "destination") == pending["destination"]


def test_acknowledgement_cannot_manufacture_an_uninitiated_deposit(tmp_path, monkeypatch):
    root, clock, _, destination = setup_accounts(tmp_path, monkeypatch)
    request = acknowledgement(clock, source_revision=1, destination_revision=1)
    before = records(root)
    with pytest.raises(ValueError, match="registered initiation"):
        transfers.apply_paper_account_transfer(root, request)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "destination") == destination


def test_completed_transfer_identity_cannot_be_recycled_or_acknowledged_twice(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    transfers.apply_paper_account_transfer(root, transfer_request(clock))
    result = transfers.apply_paper_account_transfer(root, acknowledgement(clock))
    before = records(root)
    for request in (transfer_request(clock, 3), acknowledgement(clock, 3)):
        with pytest.raises(ValueError):
            transfers.apply_paper_account_transfer(root, request)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "destination") == result["destination"]


@pytest.mark.parametrize("fault", ["expired", "future", "frozen", "reserve", "receiver-fee", "reuse"])
def test_net_settlement_rejects_invalid_agreement_access_or_unfunded_cash(tmp_path, monkeypatch, fault):
    from tests.test_paper_account_transfers import net_request

    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    value = net_request(clock)
    if fault == "expired":
        value["operation"]["agreement"]["expires_at"] = value["as_of"]
    elif fault == "future":
        value["operation"]["agreement"]["known_at"] = value["expires_at"]
    elif fault == "frozen":
        value["destination_facts"]["status"] = "FROZEN"
    elif fault == "reserve":
        value["operation"]["amount"] = "1001"
        value["operation"]["reverse_amount"] = "1"
    elif fault == "receiver-fee":
        value["operation"]["reverse_fee"] = "11"
    else:
        first = transfers.apply_paper_account_transfer(root, value)
        source, destination = first["source"], first["destination"]
        value = net_request(clock, 2)
    before = records(root)
    with pytest.raises(ValueError):
        transfers.apply_paper_account_transfer(root, value)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination


@pytest.mark.parametrize("ids", [[], [f"movement-{i}" for i in range(33)], "movement-1", None, ["movement-1", "movement-1"]])
def test_batch_pending_netting_rejects_unbounded_or_nonunique_selection(ids):
    from gym.domain.paper_account_transfers import validate_request
    from tests.test_paper_account_transfers import net_request

    request = net_request([START])
    request.update(schema="tradinggym-paper-account-transfer/6", journal_scope="SAME_JOURNAL")
    request["operation"].update(type="NET_PENDING", source_movement_ids=ids, destination_movement_ids=["movement-2"])
    with pytest.raises(ValueError, match="pending reciprocal"):
        validate_request(request)
