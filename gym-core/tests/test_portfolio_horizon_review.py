"""Public account-bound horizon scenarios preserve native capital and identity."""

import copy
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services import experiment_registry
from gym.services import persistent_paper as accounts
from gym.services import portfolio_horizon_review as review
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import treasury


def mark(asset):
    return {"asset": asset, "bid_quote": "100", "ask_quote": "100", "observed_at": iso(START),
            "available_at": iso(START), "source_ref": "declared:book"}


def objective(key, rank, purpose="STRATEGIC"):
    return {"objective_id": key, "purpose": purpose, "min_horizon_seconds": 60,
            "max_horizon_seconds": 366 * 86400, "priority_rank": rank, "max_entry_quote_quanta": 1000000000}


def proposal(key, asset, objective_id, quantity, *, signal="ENTRY", value="20", horizon=86400):
    return {"proposal_id": key, "strategy_id": "declared-strategy", "objective_id": objective_id,
            "asset": asset, "signal": signal, "quantity_quanta": quantity, "fee_quote_quanta": 0,
            "horizon_seconds": horizon, "expected_net_wealth_quote": value,
            "observed_at": iso(START), "available_at": iso(START), "basis": "declared:unqualified-scenario"}


def request():
    return {"schema": "tradinggym-portfolio-horizon-review/1", "request_id": "horizon-1",
            "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
            "expected_account_revision": 1, "as_of": iso(START + timedelta(seconds=1)),
            "expires_at": iso(START + timedelta(minutes=10)), "max_mark_age_seconds": 60,
            "max_proposal_age_seconds": 60, "minimum_cash_quanta": 0,
            "max_entry_quote_quanta": 1000000000, "max_gross_exposure_quote_quanta": 1000000000,
            "marks": [mark("BTC"), mark("ETH")],
            "objectives": [objective("long-term", 3), objective("tactical", 5, "TACTICAL")],
            "proposals": [proposal("long-entry", "ETH", "long-term", 600000000),
                          proposal("fast-entry", "BTC", "tactical", 200000000, horizon=60)]}


def setup(tmp_path, monkeypatch, *, positions=(), initial=None):
    clock = {"at": START}
    for module in (accounts, experiment_registry, review):
        monkeypatch.setattr(module, "now_utc", lambda: clock["at"])
    root = tmp_path / "account"
    initial = accounts.initialize_paper_account(root, {**(initial or opening()), "treasury": treasury(),
        "opening_positions": list(positions)})
    clock["at"] += timedelta(seconds=1)
    return root, initial, request(), clock


def test_ranked_horizons_share_only_available_native_cash_without_account_effect(tmp_path, monkeypatch):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    receipt = review.assess_portfolio_horizons(root, value)
    report = receipt["report"]
    assert report["selected_proposal_ids"] == ["long-entry"]
    assert {row["proposal_id"]: row["status"] for row in report["items"]} == {
        "long-entry": "SELECTED_ENTRY_SCENARIO", "fast-entry": "WAIT_AVAILABLE_CASH"}
    assert report["resources"]["native_available_quote_quanta"] == "700000000"
    assert report["resources"]["protected_treasury_quote_quanta"] == "300000000"
    assert report["resources"]["remaining_scenario_cash_quanta"] == "100000000"
    assert report["source_account"]["state_id"] == initial["state_id"]
    assert report["strategy_qualification_granted"] is report["financial_account_updated"] is False
    assert report["order_submitted"] is report["promotion_authority"] is False
    assert accounts.read_paper_account(root, "case-1") == initial
    assert review.assess_portfolio_horizons(root, value) == receipt


