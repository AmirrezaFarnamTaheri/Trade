"""Atomic clearing lifecycle across real enrolled persistent PAPER journals."""

import copy
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from fractions import Fraction

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.domain.model import iso, parse_ts
from gym.domain.paper_clearing_lifecycle import (
    SCHEMA,
    STATEMENT_SCHEMA,
    statement_bytes,
)
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    experiment_registry,
    paper_clearing,
    paper_workspace,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_paper_clearing_lifecycle import AT
from tests.test_persistent_paper import opening


@pytest.fixture(params=[False, True], ids=["same-journal", "cross-journal"])
def group(tmp_path, monkeypatch, request):
    from gym.services import paper_portfolio_enrollment

    clock = [AT]
    for module in (experiment_registry, paper_portfolio_enrollment, paper_clearing, paper_workspace, persistent_paper):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    keys = ("a", "b", "c", "observer")
    roots = tuple(tmp_path / key for key in keys) if request.param else (tmp_path / "accounts",)
    locations = {key: roots[index if request.param else 0] for index, key in enumerate(keys)}
    accounts = {key: persistent_paper.initialize_paper_account(locations[key], {
        **opening(), "initialization_id": "opening-" + key, "account_id": key, "owner_id": "owner",
        "mandate_id": "mandate", "opened_at": AT.isoformat(), "opening_cash": cash})
        for key, cash in zip(keys, ("0.000132", "0.000103", "0.000104", "0.000100"), strict=True)}
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    terms = PortfolioRiskMandate("clearing-policy", tuple(account_scope(key) for key in keys), policy,
                                 AT, AT + timedelta(minutes=5), "declared-marks", "declared-rights")
    enrollment = {"schema": "tradinggym-paper-portfolio-enrollment/1", "owner_id": "owner", "mandate_id": "mandate",
                  "journal_refs": [digest(str((root / "experiments.sqlite3").resolve())) for root in roots],
                  "members": [{"journal_index": roots.index(locations[key]), "account_id": key,
                               "expected_state_id": accounts[key]["state_id"]} for key in keys], "terms": terms.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], enrollment, peer_roots=roots[1:])
    at, expires = AT.isoformat(), (AT + timedelta(minutes=5)).isoformat()
    facts = {"status": "ACTIVE", "access_expires_at": None, "observed_at": at, "known_at": at, "evidence_ref": "access"}
    plan = {"schema": "tradinggym-paper-clearing-plan/1", "request_id": "start", "clearing_id": "cycle",
            "clearing_venue_id": "venue", "owner_id": "owner", "mandate_id": "mandate", "asset": "USDT",
            "as_of": at, "expires_at": expires, "max_fact_age_seconds": 60,
            "participants": [{"account_id": key, "expected_account_revision": accounts[key]["revision"],
                              "expected_state_id": accounts[key]["state_id"], "facts": dict(facts)} for key in keys[:3]],
            "obligations": [{"transfer_id": key, "source_account_id": source, "destination_account_id": target,
                             "amount": amount, "fee": fee} for key, source, target, amount, fee in (
                ("ab", "a", "b", "0.0001", "0.000002"), ("bc", "b", "c", "0.00008", "0.000003"),
                ("ca", "c", "a", "0.00007", "0.000004"))],
            "agreement": {"evidence_ref": "agreement", "observed_at": at, "known_at": at, "expires_at": expires},
            "portfolio_guard": {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": enrollment["journal_refs"],
                                "members": enrollment["members"], "risk": SpotAdmissionRisk(policy, 0).body()}}
    packet = {"schema": SCHEMA, "operation": "INITIATE", "plan": plan, "settlement_due_at": (AT + timedelta(minutes=1)).isoformat()}
    return roots, locations, accounts, clock, Ed25519PrivateKey.generate(), packet


def apply(group, packet=None, *, key=False):
    roots, _, _, _, signer, initial = group
    return paper_clearing.apply_paper_clearing(roots[0], initial if packet is None else packet, peer_roots=roots[1:],
        trusted_venue_public_key=signer.public_key().public_bytes_raw() if packet is None or key else None)


