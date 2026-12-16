"""Reciprocal portfolio registration is atomic and cannot be bypassed."""

from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from gym.domain.strategy import digest
from gym.services import persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_decision_workflow import source_fixture
from tests.test_paper_account_transfers import separate_accounts, setup_accounts
from tests.test_persistent_paper import decision


def enrollment_fixture(tmp_path, monkeypatch, *, same_journal=False):
    from gym.services import paper_portfolio_enrollment

    if same_journal:
        root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
        roots = (root,)
    else:
        roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_portfolio_enrollment, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    accounts = (source, destination)
    terms = PortfolioRiskMandate("group-policy-1", tuple(sorted((account_scope(row["account_id"]) for row in accounts),
                                                               key=lambda scope: scope.account_id)), policy,
                                 clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    request = {"schema": "tradinggym-paper-portfolio-enrollment/1", "owner_id": source["owner_id"],
               "mandate_id": source["mandate_id"], "journal_refs": [digest(str((root / "experiments.sqlite3").resolve()))
                                                                    for root in roots],
               "members": [{"journal_index": 0 if same_journal else index, "account_id": row["account_id"],
                            "expected_state_id": row["state_id"]}
                           for index, row in enumerate(accounts)], "terms": terms.body()}
    return roots, clock, accounts, request


def test_reciprocal_enrollment_blocks_isolated_decisions(tmp_path, monkeypatch):
    from gym.services import paper_order_actions
    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_paper_order_actions import admission

    roots, clock, accounts, request = enrollment_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_order_actions, "now_utc", lambda: clock[0])
    result = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    assert result["registered"] and not result["funded_authority"]
    assert len(result["journal_refs"]) == 2
    clock[0] += timedelta(seconds=1)
    source_fixture(tmp_path / "evidence")
    for root, account in zip(roots, accounts, strict=True):
        value = decision()
        value["mandate"]["account_id"] = account["account_id"]
        value.update(as_of=clock[0].isoformat())
        with pytest.raises(ValueError, match="enrolled portfolio"):
            persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
        order = admission(at=clock[0])
        order["account_id"] = account["account_id"]
        order["operation"]["decision"]["mandate"]["account_id"] = account["account_id"]
        order["operation"]["decision"]["proposals"][0]["account_id"] = account["account_id"]
        with pytest.raises(ValueError, match="enrolled portfolio"):
            paper_order_actions.apply_paper_order_action(root, order, evidence_root=tmp_path / "evidence")
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    clock[0] += timedelta(minutes=10)
    assert enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]]) == result


def test_portfolio_enrollment_rolls_back_all_journals(tmp_path, monkeypatch):
    from gym.services import paper_portfolio_enrollment as enrollment

    roots, _, accounts, request = enrollment_fixture(tmp_path, monkeypatch)
    append = enrollment._append_enrollment

    def interrupted(registry, body):
        result = append(registry, body)
        if registry.root == roots[1]:
            raise RuntimeError("interrupted reciprocal enrollment")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(enrollment, "_append_enrollment", interrupted)
        with pytest.raises(RuntimeError, match="interrupted reciprocal enrollment"):
            enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    for root, account in zip(roots, accounts, strict=True):
        with ExperimentRegistry(root, store="demo") as registry:
            assert enrollment.current_enrollment(registry, request["owner_id"], request["mandate_id"]) is None
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    assert enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])["registered"]