@pytest.mark.parametrize("change, expected", [
    ({"minimum_cash_quanta": 600000000}, "WAIT_AVAILABLE_CASH"),
    ({"max_entry_quote_quanta": 199999999}, "WAIT_TOTAL_ENTRY_BUDGET"),
    ({"max_gross_exposure_quote_quanta": 199999999}, "WAIT_GROSS_EXPOSURE_CAP"),
])
def test_fixed_cash_entry_and_risk_caps_are_independent(tmp_path, monkeypatch, change, expected):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    value["proposals"] = [proposal("entry", "BTC", "tactical", 200000000)]
    value.update(change)
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["items"][0]["status"] == expected
    assert not report["selected_proposal_ids"]
    assert accounts.read_paper_account(root, "case-1") == initial


def test_objective_budget_and_fees_cannot_borrow_other_objectives_capital(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    value["objectives"][0]["max_entry_quote_quanta"] = 599999999
    value["proposals"][1]["fee_quote_quanta"] = 501000000
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert [row["status"] for row in report["items"]] == ["WAIT_OBJECTIVE_ENTRY_BUDGET", "WAIT_AVAILABLE_CASH"]
    assert report["resources"]["remaining_scenario_cash_quanta"] == "700000000"


@pytest.mark.parametrize("cash_requirement, risk_cap, expected", [
    (800000000, 1000000000, "WAIT_AVAILABLE_CASH"),
    (600000000, 600000000, "WAIT_GROSS_EXPOSURE_CAP"),
])
def test_unexecuted_exit_cannot_fund_entry_or_reduce_existing_risk(tmp_path, monkeypatch, cash_requirement, risk_cap, expected):
    root, initial, value, _ = setup(tmp_path, monkeypatch,
        positions=[{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}])
    value["proposals"] = [proposal("exit", "BTC", "long-term", 100000000, signal="EXIT"),
                          proposal("entry", "ETH", "tactical", cash_requirement)]
    value["max_gross_exposure_quote_quanta"] = risk_cap
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["selected_proposal_ids"] == ["exit"]
    assert report["items"][1]["status"] == expected
    assert report["resources"]["initial_gross_exposure_quote_quanta"] == "100000000"
    assert report["resources"]["risk_test_gross_exposure_quote_quanta"] == "100000000"
    assert report["projected_exit_proceeds_used_as_cash"] is False
    assert accounts.read_paper_account(root, "case-1") == initial


def test_opposing_horizon_intents_do_not_liquidate_a_protected_hold(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch,
        positions=[{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}])
    value["proposals"] = [proposal("preserve", "BTC", "long-term", 0, signal="HOLD"),
                          proposal("exit", "BTC", "tactical", 100000000, signal="EXIT")]
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert not report["selected_proposal_ids"]
    assert all(row["status"] == "WAIT_CONFLICTING_ASSET_INTENT" for row in report["items"])


def test_repeated_entry_preserves_existing_holding_and_exit_requires_available_quantity(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch,
        positions=[{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}])
    value["proposals"] = [proposal("repeat", "BTC", "long-term", 100000000),
                          proposal("unheld-exit", "ETH", "tactical", 100000000, signal="EXIT")]
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert [row["status"] for row in report["items"]] == ["PRESERVE_ALREADY_HELD", "WAIT_AVAILABLE_HOLDING"]
    assert report["resources"]["selected_entry_quote_quanta"] == "0"


def test_unknown_held_exposure_cannot_be_treated_as_zero_for_new_entry(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch,
        positions=[{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}])
    value["marks"] = [mark("ETH")]
    value["proposals"] = [proposal("entry", "ETH", "long-term", 100000000)]
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["items"][0]["status"] == "WAIT_UNKNOWN_HOLDING_EXPOSURE"
    assert report["resources"]["initial_gross_exposure_quote_quanta"] is None
    assert report["resources"]["missing_mark_assets"] == ["BTC"]


def test_fractional_quote_cost_rounds_up_to_a_native_cash_quantum(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    value["marks"][0].update(bid_quote="0.000001", ask_quote="0.000001")
    value["proposals"] = [proposal("dust-entry", "BTC", "long-term", 1)]
    value["max_entry_quote_quanta"] = value["max_gross_exposure_quote_quanta"] = 1
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["selected_proposal_ids"] == ["dust-entry"]
    assert report["items"][0]["scenario_principal_quote_quanta"] == "1"
    assert report["resources"]["selected_entry_quote_quanta"] == "1"
    assert report["scenario_basis"].endswith("NOT_EXECUTION_FEASIBILITY")


def test_native_capital_time_rank_is_deterministic_and_never_duplicates_an_asset(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    value["proposals"] = [proposal("long", "BTC", "long-term", 100000000, horizon=86400),
                          proposal("short", "BTC", "long-term", 100000000, horizon=60)]
    first = review.assess_portfolio_horizons(root, value)["report"]
    value["request_id"] = "reordered"
    value["proposals"].reverse()
    second = review.assess_portfolio_horizons(root, value)["report"]
    assert first["items"] == second["items"]
    assert first["selected_proposal_ids"] == ["short"]
    assert first["items"][1]["status"] == "WAIT_DUPLICATE_ASSET_INTENT"


def test_negative_value_stale_intent_and_out_of_objective_horizon_abstain(tmp_path, monkeypatch):
    root, _, value, clock = setup(tmp_path, monkeypatch)
    value["proposals"] = [proposal("negative", "BTC", "long-term", 100000000, value="-1"),
                          proposal("stale", "ETH", "tactical", 100000000)]
    value["max_proposal_age_seconds"] = 1
    value["proposals"][0].update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]))
    clock["at"] += timedelta(seconds=1)
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert {row["proposal_id"]: row["status"] for row in report["items"]} == {
        "negative": "WAIT_NONPOSITIVE_DECLARED_VALUE", "stale": "WAIT_STALE_PROPOSAL"}
    value.update(request_id="unrouted", as_of=iso(clock["at"]))
    value["proposals"] = [proposal("outside", "BTC", "long-term", 100000000, horizon=60)]
    value["max_proposal_age_seconds"] = 60
    value["objectives"][0]["min_horizon_seconds"] = 3600
    assert review.assess_portfolio_horizons(root, value)["report"]["items"][0]["status"] == "WAIT_OBJECTIVE_HORIZON"