def cash(result, key, kind="ASSET_AVAILABLE"):
    return sum(int(row["quanta"]) for row in result["states"][key]["report"]["account"]["balances"] if row["class"] == kind)


def closure(group, initiated, status, *, missing=False, seconds=601):
    _, _, _, clock, signer, _ = group
    clock[0] = AT + timedelta(seconds=seconds)
    at = clock[0].isoformat()
    body = {"schema": STATEMENT_SCHEMA, "statement_id": f"statement-{seconds}", "clearing_sha256": initiated["clearing_sha256"],
            "venue_id": "venue", "asset": "USDT", "observed_at": at, "known_at": at, "status": status,
            "positions": [{"account_id": row["node_id"], "paid_quanta": row["net_payable_quanta"] if status != "RETURNED" else 0,
                           "received_quanta": row["net_receivable_quanta"] if status == "SETTLED" else 0, "fee_quanta": row["fee_quanta"]}
                          for row in initiated["receipt"]["origin"]["positions"]]}
    if missing:
        body["positions"].pop()
    return {"schema": SCHEMA, "operation": "RECONCILE", "request_id": f"close-{seconds}", "owner_id": "owner",
            "mandate_id": "mandate", "clearing_id": "cycle", "as_of": at,
            "expires_at": (clock[0] + timedelta(minutes=1)).isoformat(), "statement": body,
            "signature": signer.sign(statement_bytes(body)).hex()}


def read(group):
    return apply(group, {"schema": SCHEMA, "operation": "READ", "owner_id": "owner", "mandate_id": "mandate", "clearing_id": "cycle"})


def assert_unchanged(group):
    _, locations, accounts, _, _, _ = group
    assert all(persistent_paper.read_paper_account(locations[key], key) == state for key, state in accounts.items())


def test_persistent_clearing_withholds_credit_and_closes_after_policy_expiry(group):
    _, locations, accounts, _, _, _ = group
    pending = apply(group)
    assert pending["status"] == "PENDING" and not pending["funded_authority"]
    assert cash(pending, "a", "ASSET_IN_TRANSIT") == 30
    assert [cash(pending, key) for key in ("a", "b", "c")] == [100, 100, 100]
    for key in locations:
        with experiment_registry.ExperimentRegistry(locations[key], store="demo") as registry:
            assert paper_clearing.pending_clearings(registry, key)
    assert persistent_paper.read_paper_account(locations["observer"], "observer") == accounts["observer"]
    close = closure(group, pending, "SETTLED")
    final = apply(group, close)
    assert final["status"] == "SETTLED" and final["receipt"]["reconciliation"]["statement_matches"]
    assert [cash(final, key) for key in ("a", "b", "c")] == [100, 120, 110]
    assert [cash(final, key, "EXPENSE_TRANSFER") for key in ("a", "b", "c")] == [2, 3, 4]
    assert read(group) == final and apply(group, close) == final and apply(group) == pending
    for key in locations:
        with experiment_registry.ExperimentRegistry(locations[key], store="demo") as registry:
            assert not paper_clearing.pending_clearings(registry, key)
    with pytest.raises(ValueError, match="closed"):
        apply(group, closure(group, pending, "SETTLED", seconds=602))


def test_persistent_clearing_quarantines_mismatch_then_defaults_and_writes_off(group):
    pending = apply(group)
    mismatch = apply(group, closure(group, pending, "SETTLED", missing=True))
    assert mismatch["status"] == "SUSPENSE"
    assert cash(mismatch, "a", "SUSPENSE_UNRECONCILED") == 30
    assert [cash(mismatch, key) for key in ("a", "b", "c")] == [100, 100, 100]
    default = apply(group, closure(group, pending, "DEFAULTED", seconds=602))
    assert default["status"] == "DEFAULTED" and cash(default, "a", "SUSPENSE_UNRECONCILED") == 30
    final = apply(group, closure(group, pending, "WRITTEN_OFF", seconds=603))
    assert final["status"] == "WRITTEN_OFF" and cash(final, "a", "EXPENSE_WRITEOFF") == 30
    assert cash(final, "a", "SUSPENSE_UNRECONCILED") == 0
    assert read(group) == final