def test_enrolled_policy_requires_reciprocal_current_terms_and_exact_anchors(tmp_path, monkeypatch):
    import copy
    from contextlib import ExitStack

    from gym.domain.spot_risk import SpotAdmissionRisk
    from gym.services import paper_portfolio_enrollment as enrollment

    roots, clock, accounts, request = enrollment_fixture(tmp_path, monkeypatch)
    result = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    risk = SpotAdmissionRisk(PortfolioRiskMandate.from_body(request["terms"]).policy, 0)
    states = {(ref, row["account_id"]): {row["state_id"]}
              for ref, row in zip(request["journal_refs"], accounts, strict=True)}
    cutoff = {"owner_id": request["owner_id"], "mandate_id": request["mandate_id"],
              "as_of": clock[0].isoformat()}
    with ExitStack() as stack:
        registries = {ref: stack.enter_context(ExperimentRegistry(root, store="demo"))
                      for ref, root in zip(request["journal_refs"], roots, strict=True)}
        assert enrollment.validate_enrolled_portfolio(registries, cutoff, states, risk, clock[0]) == result["enrollment_sha256"]
        first, second = request["journal_refs"]
        with pytest.raises(ValueError, match="portfolio membership"):
            enrollment.validate_enrolled_portfolio({first: registries[first]}, cutoff, states, risk, clock[0])
        with pytest.raises(ValueError, match="portfolio membership"):
            enrollment.validate_enrolled_portfolio({first: registries[first], second: registries[first]},
                                                   cutoff, states, risk, clock[0])
        future = {**cutoff, "as_of": (clock[0] + timedelta(microseconds=1)).isoformat()}
        with pytest.raises(ValueError, match="future"):
            enrollment.validate_enrolled_portfolio(registries, future, states, risk, clock[0])
        changed = copy.deepcopy(risk.body())
        changed["max_gross_weight"] = "1"
        with pytest.raises(ValueError, match="exact registered risk"):
            enrollment.validate_enrolled_portfolio(registries, cutoff, states, SpotAdmissionRisk.from_body(changed), clock[0])
        with pytest.raises(ValueError, match="membership"):
            enrollment.validate_enrolled_portfolio(registries, cutoff, {next(iter(states)): next(iter(states.values()))},
                                                   risk, clock[0])
        missing = {key: set() for key in states}
        with pytest.raises(ValueError, match="registered state"):
            enrollment.validate_enrolled_portfolio(registries, cutoff, missing, risk, clock[0])
        with pytest.raises(ValueError, match="expired"):
            enrollment.validate_enrolled_portfolio(registries, cutoff, states, risk, clock[0] + timedelta(minutes=5))


def test_enrollment_renewal_is_fixed_membership_and_historical_retry(tmp_path, monkeypatch):
    import copy
    from dataclasses import replace

    from gym.services import paper_portfolio_enrollment as enrollment

    roots, clock, _, request = enrollment_fixture(tmp_path, monkeypatch)
    first = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    clock[0] += timedelta(minutes=6)
    terms = PortfolioRiskMandate.from_body(request["terms"])
    renewed = copy.deepcopy(request)
    renewed["terms"] = replace(terms, mandate_id="group-policy-2", supersedes=terms.mandate_id,
                               valid_from=clock[0], expires_at=clock[0] + timedelta(minutes=5)).body()
    bad = copy.deepcopy(renewed)
    bad["terms"]["supersedes"] = None
    with pytest.raises(ValueError, match="predecessor"):
        enrollment.enroll_paper_portfolio(roots[0], bad, peer_roots=[roots[1]])
    second = enrollment.enroll_paper_portfolio(roots[0], renewed, peer_roots=[roots[1]])
    assert first["enrollment_sha256"] != second["enrollment_sha256"]
    assert enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]]) == first
    reversed_request = copy.deepcopy(renewed)
    reversed_request["journal_refs"].reverse()
    for member in reversed_request["members"]:
        member["journal_index"] = 1 - member["journal_index"]
    assert enrollment.enroll_paper_portfolio(roots[1], reversed_request, peer_roots=[roots[0]]) == second
    for root in roots:
        with ExperimentRegistry(root, store="demo") as registry:
            assert enrollment.current_enrollment(registry, request["owner_id"], request["mandate_id"])["enrollment_sha256"] == second["enrollment_sha256"]


def test_enrollment_retry_refuses_independently_restored_counterpart(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    from gym.services import paper_portfolio_enrollment as enrollment

    roots, _, _, request = enrollment_fixture(tmp_path, monkeypatch)
    backup = tmp_path / "before-enrollment.sqlite"
    peer_path = roots[1] / "experiments.sqlite3"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    with pytest.raises(ValueError, match="counterpart is missing"):
        enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])


