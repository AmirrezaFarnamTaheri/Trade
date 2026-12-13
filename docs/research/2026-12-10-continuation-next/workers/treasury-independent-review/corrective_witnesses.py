"""Direct checks of corrected branches, using only the reviewer's own fixtures."""

import copy
from datetime import timedelta

import pytest
from gym.domain.strategy import digest
from gym.services import paper_treasury_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from witnesses import (
    AT,
    HOLD,
    acknowledge,
    cash,
    initialize,
    initiate,
    opening,
    request,
    stored,
)


@pytest.mark.parametrize("field", ["owner_id", "mandate_id", "account_id"])
def test_fully_bound_report_still_rejects_foreign_scope(tmp_path, monkeypatch, field):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    source = stored(root)[0]
    changed = copy.deepcopy(source["treasury_state"])
    changed["contract"]["minimum_buffer"] = "50"
    changed["contract"]["liabilities"][0]["amount"] = "250"
    value = request(clock, 1, {"type": "SET_RESERVE", "treasury": changed["contract"], "reason_ref": "review:foreign"})
    value[field] = "foreign-" + field
    identity = digest({"request": value, "store": "demo"})
    with ExperimentRegistry(root, store="demo") as registry:
        registration = registry.append("EXPERIMENT", source["id"], {"family": persistent_paper.FAMILY,
            "record_type": "TREASURY_ACTION", "account_id": value["account_id"], "request_id": value["request_id"],
            "request": value, "request_sha256": identity, "previous_state_id": source["id"],
            "previous_revision": 1, "consumed_at": clock[0].isoformat(), "planned_treasury_sha256": digest(changed)})
        record = {key: copy.deepcopy(item) for key, item in source.items() if key not in ("id", "kind", "parent", "store", "recorded_at")}
        record["report"].update(request_sha256=identity, consumed_at=clock[0].isoformat())
        record.update(revision=2, previous_state_id=source["id"], request_id=value["request_id"],
                      decision_as_of=clock[0].isoformat(), treasury_state=changed, treasury_state_sha256=digest(changed),
                      report_sha256=digest(record["report"]))
        registry.append("PORTFOLIO_CHECKPOINT", registration["id"], record)
    with pytest.raises(ValueError, match="scope|mandate"):
        persistent_paper.read_paper_account(root, "review-account")


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
@pytest.mark.parametrize("vintage", ["OLDER", "CONFLICTING"])
def test_acknowledgement_drains_cash_without_overwriting_newer_access(tmp_path, monkeypatch, outcome, vintage):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 1, initiate("pending", "120", "1")))
    freeze = request(clock, 2, {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:freeze"})
    freeze["facts"]["status"] = "FROZEN"
    frozen = paper_treasury_actions.apply_paper_treasury_action(root, freeze)
    value = request(clock, 3, acknowledge("pending", "120", clock[0], outcome))
    old_at = AT + timedelta(seconds=1 if vintage == "OLDER" else 2)
    value["facts"].update(observed_at=old_at.isoformat(), known_at=old_at.isoformat())
    settled = paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert settled["treasury"]["access"] == frozen["treasury"]["access"]
    assert not settled["pending_treasury_movements"]
    assert cash(settled, "ASSET_IN_TRANSIT", "paper-treasury:pending") == 0
    assert cash(settled, "RESERVATION_HOLD", HOLD) == (180_000_000 if outcome == "SETTLED" else 300_000_000)
    assert cash(settled, "ASSET_AVAILABLE") == 699_000_000


def test_identical_facts_do_not_gain_more_time_from_larger_later_freshness_budget(tmp_path, monkeypatch):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    operation = {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:access"}
    value = request(clock, 1, operation)
    value["max_fact_age_seconds"] = 2
    first = paper_treasury_actions.apply_paper_treasury_action(root, value)
    repeated = request(clock, 2, operation)
    repeated["facts"] = copy.deepcopy(value["facts"])
    repeated["max_fact_age_seconds"] = 86400
    second = paper_treasury_actions.apply_paper_treasury_action(root, repeated)
    assert second["treasury"]["access"] == first["treasury"]["access"]
