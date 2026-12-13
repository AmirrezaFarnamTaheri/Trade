"""A normal native completion remains visible through the stricter shared reader."""

from gym.services import paper_controller_cycle as cycles
from gym.services import paper_workspace as desk
from gym.services import persistent_paper as accounts
from witnesses import ACCOUNT, acquire, event_rows, fixture, workspace_request


def test_normal_completed_native_operation_is_retained_and_read_only(tmp_path, monkeypatch):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    _, cycle = acquire(root, evidence, tmp_path)
    cycles.execute_controller_cycle(root, cycle["id"])
    native = accounts.read_paper_account(root, ACCOUNT)
    before = event_rows(root)
    workspace = desk.paper_workspace(root, workspace_request())
    controller, = workspace["accounts"][0]["controller_activity"]["controllers"]
    recorded = controller["latest_cycle"]
    assert recorded["state"] == "COMPLETED" and recorded["native_revision"] == 2
    assert recorded["native_state_id"] == native["state_id"]
    assert recorded["native_request_id"] == native["request_id"] == "controller-" + cycle["id"][:48]
    assert recorded["native_status"] == native["report"]["status"] == "NO_ACTION"
    assert controller["process_liveness"] == "NOT_INFERRED_FROM_RECEIPTS"
    assert event_rows(root) == before and accounts.read_paper_account(root, ACCOUNT) == native