@pytest.mark.parametrize("change, error", [
    ({"owner_id": "foreign-owner"}, "mandate"),
    ({"mandate_id": "foreign-mandate"}, "mandate"),
    ({"expected_account_revision": 2}, "revision"),
    ({"as_of": iso(START - timedelta(seconds=1))}, "cutoff"),
])
def test_foreign_or_stale_account_context_cannot_publish(tmp_path, monkeypatch, change, error):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    value.update(change)
    with pytest.raises(ValueError, match=error):
        review.assess_portfolio_horizons(root, value)
    assert accounts.read_paper_account(root, "case-1") == initial


def test_exact_retry_survives_expiry_while_conflicting_identity_and_new_stale_marks_fail(tmp_path, monkeypatch):
    root, initial, value, clock = setup(tmp_path, monkeypatch)
    saved = review.assess_portfolio_horizons(root, value)
    clock["at"] += timedelta(days=1)
    assert review.assess_portfolio_horizons(root, value) == saved
    changed = copy.deepcopy(value)
    changed["max_entry_quote_quanta"] += 1
    with pytest.raises(ValueError, match="different inputs"):
        review.assess_portfolio_horizons(root, changed)
    clock["at"] = START + timedelta(seconds=61)
    changed = {**value, "request_id": "stale-marks"}
    with pytest.raises(ValueError, match="stale at actual"):
        review.assess_portfolio_horizons(root, changed)
    assert accounts.read_paper_account(root, "case-1") == initial


def test_concurrent_identical_requests_have_one_recoverable_receipt(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: review.assess_portfolio_horizons(root, value), range(2)))
    assert outcomes[0] == outcomes[1]
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.family')=?",
                                     (review.FAMILY,)).fetchone()[0] == 1


