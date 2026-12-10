"""A treasury observation cannot turn existing reserves or inventory into spendable cash."""

import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Inexact, Rounded, localcontext

import pytest

from gym.domain.model import iso
from gym.domain.paper_treasury_reassessment import SCHEMA, validate_request
from gym.services import experiment_registry
from gym.services import paper_treasury_reassessment as monitor
from gym.services import persistent_paper as accounts
from gym.services import persistent_paper_decisions as decisions
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import treasury


def request():
    at = START + timedelta(minutes=1)
    return {"schema": SCHEMA, "request_id": "treasury-1", "owner_id": "declared-owner",
        "mandate_id": "research-mandate", "account_id": "case-1", "expected_account_revision": 1,
        "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=5)), "max_fact_age_seconds": 60,
        "facts": {**treasury(), "status": "ACTIVE", "access_expires_at": None,
                  "observed_at": iso(at - timedelta(seconds=30)), "known_at": iso(at - timedelta(seconds=15)),
                  "evidence_ref": "declared:current-obligations"}}


def setup(tmp_path, monkeypatch, *, cash="1000", positions=()):
    monkeypatch.setattr(accounts, "now_utc", lambda: START)
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START)
    monkeypatch.setattr(monitor, "now_utc", lambda: START + timedelta(minutes=1))
    root = tmp_path / "account"
    initial = accounts.initialize_paper_account(root, {**opening(), "opening_cash": cash,
        "opening_positions": list(positions), "treasury": treasury()})
    value = request()
    return root, initial, value, lambda: monitor.reassess_paper_treasury(root, value)


def assessment_count(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.family')=?",
                                     (monitor.FAMILY,)).fetchone()[0]


def test_fully_reserved_cash_has_no_backing_shortfall_even_when_payment_ladder_cannot_spend_it(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch, cash="300")
    result = run()
    report = result["report"]
    assert report["protected_treasury_quote_quanta"] == report["required_reserve_quanta"] == 300000000
    assert report["physical_cash_backing_quanta"] == 300000000
    assert report["physical_cash_backing_shortfall_quanta"] == report["additional_reserve_needed_quanta"] == 0
    assert report["canonical_available_quote_quanta"] == 0
    assert report["available_cash_ladder"]["baseline"]["liabilities"][0]["remaining_quanta"] == 200000000
    assert "PHYSICAL_CASH_BACKING_SHORTFALL" not in report["findings"]
    assert report["financial_account_updated"] is report["reservation_changed"] is report["treasury_payments_executed"] is False
    assert accounts.read_paper_account(root, "case-1") == initial
    assert run() == result and assessment_count(root) == 1


def test_changed_liabilities_report_exact_gap_without_inventory_liquidation(tmp_path, monkeypatch):
    position = {"symbol": "BTCUSDT", "quantity": "100", "cost_basis_quote": "50000"}
    root, initial, value, run = setup(tmp_path, monkeypatch, positions=(position,))
    value["facts"]["minimum_buffer"] = "150"
    value["facts"]["liabilities"][0]["amount"] = "900.000001"
    report = run()["report"]
    assert report["required_reserve_quanta"] == 1050000001
    assert report["reserve_delta_quanta"] == 750000001
    assert report["physical_cash_backing_quanta"] == 1000000000
    assert report["physical_cash_backing_shortfall_quanta"] == 50000001
    assert report["additional_reservation_accessible_cash_gap_quanta"] == 50000001
    assert report["incremental_buffer_in_available_cash_quanta"] == 50000000
    assert report["inventory_used_as_cash"] is False
    assert accounts.read_paper_account(root, "case-1") == initial


