"""Independent cross-layer review of controller admission and treasury interleaving."""

from datetime import timedelta

import pytest

from gym.services import paper_controller_cycle as cycles
from gym.services import persistent_paper
from gym.services.paper_controller_inputs import publish_controller_input
from tests.support import START
from tests.test_decision_workflow import proposal
from tests.test_paper_controller import run, setup
from tests.test_paper_controller_contracts import envelope


@pytest.mark.parametrize("expiry", ["SOURCE_AGE", "PERMISSION"])
def test_prepared_without_native_registration_revalidates_source_permission_at_execution(tmp_path, monkeypatch, expiry):
    root, initial, plan, clock, _ = setup(tmp_path, monkeypatch)
    plan["max_cycles"] = 1
    if expiry == "SOURCE_AGE":
        plan["source_max_age_seconds"] = 1
    else:
        for path in (tmp_path / "inbox").iterdir():
            path.unlink()
        source = envelope()
        source["decision"]["proposals"] = [proposal()]
        source["rights"]["expires_at"] = (START + timedelta(seconds=1)).isoformat()
        publish_controller_input(tmp_path / "inbox", source)
    native = cycles.persistent_paper_decision
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *a, **k: (_ for _ in ()).throw(OSError("before native registration")))
    paused = run(root, plan, tmp_path)
    assert paused["state"] == "RUN_FAILED"
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    monkeypatch.setattr(cycles, "persistent_paper_decision", native)
    clock[0] += timedelta(seconds=2)
    resumed = run(root, plan, tmp_path)
    assert persistent_paper.read_paper_account(root, "case-1") == initial, (
        "A prepared but never registered native operation must not bypass expired source permission/freshness")
    assert resumed["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