def test_persistent_clearing_can_return_after_local_deadline_quarantine(group):
    pending = apply(group)
    _, _, _, clock, _, _ = group
    clock[0] = AT + timedelta(seconds=61)
    overdue = {"schema": SCHEMA, "operation": "MARK_OVERDUE", "request_id": "overdue", "owner_id": "owner",
               "mandate_id": "mandate", "clearing_id": "cycle", "as_of": clock[0].isoformat(),
               "expires_at": (clock[0] + timedelta(minutes=1)).isoformat()}
    suspense = apply(group, overdue)
    assert suspense["status"] == "SUSPENSE" and not suspense["receipt"]["reconciliation"]["venue_signature_verified"]
    final = apply(group, closure(group, pending, "RETURNED"))
    assert final["status"] == "RETURNED" and cash(final, "a") == 130
    assert cash(final, "a", "EXPENSE_TRANSFER") == 2


def test_clearing_rolls_back_second_publication_and_reciprocal_receipt_failure(group, monkeypatch):
    original = paper_clearing.append_account_state

    def interrupted(*args, **kwargs):
        state = original(*args, **kwargs)
        if state["account_id"] == "b":
            raise RuntimeError("second publication failed")
        return state

    with monkeypatch.context() as fault:
        fault.setattr(paper_clearing, "append_account_state", interrupted)
        with pytest.raises(RuntimeError, match="second publication"):
            apply(group)
    assert_unchanged(group)
    append = experiment_registry.RegistryEventView.append

    def interrupted_receipt(registry, kind, parent, value):
        result = append(registry, kind, parent, value)
        if value.get("record_type") == paper_clearing.RECORD:
            raise RuntimeError("receipt publication failed")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(experiment_registry.RegistryEventView, "append", interrupted_receipt)
        with pytest.raises(RuntimeError, match="receipt publication"):
            apply(group)
    assert_unchanged(group)
    assert apply(group)["status"] == "PENDING"


def test_clearing_consumes_obligation_ids_and_rejects_changed_exact_retry(group):
    pending = apply(group)
    changed = copy.deepcopy(group[-1])
    changed["plan"]["obligations"][0]["fee"] = "0.000003"
    with pytest.raises(ValueError, match="identity"):
        apply(group, changed, key=True)
    apply(group, closure(group, pending, "RETURNED"))
    roots = group[0]
    for root in roots:
        with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
            with pytest.raises(ValueError, match="consumed"):
                paper_clearing.require_unused_clearing_ids(registry, ("ab",))
            paper_clearing.require_unused_clearing_ids(registry, ("fresh-id",))


@pytest.mark.parametrize("group", [True], indirect=True)
def test_clearing_surviving_journals_detect_restored_verification_only_peer(group, tmp_path):
    roots = group[0]
    peer = roots[-1] / "experiments.sqlite3"
    backup = tmp_path / "peer-before-clearing.sqlite"
    with closing(sqlite3.connect(peer)) as source, closing(sqlite3.connect(backup)) as target:
        source.backup(target)
    pending = apply(group)
    with closing(sqlite3.connect(peer)) as target, closing(sqlite3.connect(backup)) as source:
        source.backup(target)
    with pytest.raises(ValueError, match="counterpart"):
        read(group)
    with pytest.raises(ValueError, match="counterpart"):
        apply(group, closure(group, pending, "SETTLED"))