@pytest.mark.parametrize("status,expiry", [("FROZEN", None), ("ACTIVE", iso(START))])
def test_access_failure_is_separate_from_existing_physical_backing(tmp_path, monkeypatch, status, expiry):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    value["facts"].update(status=status, access_expires_at=expiry)
    report = run()["report"]
    assert report["physical_cash_backing_shortfall_quanta"] == 0
    assert report["access_available_at_cutoff"] is False
    assert report["currently_accessible_available_quanta"] == 0
    assert "ACCOUNT_ACCESS_UNAVAILABLE" in report["findings"]
    assert accounts.read_paper_account(root, "case-1") == initial


def test_expiring_access_at_liability_due_date_is_not_treated_as_permanent_cash_access(tmp_path, monkeypatch):
    _, _, value, run = setup(tmp_path, monkeypatch)
    value["facts"]["access_expires_at"] = iso(START + timedelta(minutes=15))
    report = run()["report"]
    assert report["access_available_at_cutoff"] is True
    assert report["physical_cash_backing_shortfall_quanta"] == 0
    assert report["available_cash_ladder"]["baseline"]["feasible_on_declared_deadlines"] is False


def test_reduced_obligations_report_surplus_without_releasing_original_hold(tmp_path, monkeypatch):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    value["facts"].update(minimum_buffer="25", liabilities=[])
    report = run()["report"]
    assert report["reserve_delta_quanta"] == -275000000
    assert report["reserve_surplus_review_only_quanta"] == 275000000
    assert report["protected_treasury_quote_quanta"] == 300000000
    assert accounts.read_paper_account(root, "case-1") == initial


@pytest.mark.parametrize("patch,match", [({"expected_account_revision": 2}, "stale expected"),
    ({"owner_id": "other-owner"}, "account mandate"), ({"mandate_id": "different"}, "account mandate")])
def test_revision_and_mandate_mismatch_leave_history_untouched(tmp_path, monkeypatch, patch, match):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    value.update(patch)
    with pytest.raises(ValueError, match=match):
        run()
    assert assessment_count(root) == 0 and accounts.read_paper_account(root, "case-1") == initial


