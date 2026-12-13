from gym.services import paper_account_transfers as transfers
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_account_transfer_records import (
    FAMILY,
    RESULT,
    pending_transfers,
)
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)


def test_later_duplicate_marker_does_not_rewrite_historical_transfer_barrier(tmp_path, monkeypatch):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    pending = transfers.apply_paper_account_transfer(root, transfer_request(clock))
    settled = transfers.apply_paper_account_transfer(root, acknowledgement(clock))
    with ExperimentRegistry(root, store='demo') as registry:
        cutoff = registry.conn.execute('SELECT MAX(seq) FROM events').fetchone()[0]
        assert pending_transfers(registry, 'destination', through_seq=cutoff) == []
        registry.append('RESULT', settled['batch_id'], {'family':FAMILY,'record_type':RESULT,
            'request_sha256':settled['request_sha256'],'state_ids':{},'later_invalid_marker':True})
        assert pending_transfers(registry, 'destination') == [pending['batch_id']]
        assert pending_transfers(registry, 'destination', through_seq=cutoff) == []