def test_clearing_cli_reads_pinned_key_and_does_not_mutate_on_read(group, tmp_path, capsys):
    from gym.cli import main

    roots, _, _, _, signer, packet = group
    path, key = tmp_path / "clearing.json", tmp_path / "venue-key.raw"
    path.write_text(json.dumps(packet), encoding="utf-8")
    key.write_bytes(signer.public_key().public_bytes_raw())
    args = ["workbench", "paper-clearing", str(roots[0]), str(path)]
    for root in roots[1:]:
        args.extend(("--peer-root", str(root)))
    assert main([*args, "--trusted-venue-key", str(key)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PENDING" and not result["external_settlement_verified"]
    path.write_text(json.dumps({"schema": SCHEMA, "operation": "READ", "owner_id": "owner", "mandate_id": "mandate", "clearing_id": "cycle"}), encoding="utf-8")
    assert main(args) == 0 and json.loads(capsys.readouterr().out) == result



def test_failed_reconciliation_rolls_back_to_pending_and_preserves_retry(group, monkeypatch):
    pending = apply(group)
    close = closure(group, pending, "SETTLED")
    original = paper_clearing.append_account_state

    def interrupted(*args, **kwargs):
        state = original(*args, **kwargs)
        if state["account_id"] == "c":
            raise RuntimeError("reconciliation publication failed")
        return state

    with monkeypatch.context() as fault:
        fault.setattr(paper_clearing, "append_account_state", interrupted)
        with pytest.raises(RuntimeError, match="reconciliation publication"):
            apply(group, close)
    assert read(group) == pending
    final = apply(group, close)
    assert final["status"] == "SETTLED"
    assert [cash(final, key) for key in ("a", "b", "c")] == [100, 120, 110]
    assert apply(group, close) == final


def test_pending_clearing_blocks_new_enrolled_plan_and_key_substitution(group):
    pending = apply(group)
    roots, _, _, _, _, initial = group
    request = copy.deepcopy(initial)
    request["plan"]["request_id"] = "next-start"
    request["plan"]["clearing_id"] = "next-cycle"
    with pytest.raises(ValueError, match="unresolved clearing"):
        apply(group, request, key=True)
    with pytest.raises(ValueError, match="pinned venue key"):
        paper_clearing.apply_paper_clearing(roots[0], initial, peer_roots=roots[1:],
            trusted_venue_public_key=Ed25519PrivateKey.generate().public_key().public_bytes_raw())
    with pytest.raises(ValueError, match="32 raw bytes"):
        paper_clearing.apply_paper_clearing(roots[0], initial, peer_roots=roots[1:], trusted_venue_public_key="invalid")
    assert read(group) == pending


def test_clearing_supervision_uses_inclusive_receipt_cutoff_and_observer_membership(group):
    from gym.services.portfolio_horizon_review import _pending_at

    _, locations, _, _, _, _ = group
    root = locations["observer"]
    with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
        before = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
    pending = apply(group)
    with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
        at = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
        assert pending["receipt_sha256"] in _pending_at(registry, "observer", at)
        assert not _pending_at(registry, "observer", before)
        assert paper_clearing.clearing_checkpoint(registry, "observer", through_seq=at) == pending["receipt_sha256"]
    final = apply(group, closure(group, pending, "SETTLED"))
    with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
        after = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
        assert not _pending_at(registry, "observer", after)
        assert pending["receipt_sha256"] in _pending_at(registry, "observer", at)
        assert paper_clearing.clearing_checkpoint(registry, "observer") == final["receipt_sha256"]


def test_fixed_enrollment_refuses_silent_account_opening_but_preserves_original_retry(group):
    from gym.services.paper_account_history import read_account_history

    _, locations, accounts, _, _, _ = group
    root = locations["a"]
    with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
        original = read_account_history(registry, "a")[0]["opening_declaration"]
    assert persistent_paper.initialize_paper_account(root, original) == accounts["a"]
    added = {**original, "account_id": "unregistered", "initialization_id": "unregistered-open"}
    with pytest.raises(ValueError, match="fixed portfolio enrollment"):
        persistent_paper.initialize_paper_account(root, added)
    independent = {**added, "mandate_id": "independent"}
    assert persistent_paper.initialize_paper_account(root, independent)["account_id"] == "unregistered"


def test_enrolled_account_cannot_accrue_unguarded_product_income(group, monkeypatch):
    from gym.domain.accounting.investment_income import (
        IncomeEvent,
        IncomePhase,
        IncomeTerms,
    )
    from gym.domain.instruments.quanta import AssetScaleSpec
    from gym.services import paper_financial_actions
    from tests.test_persistent_financial_actions import instruction

    _, locations, accounts, clock, _, _ = group
    terms = IncomeTerms("declared-income", "DEFI_REWARD", AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6),
                        100_000_000, 1, 1, 0, clock[0], clock[0], clock[0] + timedelta(days=1),
                        "declared-terms", "declared-rights")
    event = IncomeEvent(IncomePhase.ACCRUE, terms, "declared-accrual", clock[0])
    packet = instruction(clock[0], accounts["a"]["revision"], event.phase.value, event.body(),
                         request_id="income-accrual", account_id="a")
    # Use the same deterministic consumption clock as the enrolled journals.
    # Exercise expiry separately so the enrollment assertion cannot pass for the wrong reason.
    monkeypatch.setattr(paper_financial_actions, "now_utc", lambda: clock[0])
    clock[0] += timedelta(minutes=5)
    with pytest.raises(ValueError, match="financial instruction is future or expired"):
        paper_financial_actions.apply_paper_financial_action(locations["a"], packet)
    clock[0] = terms.record_at
    with pytest.raises(ValueError, match="guarded group cash execution"):
        paper_financial_actions.apply_paper_financial_action(locations["a"], packet)
    assert persistent_paper.read_paper_account(locations["a"], "a") == accounts["a"]


def test_enrolled_supervision_keeps_coherent_read_only_recovery_checkpoint(group, tmp_path, capsys):
    from gym.cli import main
    from gym.services.paper_portfolio_enrollment import inspect_enrolled_portfolio
    from tests.test_paper_fx_batch import journal_metadata

    roots, _, accounts, clock, _, _ = group
    packet = {"schema": "tradinggym-paper-portfolio-status/1", "owner_id": "owner", "mandate_id": "mandate"}

    def inspect(value=packet):
        before = journal_metadata(roots)
        result = inspect_enrolled_portfolio(roots[0], value, peer_roots=roots[1:])
        assert journal_metadata(roots) == before
        return result

    initial = inspect()
    assert initial["status"] == "READY_FOR_ASSESSMENT"
    assert initial["recovery_schedule"] == {"next_review_at": None, "reviews": [], "execution_authorized": False}
    assert initial["read_only"] and not initial["funded_authority"]
    assert inspect({**packet, "expected_checkpoint_sha256": initial["checkpoint_sha256"]}) == initial
    assert {row["account_id"] for row in initial["members"]} == set(accounts)
    pending = apply(group)
    blocked = inspect()
    assert blocked["status"] == "RECOVERY_REQUIRED"
    assert blocked["clearing"]["receipt_sha256"] == pending["receipt_sha256"]
    assert blocked["clearing"]["status"] == "PENDING"
    scheduled, = blocked["recovery_schedule"]["reviews"]
    assert scheduled["kind"] == "CLEARING_RECONCILIATION_REVIEW"
    assert scheduled["operation_id"] == pending["receipt_sha256"]
    assert scheduled["status"] == "WAIT_UNTIL_DUE"
    deadline = AT + timedelta(minutes=1)
    assert parse_ts(blocked["clearing"]["settlement_due_at"]) == deadline
    assert scheduled["due_at"] == iso(deadline)
    assert blocked["recovery_schedule"]["next_review_at"] == iso(deadline)
    clock[0] = deadline
    due = inspect({**packet, "expected_checkpoint_sha256": blocked["checkpoint_sha256"]})
    assert due["recovery_schedule"]["reviews"][0]["status"] == "REVIEW_DUE"
    assert due["checkpoint_sha256"] == blocked["checkpoint_sha256"]
    observer = next(row for row in blocked["members"] if row["account_id"] == "observer")
    assert observer["state_id"] == accounts["observer"]["state_id"]
    assert pending["receipt_sha256"] in observer["pending_operation_ids"]
    assert blocked["checkpoint_sha256"] != initial["checkpoint_sha256"]
    with pytest.raises(ValueError, match="checkpoint"):
        inspect({**packet, "expected_checkpoint_sha256": initial["checkpoint_sha256"]})
    if len(roots) > 1:
        with pytest.raises(ValueError, match="journal|membership|counterpart"):
            inspect_enrolled_portfolio(roots[0], packet)
    final = apply(group, closure(group, pending, "SETTLED"))
    closed = inspect()
    assert closed["status"] == "POLICY_EXPIRED"
    assert closed["clearing"]["receipt_sha256"] == final["receipt_sha256"]
    assert closed["recovery_schedule"]["reviews"] == []
    assert all(not row["pending_operation_ids"] for row in closed["members"])
    path = tmp_path / "portfolio-status.json"
    path.write_text(json.dumps({**packet, "expected_checkpoint_sha256": closed["checkpoint_sha256"]}), encoding="utf-8")
    arguments = ["workbench", "paper-portfolio-status", str(roots[0]), str(path)]
    for root in roots[1:]:
        arguments.extend(("--peer-root", str(root)))
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out) == closed


