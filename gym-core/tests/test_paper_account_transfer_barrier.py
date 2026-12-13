"""Unlinked terminal markers cannot complete a paired transfer lifecycle."""

from datetime import timedelta

import pytest

from gym.services import paper_account_transfers, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from tests.test_decision_workflow import source_fixture
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_persistent_paper import decision

FAMILY = "PERSISTENT_CANONICAL_PAPER_V1"


@pytest.mark.parametrize("marker_family", ["UNRELATED_RESEARCH", FAMILY])
def test_unlinked_terminal_marker_cannot_clear_destination_barrier(tmp_path, monkeypatch, marker_family):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    initial = paper_account_transfers.apply_paper_account_transfer(root, transfer_request(clock))
    ack = acknowledgement(clock)
    with ExperimentRegistry(root, store="demo") as registry:
        stray = registry.append("RESEARCH_NOTES", None, {"family": FAMILY, "record_type": "ACCOUNT_TRANSFER",
            "initial_batch_id": initial["batch_id"], "request": ack})
        registry.append("RESEARCH_NOTES", stray["id"], {"family": marker_family,
            "record_type": "ACCOUNT_TRANSFER_RESULT", "state_ids": {}})
    source_fixture(tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    value = decision()
    value.update(request_id="destination-while-pair-pending", expected_account_revision=2,
                 as_of=clock[0].isoformat())
    value["mandate"]["account_id"] = "destination"
    with pytest.raises(ValueError, match="unfinished|paired|registration"):
        persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "destination") == initial["destination"]