def test_empty_existing_journal_is_unchanged_when_review_fails(tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    journal = root / "experiments.sqlite3"
    with sqlite3.connect(journal) as conn:
        conn.execute("PRAGMA user_version=0")
    before = journal.read_bytes()
    with pytest.raises(ValueError, match="initialized"):
        review.assess_portfolio_horizons(root, request())
    assert journal.read_bytes() == before
    assert sorted(path.name for path in root.iterdir()) == ["experiments.sqlite3"]


def advance(root, clock):
    evidence = root.parent / "evidence"
    source_fixture(evidence)
    clock["at"] += timedelta(seconds=1)
    value = decision()
    value.update(as_of=iso(clock["at"]))
    value["markets"][0].update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]))
    return accounts.persistent_paper_decision(root, value, evidence_root=evidence)


def test_original_receipt_remains_readable_after_account_advance_and_expiry(tmp_path, monkeypatch):
    root, initial, value, clock = setup(tmp_path, monkeypatch)
    receipt = review.assess_portfolio_horizons(root, value)
    current = advance(root, clock)
    clock["at"] += timedelta(days=1)
    assert review.read_portfolio_horizon_review(root, receipt["record_id"]) == receipt
    assert review.assess_portfolio_horizons(root, value) == receipt
    assert receipt["report"]["source_account"]["state_id"] == initial["state_id"]
    assert accounts.read_paper_account(root, "case-1") == current


def test_saved_receipt_cannot_claim_an_observation_before_its_parent_account_existed(tmp_path, monkeypatch):
    root, _, value, clock = setup(tmp_path, monkeypatch)
    latest = advance(root, clock)
    value.update(expected_account_revision=latest["revision"], as_of=iso(clock["at"]))
    receipt = review.assess_portfolio_horizons(root, value)
    with ExperimentRegistry(root, store="demo") as registry:
        original = registry.read(receipt["record_id"])
        body = {key: copy.deepcopy(item) for key, item in original.items()
                if key not in {"id", "kind", "parent", "store", "recorded_at", "events"}}
        body["request_id"] = body["request"]["request_id"] = "forged-snapshot"
        body["previous_review_id"] = original["id"]
        body["request_sha256"] = digest({"request": body["request"], "store": "demo"})
        body["observed_registry_seq"] = 1
        registry.append("RESEARCH_NOTES", original["parent"], body)
    with pytest.raises(ValueError, match="registry snapshot"):
        review.assess_portfolio_horizons(root, body["request"])


def test_versioned_native_scale_determines_new_asset_entry_without_eight_decimal_assumption(tmp_path, monkeypatch):
    from tests.test_paper_instruments import versioned_opening

    root, initial, value, _ = setup(tmp_path, monkeypatch, initial=versioned_opening())
    value["marks"] = [mark("SOL")]
    value["proposals"] = [proposal("sol-entry", "SOL", "long-term", 1500000)]
    value["proposals"][0]["fee_quote_quanta"] = 150003
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["selected_proposal_ids"] == ["sol-entry"]
    assert report["items"][0]["atomic_exponent"] == 6
    assert report["items"][0]["scenario_principal_quote_quanta"] == "150000000"
    assert report["resources"]["selected_entry_quote_quanta"] == "150150003"
    assert accounts.read_paper_account(root, "case-1") == initial


def test_pinned_fee_envelope_cannot_be_replaced_by_a_lower_scenario_declaration(tmp_path, monkeypatch):
    from tests.test_paper_instruments import versioned_opening

    root, _, value, _ = setup(tmp_path, monkeypatch, initial=versioned_opening())
    value["marks"] = [mark("SOL")]
    value["proposals"] = [proposal("sol-entry", "SOL", "long-term", 1500000)]
    value["proposals"][0]["fee_quote_quanta"] = 150002
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["items"][0]["status"] == "WAIT_PINNED_FEE_ENVELOPE"
    assert report["items"][0]["minimum_pinned_fee_quote_quanta"] == "150003"