@pytest.mark.parametrize("cross_journal", [False, True], ids=["same-journal", "cross-journal"])
def test_portfolio_discovery_feeds_explicit_enrollment_without_writes(tmp_path, monkeypatch, capsys, cross_journal):
    from gym.cli import main
    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_paper_fx_batch import journal_metadata

    for module in (experiment_registry, persistent_paper, enrollment):
        monkeypatch.setattr(module, "now_utc", lambda: AT)
    roots = (tmp_path / "first", tmp_path / "second") if cross_journal else (tmp_path / "first",)
    first = persistent_paper.initialize_paper_account(roots[0], {
        **opening(), "account_id": "alpha", "initialization_id": "alpha",
        "owner_id": "owner", "mandate_id": "mandate", "opened_at": AT.isoformat()})
    second = persistent_paper.initialize_paper_account(roots[-1], {
        **opening(), "account_id": "beta", "initialization_id": "beta",
        "owner_id": "owner", "mandate_id": "mandate", "opened_at": AT.isoformat()})
    persistent_paper.initialize_paper_account(roots[0], {
        **opening(), "account_id": "unrelated", "initialization_id": "unrelated",
        "owner_id": "owner", "mandate_id": "other", "opened_at": AT.isoformat()})
    request = {"schema": enrollment.DISCOVERY_SCHEMA, "owner_id": "owner", "mandate_id": "mandate"}
    before = journal_metadata(roots)
    result = enrollment.discover_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    assert result["status"] == "CANDIDATES_DISCOVERED"
    assert result["members"] == [
        {"journal_index": 0, "account_id": "alpha", "expected_state_id": first["state_id"]},
        {"journal_index": len(roots) - 1, "account_id": "beta", "expected_state_id": second["state_id"]}]
    assert result["supplied_journal_membership_verified"] and result["read_only"]
    assert not result["complete_portfolio_membership_verified"] and not result["owner_authenticated"]
    assert not result["enrollment_registered"] and not result["funded_authority"]
    assert all(not row["pending_operation_ids"] for row in result["account_status"])
    packet = tmp_path / "discovery.json"
    packet.write_text(json.dumps(request), encoding="utf-8")
    argv = ["workbench", "paper-portfolio-discover", str(roots[0]), str(packet)]
    for root in roots[1:]:
        argv.extend(("--peer-root", str(root)))
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert journal_metadata(roots) == before
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    terms = PortfolioRiskMandate("discovered-policy", tuple(account_scope(key) for key in ("alpha", "beta")),
                                policy, AT, AT + timedelta(minutes=5), "marks", "rights")
    register = {"schema": enrollment.SCHEMA, **{key: result[key] for key in (
        "owner_id", "mandate_id", "journal_refs", "members")}, "terms": terms.body()}
    assert enrollment.enroll_paper_portfolio(roots[0], register, peer_roots=roots[1:])["registered"]
    with pytest.raises(ValueError, match="already enrolled"):
        enrollment.discover_paper_portfolio(roots[0], request, peer_roots=roots[1:])