def test_fact_clocks_and_later_consumption_cannot_refresh_an_old_snapshot(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    invalid = copy.deepcopy(value)
    invalid["facts"]["known_at"] = iso(START + timedelta(minutes=2))
    with pytest.raises(ValueError, match="future, inverted"):
        validate_request(invalid)
    monkeypatch.setattr(monitor, "now_utc", lambda: START + timedelta(minutes=2))
    with pytest.raises(ValueError, match="stale at native consumption"):
        run()
    assert assessment_count(root) == 0


def test_new_assessment_cannot_rewind_an_earlier_assessment_cutoff(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    saved = run()
    older = copy.deepcopy(value)
    older.update(request_id="backdated", as_of=iso(START + timedelta(seconds=45)))
    with pytest.raises(ValueError, match="precedes authoritative"):
        monitor.reassess_paper_treasury(root, older)
    assert run() == saved and assessment_count(root) == 1


def test_new_assessment_cannot_precede_prior_native_consumption_even_with_a_later_as_of(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(monitor, "now_utc", lambda: START + timedelta(seconds=90))
    original = run()
    newer = copy.deepcopy(value)
    newer.update(request_id="clock-rollback", as_of=iso(START + timedelta(seconds=75)))
    newer["facts"].update(observed_at=iso(START + timedelta(seconds=60)), known_at=newer["as_of"])
    monkeypatch.setattr(monitor, "now_utc", lambda: START + timedelta(seconds=80))
    with pytest.raises(ValueError, match="precedes authoritative"):
        monitor.reassess_paper_treasury(root, newer)
    assert run() == original and assessment_count(root) == 1


def test_exact_old_assessment_survives_later_financial_revision(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    saved = run()
    source_fixture(tmp_path / "evidence")
    later = START + timedelta(minutes=2)
    monkeypatch.setattr(accounts, "now_utc", lambda: later)
    change = decision()
    change.update(as_of=iso(later), proposals=[])
    change["markets"][0].update(observed_at=iso(later), available_at=iso(later))
    state = accounts.persistent_paper_decision(root, change, evidence_root=tmp_path / "evidence")
    assert state["revision"] == 2
    monkeypatch.setattr(monitor, "now_utc", lambda: START + timedelta(days=1))
    assert run() == saved and assessment_count(root) == 1
    changed = copy.deepcopy(value)
    changed["facts"]["minimum_buffer"] = "50"
    with pytest.raises(ValueError, match="bound to different"):
        monitor.reassess_paper_treasury(root, changed)


def test_pending_canonical_decision_is_visible_without_replaying_or_hiding_it(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    monkeypatch.setattr(decisions, "_simulate", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        accounts.persistent_paper_decision(root, decision(), evidence_root=tmp_path / "evidence")
    report = run()["report"]
    assert len(report["pending_decision_ids"]) == 1
    assert accounts.read_paper_account(root, "case-1") == initial


def test_concurrent_exact_observations_record_once_and_conflicting_reuse_refuses(tmp_path, monkeypatch):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: run(), range(2)))
    assert first == second and assessment_count(root) == 1
    value["facts"]["liabilities"][0]["amount"] = "201"
    with pytest.raises(ValueError, match="different facts"):
        run()
    assert accounts.read_paper_account(root, "case-1") == initial


def test_missing_account_does_not_create_a_research_store(tmp_path):
    root = tmp_path / "absent"
    with pytest.raises(ValueError, match="existing regular"):
        monitor.reassess_paper_treasury(root, request())
    assert not root.exists()


def test_assessment_append_failure_rolls_back_without_changing_canonical_account(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    append = ExperimentRegistry.append
    interrupted = False

    def fail_after_append(self, kind, parent, body):
        nonlocal interrupted
        record = append(self, kind, parent, body)
        if body.get("family") == monitor.FAMILY and not interrupted:
            interrupted = True
            raise KeyboardInterrupt("injected before assessment commit")
        return record

    monkeypatch.setattr(ExperimentRegistry, "append", fail_after_append)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert assessment_count(root) == 0
    assert accounts.read_paper_account(root, "case-1") == initial
    result = run()
    assert run() == result and assessment_count(root) == 1


def test_lost_assessment_commit_acknowledgement_recovers_without_recomputing(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    initialize = ExperimentRegistry.__init__
    interrupted = False

    class LostAcknowledgement:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def commit(self):
            nonlocal interrupted
            self.connection.commit()
            terminal = self.connection.execute("SELECT 1 FROM events WHERE json_extract(body,'$.family')=?",
                                                (monitor.FAMILY,)).fetchone()
            if terminal and not interrupted:
                interrupted = True
                raise KeyboardInterrupt("lost assessment commit acknowledgement")

    def wrap(self, *args, **kwargs):
        initialize(self, *args, **kwargs)
        self.conn = LostAcknowledgement(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", wrap)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert assessment_count(root) == 1
    monkeypatch.setattr(monitor, "treasury_projection", lambda *_: pytest.fail("committed assessment was recomputed"))
    result = run()
    assert run() == result and assessment_count(root) == 1
    assert accounts.read_paper_account(root, "case-1") == initial


def test_research_namespace_does_not_reuse_another_namespaces_account(tmp_path, monkeypatch):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="not initialized"):
        monitor.reassess_paper_treasury(root, value, store="live")
    assert assessment_count(root) == 0
    assert accounts.read_paper_account(root, "case-1") == initial


def test_adverse_decimal_context_cannot_change_exact_cash_assessment(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    value["facts"]["liabilities"][0]["amount"] = "200.000001"
    expected = run()["report"]
    hostile = copy.deepcopy(value)
    hostile["request_id"] = "hostile-context"
    with localcontext() as context:
        context.prec = 3
        context.Emax, context.Emin = 2, -2
        context.traps[Inexact] = context.traps[Rounded] = True
        actual = monitor.reassess_paper_treasury(root, hostile)["report"]
    assert actual == expected