def test_expired_native_instrument_terms_allow_hold_review_but_no_new_entry_scenario(tmp_path, monkeypatch):
    from tests.test_paper_instruments import versioned_opening

    root, _, value, clock = setup(tmp_path, monkeypatch, initial=versioned_opening())
    clock["at"] = START + timedelta(days=1)
    value.update(as_of=iso(clock["at"]), expires_at=iso(clock["at"] + timedelta(minutes=10)))
    value["marks"] = [{**mark("SOL"), "observed_at": iso(clock["at"]), "available_at": iso(clock["at"])}]
    value["proposals"] = [proposal("expired", "SOL", "long-term", 1000000)]
    value["proposals"][0].update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]), fee_quote_quanta=100003)
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["items"][0]["status"] == "WAIT_INSTRUMENT_UNAVAILABLE"
    assert report["resources"]["unavailable_instrument_assets"] == ["SOL"]


def test_destination_pending_transfer_blocks_entry_and_old_receipt_retains_barrier_after_settlement(tmp_path, monkeypatch):
    from gym.services.paper_account_transfers import apply_paper_account_transfer
    from tests.test_paper_account_transfers import (
        acknowledgement,
        setup_accounts,
        transfer_request,
    )

    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(review, "now_utc", lambda: clock[0])
    pending = apply_paper_account_transfer(root, transfer_request(clock))
    value = request()
    value.update(account_id="destination", expected_account_revision=2, as_of=iso(clock[0]))
    value["proposals"] = [proposal("small-entry", "BTC", "long-term", 5000000)]
    receipt = review.assess_portfolio_horizons(root, value)
    assert receipt["report"]["items"][0]["status"] == "WAIT_NATIVE_ACCOUNT_STATE"
    assert receipt["report"]["pending_operation_ids"] == [pending["batch_id"]]
    latest = apply_paper_account_transfer(root, acknowledgement(clock))
    assert review.read_portfolio_horizon_review(root, receipt["record_id"]) == receipt
    fresh = {**value, "request_id": "after-settlement", "expected_account_revision": 3, "as_of": iso(clock[0])}
    result = review.assess_portfolio_horizons(root, fresh)["report"]
    assert result["selected_proposal_ids"] == ["small-entry"]
    assert not result["pending_operation_ids"]
    assert accounts.read_paper_account(root, "destination") == latest["destination"]


def test_native_unfinished_decision_blocks_and_its_historical_barrier_survives_recovery(tmp_path, monkeypatch):
    from gym.services.decision_workflow_simulation import PaperDecisionSimulation

    root, initial, value, clock = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    trade = decision()
    trade.update(as_of=iso(clock["at"]))

    def stop(_):
        raise RuntimeError("interrupted after native registration")

    with monkeypatch.context() as fault:
        fault.setattr(PaperDecisionSimulation, "run", stop)
        with pytest.raises(RuntimeError, match="interrupted"):
            accounts.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert accounts.read_paper_account(root, "case-1") == initial
    saved = review.assess_portfolio_horizons(root, value)
    assert saved["report"]["account_blockers"] == ["NATIVE_OPERATIONS_PENDING"]
    assert all(row["status"] == "WAIT_NATIVE_ACCOUNT_STATE" for row in saved["report"]["items"])
    assert len(saved["report"]["pending_operation_ids"]) == 1
    recovered = accounts.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert recovered["revision"] == 2
    assert review.read_portfolio_horizon_review(root, saved["record_id"]) == saved


def test_outstanding_native_order_is_not_treated_as_released_cash(tmp_path, monkeypatch):
    from gym.services.paper_order_actions import apply_paper_order_action
    from tests.test_paper_order_actions import admission
    from tests.test_paper_order_actions import setup as order_setup

    root, clock, _ = order_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(review, "now_utc", lambda: clock[0])
    pending = apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    value = {**request(), "expected_account_revision": 2}
    report = review.assess_portfolio_horizons(root, value)["report"]
    assert report["account_blockers"] == ["NATIVE_OPERATIONS_PENDING"]
    assert not report["selected_proposal_ids"]
    assert accounts.read_paper_account(root, "case-1") == pending