def test_discovery_refuses_empty_missing_or_duplicate_journal_members(tmp_path, monkeypatch):
    from gym.services import paper_portfolio_enrollment as enrollment

    for module in (experiment_registry, persistent_paper, enrollment):
        monkeypatch.setattr(module, "now_utc", lambda: AT)
    first, unrelated, duplicate = (tmp_path / name for name in ("first", "unrelated", "duplicate"))
    base = {**opening(), "account_id": "one", "initialization_id": "one",
            "owner_id": "owner", "mandate_id": "mandate", "opened_at": AT.isoformat()}
    persistent_paper.initialize_paper_account(first, base)
    persistent_paper.initialize_paper_account(unrelated, {**base, "mandate_id": "other"})
    persistent_paper.initialize_paper_account(duplicate, base)
    request = {"schema": enrollment.DISCOVERY_SCHEMA, "owner_id": "owner", "mandate_id": "mandate"}
    assert enrollment.discover_paper_portfolio(first, request)["status"] == "INSUFFICIENT_MEMBERS"
    with pytest.raises(ValueError, match="matching initialized account"):
        enrollment.discover_paper_portfolio(first, request, peer_roots=(unrelated,))
    with pytest.raises(ValueError, match="distinct account identities"):
        enrollment.discover_paper_portfolio(first, request, peer_roots=(duplicate,))
    missing = tmp_path / "absent"
    with pytest.raises(ValueError, match="existing regular journal"):
        enrollment.discover_paper_portfolio(first, request, peer_roots=(missing,))
    assert not missing.exists()


