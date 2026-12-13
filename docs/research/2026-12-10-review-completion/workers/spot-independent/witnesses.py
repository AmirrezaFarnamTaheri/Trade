"""Independent public-API witnesses for /2 instrument preflight and native behavior."""

from datetime import timedelta

import pytest

from gym.services import persistent_paper as account
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_paper_instruments import versioned_decision, versioned_opening


def rows(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall()


@pytest.mark.parametrize("invalid", ["expires-before-settlement", "insufficient-fill-budget"])
def test_invalid_simulation_contract_does_not_strand_registered_account(tmp_path, monkeypatch, invalid):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: START)
    opening = versioned_opening()
    request = versioned_decision()
    if invalid == "expires-before-settlement":
        opening["instruments"][0]["effective_to"] = (START + timedelta(seconds=1)).isoformat()
        request["instruments"][0]["effective_to"] = opening["instruments"][0]["effective_to"]
    else:
        opening["instruments"][0]["rules"]["max_expected_partial_fills"] = 1
        request["instruments"][0]["rules"]["max_expected_partial_fills"] = 1
        request["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    root = tmp_path / "account"
    initial = account.initialize_paper_account(root, opening)
    before = rows(root)
    with pytest.raises(ValueError):
        account.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert account.read_paper_account(root, "case-1") == initial
    assert rows(root) == before, "Invalid /2 simulation left a registered operation that blocks this account"


def test_instrument_scale_matches_the_canonical_planner_bound_before_opening(tmp_path, monkeypatch):
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: START)
    opening = versioned_opening()
    opening["instruments"][0]["rules"]["base_exponent"] = 19
    with pytest.raises(ValueError, match="precision|exponent|scale"):
        account.initialize_paper_account(tmp_path / "account", opening)
    assert not (tmp_path / "account" / "experiments.sqlite3").exists()


def test_supported_eighteen_decimal_order_can_report_and_settle_all_admitted_fills(tmp_path, monkeypatch):
    from gym.services import paper_order_actions
    from tests.test_paper_order_actions import action, observe, settle, setup, submit

    opening = versioned_opening()
    opening["instruments"][0]["rules"]["base_exponent"] = 18
    root, clock, _ = setup(tmp_path, monkeypatch, opening)
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    value = action({})
    native = versioned_decision()
    native["instruments"] = opening["instruments"]
    native["markets"][0].update(bid="0.99", ask="1", bid_size="1000", ask_size="1000")
    native["proposals"][0]["target_weight"] = "0.1"
    native.update(request_id=value["request_id"], as_of=value["as_of"], expires_at=value["expires_at"])
    value["operation"] = {"type": "ADMIT", "decision": native, "replaces_order_id": None,
                          "lease_seconds": 60, "max_fill_events": 4}
    opened = paper_order_actions.apply_paper_order_action(root, value, evidence_root=tmp_path / "evidence")
    order, = opened["order_continuity"]["orders"]
    total, order_id = order["requested_quanta"], order["order_id"]
    assert 10**20 < total < 2 * 10**20
    first, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 10**20})
    filled, _ = submit(tmp_path, clock, first, {"type": "FILL", "order_id": order_id, "quantity_quanta": total - 10**20})
    terminal = observe(tmp_path, clock, filled, "TERMINAL", total)
    closed = settle(tmp_path, clock, terminal)
    assert not closed["pending_order_ids"]


def test_existing_native_observations_remain_usable_after_instrument_expiry(tmp_path, monkeypatch):
    from gym.services import paper_order_actions
    from tests.test_paper_order_actions import action, observe, settle, setup, submit

    opening = versioned_opening()
    opening["instruments"][0]["effective_to"] = (START + timedelta(seconds=1)).isoformat()
    root, clock, _ = setup(tmp_path, monkeypatch, opening)
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    value = action({})
    native = versioned_decision()
    native["instruments"] = opening["instruments"]
    native.update(request_id=value["request_id"], as_of=value["as_of"], expires_at=value["expires_at"])
    value["operation"] = {"type": "ADMIT", "decision": native, "replaces_order_id": None,
                          "lease_seconds": 60, "max_fill_events": 4}
    opened = paper_order_actions.apply_paper_order_action(root, value, evidence_root=tmp_path / "evidence")
    order, = opened["order_continuity"]["orders"]
    clock[0] += timedelta(seconds=1)
    filled, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order["order_id"], "quantity_quanta": 1000000})
    terminal = observe(tmp_path, clock, filled, "TERMINAL", 1000000)
    closed = settle(tmp_path, clock, terminal)
    assert not closed["pending_order_ids"]
    assert closed["report"]["account"]["lots"][0]["cost_basis_quanta"] == 100100000


def test_same_asset_different_scale_cannot_be_declared_as_spot_pair(tmp_path, monkeypatch):
    monkeypatch.setattr(account, "now_utc", lambda: START)
    opening = versioned_opening()
    instrument = opening["instruments"][0]
    instrument["symbol"] = "USDTUSDT"
    instrument["rules"].update(instrument_id="paper:USDTUSDT", base_asset="USDT", base_exponent=8)
    with pytest.raises(ValueError, match="distinct"):
        account.initialize_paper_account(tmp_path, opening)
    assert not (tmp_path / "experiments.sqlite3").exists()


def test_wrong_current_fee_cannot_register_new_instrument_decision(tmp_path, monkeypatch):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: START)
    root = tmp_path / "account"
    account.initialize_paper_account(root, versioned_opening())
    request = versioned_decision()
    request["markets"][0]["fee_rate"] = "0.0001"
    before = rows(root)
    with pytest.raises(ValueError, match="fee"):
        account.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert rows(root) == before