def test_account_advance_before_publication_does_not_commit_a_stale_horizon_receipt(tmp_path, monkeypatch):
    root, _, value, clock = setup(tmp_path, monkeypatch)
    original = review.compute_reproducibility_manifest

    def advance_during_capture(*args, **kwargs):
        advance(root, clock)
        return original(*args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(review, "compute_reproducibility_manifest", advance_during_capture)
        with pytest.raises(ValueError, match="account changed"):
            review.assess_portfolio_horizons(root, value)
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.family')=?",
                                     (review.FAMILY,)).fetchone()[0] == 0
    value.update(expected_account_revision=2, as_of=iso(clock["at"]))
    saved = review.assess_portfolio_horizons(root, value)
    assert saved["report"]["source_account"]["revision"] == 2


def test_failure_after_insert_rolls_back_receipt_and_exact_retry_preserves_native_account(tmp_path, monkeypatch):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    original = ExperimentRegistry.append

    def fail_after_insert(registry, kind, parent, body):
        saved = original(registry, kind, parent, body)
        if body.get("family") == review.FAMILY:
            raise RuntimeError("lost publication before commit")
        return saved

    with monkeypatch.context() as fault:
        fault.setattr(ExperimentRegistry, "append", fail_after_insert)
        with pytest.raises(RuntimeError, match="lost publication"):
            review.assess_portfolio_horizons(root, value)
    saved = review.assess_portfolio_horizons(root, value)
    assert review.read_portfolio_horizon_review(root, saved["record_id"]) == saved
    assert accounts.read_paper_account(root, "case-1") == initial
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.family')=?",
                                     (review.FAMILY,)).fetchone()[0] == 1


def test_new_review_cannot_rewind_prior_native_consumption_but_old_retry_is_exact(tmp_path, monkeypatch):
    root, initial, value, clock = setup(tmp_path, monkeypatch)
    clock["at"] = START + timedelta(seconds=10)
    saved = review.assess_portfolio_horizons(root, value)
    clock["at"] += timedelta(seconds=1)
    changed = {**value, "request_id": "backdated", "as_of": iso(START + timedelta(seconds=5))}
    with pytest.raises(ValueError, match="precedes"):
        review.assess_portfolio_horizons(root, changed)
    assert review.assess_portfolio_horizons(root, value) == saved
    assert accounts.read_paper_account(root, "case-1") == initial