def expansion_request(group, extra_root):
    from gym.services import paper_portfolio_enrollment as enrollment

    roots, _, _, clock, _, packet = group
    status_request = {"schema": enrollment.STATUS_SCHEMA, "owner_id": "owner", "mandate_id": "mandate"}
    previous = enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:])
    clock[0] += timedelta(seconds=1)
    extra = persistent_paper.initialize_paper_account(extra_root, {
        **opening(), "initialization_id": "extra", "account_id": "extra",
        "owner_id": "owner", "mandate_id": "mandate", "opened_at": clock[0].isoformat()})
    guard = packet["plan"]["portfolio_guard"]
    refs = [*guard["journal_refs"], digest(str((extra_root / "experiments.sqlite3").resolve()))]
    members = [{"journal_index": refs.index(row["journal_ref"]), "account_id": row["account_id"],
                "expected_state_id": row["state_id"]} for row in previous["members"]]
    members.append({"journal_index": len(refs) - 1, "account_id": "extra", "expected_state_id": extra["state_id"]})
    policy = SpotAdmissionRisk.from_body(guard["risk"]).policy
    scopes = tuple(account_scope(key) for key in sorted(row["account_id"] for row in members))
    terms = PortfolioRiskMandate("expanded-policy", scopes, policy, clock[0], clock[0] + timedelta(minutes=5),
                                "marks", "rights", previous["policy_id"])
    request = {"schema": enrollment.SCHEMA, "owner_id": "owner", "mandate_id": "mandate",
               "journal_refs": refs, "members": members, "terms": terms.body(),
               "previous_enrollment_sha256": previous["enrollment_sha256"]}
    return (*roots, extra_root), status_request, request, previous