def test_enrollment_cli(tmp_path, monkeypatch, capsys):
    import json

    from gym.cli import main

    roots, _, _, request = enrollment_fixture(tmp_path, monkeypatch)
    packet = tmp_path / "enrollment.json"
    packet.write_text(json.dumps(request), encoding="utf-8")
    assert main(["workbench", "paper-portfolio-enroll", str(roots[0]), str(packet), "--peer-root", str(roots[1])]) == 0
    assert json.loads(capsys.readouterr().out)["registered"] is True


def test_single_journal_enrollment_retains_all_local_members(tmp_path, monkeypatch):
    from gym.services import paper_portfolio_enrollment as enrollment

    roots, _, accounts, request = enrollment_fixture(tmp_path, monkeypatch, same_journal=True)
    result = enrollment.enroll_paper_portfolio(roots[0], request)
    assert result["registered"] and result["journal_refs"] == request["journal_refs"]
    for account in accounts:
        assert persistent_paper.read_paper_account(roots[0], account["account_id"]) == account


def test_eight_journal_enrollment_and_mode_restoration(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing
    from dataclasses import replace

    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_persistent_paper import opening

    roots, _, accounts, request = enrollment_fixture(tmp_path, monkeypatch)
    roots, accounts = list(roots), list(accounts)
    for index in range(2, 8):
        root = tmp_path / f"member-{index}"
        account = persistent_paper.initialize_paper_account(root, {**opening(), "account_id": f"member-{index}",
            "initialization_id": f"opening-{index}"})
        roots.append(root)
        accounts.append(account)
        request["journal_refs"].append(digest(str((root / "experiments.sqlite3").resolve())))
        request["members"].append({"journal_index": index, "account_id": account["account_id"],
                                   "expected_state_id": account["state_id"]})
    terms = PortfolioRiskMandate.from_body(request["terms"])
    request["terms"] = replace(terms, scopes=tuple(sorted((account_scope(row["account_id"]) for row in accounts),
                                                         key=lambda scope: scope.account_id))).body()
    modes = ["delete" if index % 2 else "wal" for index in range(8)]
    for root, mode in zip(roots, modes, strict=True):
        with closing(sqlite3.connect(root / "experiments.sqlite3")) as conn:
            assert conn.execute(f"PRAGMA journal_mode={mode}").fetchone()[0] == mode
    receipt = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    assert len(receipt["journal_refs"]) == 8
    for root, mode in zip(roots, modes, strict=True):
        with closing(sqlite3.connect(root / "experiments.sqlite3")) as conn:
            assert conn.execute("PRAGMA journal_mode").fetchone()[0] == mode
        with ExperimentRegistry(root, store="demo") as registry:
            assert enrollment.current_enrollment(registry, request["owner_id"], request["mandate_id"])["enrollment_sha256"] == receipt["enrollment_sha256"]


def test_guarded_native_execution_uses_registered_policy(tmp_path, monkeypatch):
    import copy

    from gym.domain.spot_risk import SpotAdmissionRisk
    from gym.services import paper_order_actions
    from gym.services import paper_portfolio_enrollment as enrollment
    from tests.test_paper_order_actions import admission

    roots, clock, accounts, request = enrollment_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_order_actions, "now_utc", lambda: clock[0])
    registered = enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    clock[0] += timedelta(seconds=1)
    source_fixture(tmp_path / "evidence")
    order = admission(at=clock[0], target="0.1")
    risk = SpotAdmissionRisk(PortfolioRiskMandate.from_body(request["terms"]).policy, 0)
    order["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1",
        "journal_refs": request["journal_refs"], "members": request["members"], "risk": risk.body()}
    changed = copy.deepcopy(order)
    changed["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    with pytest.raises(ValueError, match="exact registered risk"):
        paper_order_actions.apply_paper_order_action(roots[0], changed, evidence_root=tmp_path / "evidence",
                                                    peer_roots=[roots[1]])
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == accounts[0]
    result = paper_order_actions.apply_paper_order_action(roots[0], order, evidence_root=tmp_path / "evidence",
                                                         peer_roots=[roots[1]])
    assert result["report"]["portfolio_guard"]["enrollment_sha256"] == registered["enrollment_sha256"]
    assert result["pending_order_ids"] and not result["report"]["funded_authority"]


def _guard_boundary_fixture(tmp_path, monkeypatch, *, single_journal=False, enrolled=True):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from gym.services import paper_enrollment_records
    from gym.services import paper_portfolio_enrollment as enrollment

    at = datetime(2026, 12, 14, tzinfo=UTC)
    roots = (tmp_path / "first", tmp_path / "second")
    refs = tuple(digest(str((root / "experiments.sqlite3").resolve())) for root in roots)
    member_refs = (refs[0], refs[0] if single_journal else refs[1])
    members = [{"journal_ref": ref, "account_id": key, "expected_state_id": key * 64}
               for ref, key in zip(member_refs, ("a", "b"), strict=True)]
    body = {"members": members}
    record = {"enrollment": body, "recorded_at": at.isoformat()} if enrolled else None
    registries = {ref: SimpleNamespace(root=root, record=record)
                  for ref, root in zip(refs, roots, strict=True) if ref in member_refs}
    states = {(row["journal_ref"], row["account_id"]): {row["expected_state_id"]} for row in members}
    terms = SimpleNamespace(valid_from=at, expires_at=at + timedelta(minutes=5))
    risk = SimpleNamespace(body=lambda: {"max_gross_weight": "1/2"})
    for target in (enrollment, paper_enrollment_records):
        monkeypatch.setattr(target, "current_enrollment", lambda registry, *_args: registry.record)
        monkeypatch.setattr(target, "_terms", lambda _body: (terms, risk))
    request = {"owner_id": "owner", "mandate_id": "mandate", "as_of": at.isoformat()}
    return enrollment, registries, request, states, risk, at, digest(body)


@pytest.mark.parametrize("case", ["missing", "misbound", "empty", "unenrolled_missing"])
def test_enrollment_guard_rejects_missing_or_misbound_state_journals(tmp_path, monkeypatch, case):
    enrollment, registries, request, states, risk, at, _ = _guard_boundary_fixture(
        tmp_path, monkeypatch, enrolled=case != "unenrolled_missing")
    first, second = registries
    if case == "misbound":
        registries[second] = registries[first]
    elif case == "empty":
        registries.clear()
        states.clear()
    else:
        del registries[second]
    with pytest.raises(ValueError, match="portfolio membership"):
        enrollment.validate_enrolled_portfolio(registries, request, states, risk, at)


@pytest.mark.parametrize("single_journal, enrolled", [(False, True), (True, True), (False, False)])
def test_enrollment_guard_accepts_complete_bound_state_journals(tmp_path, monkeypatch, single_journal, enrolled):
    enrollment, registries, request, states, risk, at, identity = _guard_boundary_fixture(
        tmp_path, monkeypatch, single_journal=single_journal, enrolled=enrolled)
    assert enrollment.validate_enrolled_portfolio(registries, request, states, risk, at) == (
        identity if enrolled else None)


def test_enrollment_guard_rejects_decision_after_consumption(tmp_path, monkeypatch):
    enrollment, registries, request, states, risk, at, _ = _guard_boundary_fixture(tmp_path, monkeypatch)
    request["as_of"] = (at + timedelta(microseconds=1)).isoformat()
    with pytest.raises(ValueError, match="future"):
        enrollment.validate_enrolled_portfolio(registries, request, states, risk, at)


def test_enrollment_guard_rejects_missing_record_even_with_bound_journals(tmp_path, monkeypatch):
    enrollment, registries, request, states, risk, at, _ = _guard_boundary_fixture(tmp_path, monkeypatch)
    registries[next(iter(registries))].record = None
    with pytest.raises(ValueError, match="counterpart is missing"):
        enrollment.validate_enrolled_portfolio(registries, request, states, risk, at)


def test_enrollment_guard_rejects_missing_registered_state_anchor(tmp_path, monkeypatch):
    enrollment, registries, request, states, risk, at, _ = _guard_boundary_fixture(tmp_path, monkeypatch)
    states[next(iter(states))].clear()
    with pytest.raises(ValueError, match="registered state"):
        enrollment.validate_enrolled_portfolio(registries, request, states, risk, at)