def test_rehashing_a_fabricated_allocation_does_not_replace_native_replay(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    receipt = review.assess_portfolio_horizons(root, value)
    with ExperimentRegistry(root, store="demo") as registry:
        original = registry.read(receipt["record_id"])
        body = {key: copy.deepcopy(item) for key, item in original.items()
                if key not in {"id", "kind", "parent", "store", "recorded_at", "events"}}
        body["request_id"] = body["request"]["request_id"] = "fabricated-allocation"
        body["previous_review_id"] = original["id"]
        body["request_sha256"] = digest({"request": body["request"], "store": "demo"})
        body["report"]["resources"]["remaining_scenario_cash_quanta"] = "999999999999"
        body["report_sha256"] = digest(body["report"])
        forged = registry.append("RESEARCH_NOTES", original["parent"], body)
    with pytest.raises(ValueError, match="differs from its native"):
        review.read_portfolio_horizon_review(root, forged["id"])


@pytest.mark.parametrize("case", ["bool", "float", "extra", "duplicate", "crossed", "future", "hold-spend", "oversized", "cash-mark"])
def test_invalid_public_contract_never_changes_the_account(tmp_path, monkeypatch, case):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    if case == "bool":
        value["expected_account_revision"] = True
    elif case == "float":
        value["proposals"][0]["quantity_quanta"] = 0.5
    elif case == "extra":
        value["authority"] = "LIVE"
    elif case == "duplicate":
        value["objectives"].append(copy.deepcopy(value["objectives"][0]))
    elif case == "crossed":
        value["marks"][0]["bid_quote"] = "101"
    elif case == "future":
        value["proposals"][0]["available_at"] = iso(START + timedelta(days=1))
    elif case == "hold-spend":
        value["proposals"][0]["signal"] = "HOLD"
    elif case == "oversized":
        value["max_entry_quote_quanta"] = 10**31
    else:
        value["marks"][0]["asset"] = "USDT"
    with pytest.raises(ValueError):
        review.assess_portfolio_horizons(root, value)
    assert accounts.read_paper_account(root, "case-1") == initial


def test_workspace_summary_uses_read_transaction_and_distinguishes_stale_and_old_revisions(tmp_path, monkeypatch):
    from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry

    root, initial, value, clock = setup(tmp_path, monkeypatch)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        assert review.horizon_activity(registry, [registry.read(initial["state_id"])], clock["at"]) is None
    receipt = review.assess_portfolio_horizons(root, value)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        registry.conn.execute("BEGIN")
        history = [registry.read(initial["state_id"])]
        summary = review.horizon_activity(registry, history, clock["at"])
        assert summary["matches_current_revision"] is summary["fresh_at_inspection"] is summary["observational_only"] is True
        assert summary["record_id"] == receipt["record_id"]
        assert review.horizon_activity(registry, history, START)["freshness"] == "NOT_YET_AVAILABLE"
        expired = review.horizon_activity(registry, history, START + timedelta(seconds=61))
        assert expired["freshness"] == "EXPIRED_OR_STALE_INPUTS" and not expired["fresh_at_inspection"]
        registry.conn.rollback()
    current = advance(root, clock)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        history = [registry.read(initial["state_id"]), registry.read(current["state_id"])]
        summary = review.horizon_activity(registry, history, clock["at"])
        assert summary["freshness"] == "HISTORICAL_ACCOUNT_REVISION" and not summary["matches_current_revision"]
        assert summary["observational_only"] is True


def test_rehashed_saved_request_cannot_rewind_its_real_review_predecessor(tmp_path, monkeypatch):
    root, _, value, clock = setup(tmp_path, monkeypatch)
    clock["at"] = START + timedelta(seconds=10)
    receipt = review.assess_portfolio_horizons(root, value)
    with ExperimentRegistry(root, store="demo") as registry:
        original = registry.read(receipt["record_id"])
        body = {key: copy.deepcopy(item) for key, item in original.items()
                if key not in {"id", "kind", "parent", "store", "recorded_at", "events"}}
        body["request_id"] = body["request"]["request_id"] = "forged-backdate"
        body["previous_review_id"] = original["id"]
        body["request_sha256"] = digest({"request": body["request"], "store": "demo"})
        forged = registry.append("RESEARCH_NOTES", original["parent"], body)
    with pytest.raises(ValueError, match="precedes"):
        review.read_portfolio_horizon_review(root, forged["id"])


@pytest.mark.parametrize(("asset", "exponent"), [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_horizon_budget_uses_quote_and_cannot_spend_reserve(tmp_path, monkeypatch, asset, exponent):
    from tests.test_paper_instruments import denominated_account

    root, initial, value, _ = setup(tmp_path, monkeypatch, initial=denominated_account(asset, exponent))
    with pytest.raises(ValueError, match="quote|denomination"):
        review.assess_portfolio_horizons(root, value)
    units = 10**exponent
    value.update(schema="tradinggym-portfolio-horizon-review/2", quote_asset=asset,
        marks=[mark("SOL")], minimum_cash_quanta=100*units,
        max_entry_quote_quanta=1000*units, max_gross_exposure_quote_quanta=1000*units)
    value["proposals"] = [proposal("entry", "SOL", "long-term", 5000000)]
    value["proposals"][0]["fee_quote_quanta"] = 4*units
    receipt = review.assess_portfolio_horizons(root, value)
    result = receipt["report"]
    assert result["selected_proposal_ids"] == ["entry"]
    assert result["resources"]["quote_asset"] == asset
    assert result["resources"]["quote_atomic_exponent"] == exponent
    assert result["resources"]["protected_treasury_quote_quanta"] == str(300*units)
    assert result["resources"]["remaining_scenario_cash_quanta"] == str(96*units)
    assert accounts.read_paper_account(root, "case-1") == initial
    assert review.assess_portfolio_horizons(root, value) == receipt


def multi_quote_scenario(tmp_path, monkeypatch):
    from tests.test_paper_order_actions import multi_quote_opening

    root, initial, value, clock = setup(tmp_path, monkeypatch, initial=multi_quote_opening(),
        positions=[{"symbol": "SOLUSDT", "quantity": "1", "cost_basis_quote": "100"}])
    value.update(schema="tradinggym-portfolio-horizon-review/3", quote_asset="USD",
        marks=[mark("ETH"), mark("SOL"), {**mark("USDT"), "bid_quote": "1", "ask_quote": "1"}],
        minimum_cash_quanta=10000, max_entry_quote_quanta=100000, max_gross_exposure_quote_quanta=200000)
    value["proposals"] = [proposal("entry", "ETH", "long-term", 1000000)]
    value["proposals"][0]["fee_quote_quanta"] = 100
    return root, initial, value, clock


def test_multi_quote_horizon_preserves_selected_cash_and_marks_all_held_assets(tmp_path, monkeypatch):
    root, initial, value, clock = multi_quote_scenario(tmp_path, monkeypatch)
    receipt = review.assess_portfolio_horizons(root, value)
    report = receipt["report"]
    assert report["selected_proposal_ids"] == ["entry"]
    assert report["resources"]["native_available_quote_quanta"] == "100000"
    assert report["resources"]["protected_treasury_quote_quanta"] == "0"
    assert report["resources"]["primary_treasury_reserve"] == {
        "asset": "USDT", "atomic_exponent": 6, "quanta": "300000000"}
    assert report["resources"]["initial_gross_exposure_quote_quanta"] == "110000"
    assert report["resources"]["risk_test_gross_exposure_quote_quanta"] == "120000"
    assert report["resources"]["remaining_scenario_cash_quanta"] == "79900"
    assert report["resources"]["execution_sleeve_assets"] == ["ETH"]
    assert report["risk_basis"].startswith("ALL_POSITIVE_NONSELECTED_QUOTE_HOLDINGS")
    assert report["order_submitted"] is False and report["funded_authority"] is False
    assert accounts.read_paper_account(root, "case-1") == initial
    clock["at"] += timedelta(days=1)
    assert review.assess_portfolio_horizons(root, value) == receipt


@pytest.mark.parametrize("missing", ["USDT", "SOL"])
def test_multi_quote_horizon_does_not_ignore_other_currency_exposure(tmp_path, monkeypatch, missing):
    root, _, value, _ = multi_quote_scenario(tmp_path, monkeypatch)
    value["marks"] = [row for row in value["marks"] if row["asset"] != missing]
    result = review.assess_portfolio_horizons(root, value)["report"]
    assert result["items"][0]["status"] == "WAIT_UNKNOWN_HOLDING_EXPOSURE"
    assert result["resources"]["missing_mark_assets"] == [missing]


def test_multi_quote_horizon_rejects_cross_sleeve_orders_and_wrong_contract(tmp_path, monkeypatch):
    root, initial, value, _ = multi_quote_scenario(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="multi-quote|sleeve"):
        review.assess_portfolio_horizons(root, {**value, "schema": "tradinggym-portfolio-horizon-review/2"})
    with pytest.raises(ValueError, match="sleeve"):
        review.assess_portfolio_horizons(root, {**value, "quote_asset": "IRR"})
    value["proposals"] = [proposal("outside", "SOL", "long-term", 1000000, signal="EXIT")]
    result = review.assess_portfolio_horizons(root, value)["report"]
    assert result["items"][0]["status"] == "WAIT_UNSUPPORTED_INSTRUMENT"
    assert not result["selected_proposal_ids"]
    assert accounts.read_paper_account(root, "case-1") == initial