def test_explicit_enrollment_expansion_is_atomic_and_requires_all_original_members(group, tmp_path, monkeypatch):
    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_paper_fx_batch import journal_metadata

    extra_root = tmp_path / "extra"
    roots, status_request, request, previous = expansion_request(group, extra_root)
    before = journal_metadata(roots)
    with pytest.raises(ValueError, match="predecessor digest"):
        enrollment.enroll_paper_portfolio(roots[0], {**request, "previous_enrollment_sha256": "0" * 64},
                                         peer_roots=roots[1:])
    implicit = {key: value for key, value in request.items() if key != "previous_enrollment_sha256"}
    with pytest.raises(ValueError, match="counterpart"):
        enrollment.enroll_paper_portfolio(roots[0], implicit, peer_roots=roots[1:])
    assert journal_metadata(roots) == before

    append = enrollment._append_enrollment

    def fail_on_last(registry, body):
        receipt = append(registry, body)
        if registry.root.resolve() == extra_root.resolve():
            raise RuntimeError("injected expansion publication failure")
        return receipt

    with monkeypatch.context() as fault:
        fault.setattr(enrollment, "_append_enrollment", fail_on_last)
        with pytest.raises(RuntimeError, match="expansion publication failure"):
            enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    assert journal_metadata(roots) == before
    old = enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:-1])
    assert old["enrollment_sha256"] == previous["enrollment_sha256"]

    receipt = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    assert receipt["registered"] and not receipt["funded_authority"]
    assert receipt["enrollment_sha256"] != previous["enrollment_sha256"]
    status = enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:])
    assert status["enrollment_sha256"] == receipt["enrollment_sha256"]
    assert {row["account_id"]: row["state_id"] for row in status["members"]} == {
        row["account_id"]: row["expected_state_id"] for row in request["members"]}
    assert status["policy_id"] == "expanded-policy"
    with pytest.raises(ValueError, match="counterpart journals"):
        enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:-1])
    after = journal_metadata(roots)
    assert enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:]) == receipt
    assert journal_metadata(roots) == after
    for root in roots:
        with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
            with pytest.raises(ValueError, match="guarded group cash execution"):
                enrollment.require_unenrolled_cash_instruction(registry, "owner", "mandate")


def test_expansion_refuses_existing_clearing_receipts_instead_of_rewriting_membership(group, tmp_path):
    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_paper_fx_batch import journal_metadata

    pending = apply(group)
    assert apply(group, closure(group, pending, "SETTLED"))["status"] == "SETTLED"
    roots, status_request, request, previous = expansion_request(group, tmp_path / "extra")
    before = journal_metadata(roots)
    with pytest.raises(ValueError, match="clearing receipt counterpart"):
        enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    assert journal_metadata(roots) == before
    assert enrollment.inspect_enrolled_portfolio(roots[0], status_request,
                                                  peer_roots=roots[1:-1])["enrollment_sha256"] == previous["enrollment_sha256"]


def test_aliased_initiation_deadline_does_not_consume_group(group):
    packet = copy.deepcopy(group[-1])
    packet["settlement_due_at"] = packet["settlement_due_at"].replace("+00:00", ".0000001+00:00")
    with pytest.raises(ValueError, match="observation time"):
        apply(group, packet, key=True)
    assert_unchanged(group)
    assert apply(group)["status"] == "PENDING"


def test_aliased_signed_reconciliation_is_atomic_and_retryable(group):
    pending = apply(group)
    close = closure(group, pending, "SETTLED")
    original = copy.deepcopy(close)
    close["statement"]["known_at"] = close["statement"]["known_at"].replace("+00:00", ".0000001+00:00")
    close["signature"] = group[-2].sign(statement_bytes(close["statement"])).hex()
    with pytest.raises(ValueError, match="observation time"):
        apply(group, close)
    assert read(group) == pending
    final = apply(group, original)
    assert final["status"] == "SETTLED"
    assert apply(group, original) == final


def test_legacy_signed_clock_retry_after_strict_admission(group, monkeypatch):
    pending = apply(group)
    close = closure(group, pending, "SETTLED")
    close["statement"]["known_at"] = close["statement"]["known_at"].replace("+00:00", ".0000001+00:00")
    close["signature"] = group[-2].sign(statement_bytes(close["statement"])).hex()
    phase = paper_clearing._phase
    with monkeypatch.context() as legacy:
        legacy.setattr(paper_clearing, "_phase",
                       lambda origin, prior, packet, consumed, **_: phase(origin, prior, packet, consumed, historical=True))
        saved = apply(group, close)
    assert saved["status"] == "SETTLED"
    assert read(group) == saved and apply(group, close) == saved
