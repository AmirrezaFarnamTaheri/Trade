"""Atomic multi-account FX execution retains independent cash and recovery."""

import copy
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.cash_fx import CashFXPhase, CashFXTerms
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    paper_financial_actions,
    paper_portfolio_enrollment,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_cash_fx_settlement import terms
from tests.test_paper_account_transfers import separate_accounts, setup_accounts
from tests.test_persistent_financial_actions import balances, instruction


@pytest.fixture(params=[False, True], ids=["same-journal", "cross-journal"])
def batch(tmp_path, monkeypatch, request):
    if request.param == "risk":
        from gym.services import experiment_registry
        from tests.support import START
        from tests.test_persistent_paper import opening

        roots, clock = (tmp_path / "source", tmp_path / "destination"), [START]
        for module in (persistent_paper, experiment_registry):
            monkeypatch.setattr(module, "now_utc", lambda: clock[0])
        source = persistent_paper.initialize_paper_account(roots[0], {
            **opening(), "opening_cash": "200", "opening_positions": [
                {"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "100"}]})
        destination = persistent_paper.initialize_paper_account(roots[1], {
            **opening(), "account_id": "destination", "initialization_id": "destination-opening",
            "opening_cash": "200", "opening_positions": []})
    elif request.param:
        roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    else:
        root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
        roots = (root,)
    accounts = (source, destination)
    for module in (paper_portfolio_enrollment, paper_financial_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    marks, cash_marks = {"BTC": Fraction(100), "ETH": Fraction(10)}, {"TMN": Fraction(1, 120001), "USD": Fraction(1)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(3, 10) if request.param == "risk" else Fraction(1, 2),
                                 illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)
    mandate = PortfolioRiskMandate("batch-policy", tuple(account_scope(row["account_id"]) for row in accounts),
                                  policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index if request.param else 0, "account_id": row["account_id"],
                "expected_state_id": row["state_id"]} for index, row in enumerate(accounts)]
    enrollment = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
                  "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": mandate.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], enrollment, peer_roots=roots[1:])
    clock[0] += timedelta(seconds=1)
    quote = terms(send_at=clock[0], arrive_at=clock[0] + timedelta(minutes=10),
                  quote_observed_at=clock[0] - timedelta(seconds=1), quote_known_at=clock[0],
                  quote_expires_at=clock[0] + timedelta(minutes=1), rights_expires_at=clock[0] + timedelta(minutes=1))
    second = replace(quote, conversion_id="exchange-2", quote_evidence_ref="finite-quote-2",
                     destination_scale=AssetScaleSpec("USD", 2), rate_numerator=1, destination_fee_quanta=1)
    actions = [instruction(clock[0], 1, CashFXPhase.EXECUTE.value, term.body(), f"batch-leg-{index}", row["account_id"])
               for index, (term, row) in enumerate(zip((quote, second), accounts, strict=True))]
    for action, row in zip(actions, accounts, strict=True):
        action.update(owner_id=row["owner_id"], mandate_id=row["mandate_id"])
    packet = {"schema": "tradinggym-paper-fx-batch/1", "request_id": "fx-batch-one", "actions": actions,
              "portfolio_guard": {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                                  "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}}
    return roots, clock, accounts, packet


def apply(batch):
    from gym.services.paper_fx_batch import apply_paper_fx_batch

    roots, _, _, packet = batch
    return apply_paper_fx_batch(roots[0], packet, peer_roots=roots[1:])


def assert_unchanged(batch):
    roots, _, accounts, _ = batch
    for index, account in enumerate(accounts):
        root = roots[index if len(roots) == 2 else 0]
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


def test_atomic_fx_batch_and_delayed_closure(batch):
    roots, clock, accounts, packet = batch
    result = apply(batch)
    first, second = (result["states"][row["account_id"]] for row in accounts)
    assert first["revision"] == second["revision"] == 2
    assert balances(first)["TMN", "CLEARING_UNSETTLED", "cash-fx:exchange-1"] == 119901
    assert balances(second)["USD", "CLEARING_UNSETTLED", "cash-fx:exchange-2"] == 99
    assert balances(first)["USDT", "ASSET_AVAILABLE", ""] == 998989999
    assert balances(second)["USDT", "ASSET_AVAILABLE", ""] == 8989999
    assert result["funded_authority"] is False
    assert first["report"]["portfolio_guard"]["fx_batch_sha256"] == result["batch_sha256"]
    assert first["report"]["portfolio_guard"]["bounds"] == second["report"]["portfolio_guard"]["bounds"]
    status_request = {"schema": paper_portfolio_enrollment.STATUS_SCHEMA, "owner_id": accounts[0]["owner_id"],
                      "mandate_id": accounts[0]["mandate_id"]}
    status = paper_portfolio_enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:])
    reviews = status["recovery_schedule"]["reviews"]
    assert len(reviews) == 2 and all(row["kind"] == "FX_SETTLEMENT_REVIEW" for row in reviews)
    assert {row["origin_state_id"] for row in reviews} == {first["state_id"], second["state_id"]}
    assert all(row["status"] == "WAIT_UNTIL_DUE" for row in reviews)
    assert status["recovery_schedule"]["next_review_at"] == packet["actions"][0]["operation"]["terms"]["arrive_at"]
    clock[0] += timedelta(minutes=10)
    due = paper_portfolio_enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:])
    assert due["checkpoint_sha256"] == status["checkpoint_sha256"]
    assert all(row["status"] == "REVIEW_DUE" for row in due["recovery_schedule"]["reviews"])
    for index, account in enumerate(accounts):
        quote = CashFXTerms.from_body(packet["actions"][index]["operation"]["terms"])
        settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), f"settle-{index}", account["account_id"])
        settle.update(owner_id=account["owner_id"], mandate_id=account["mandate_id"])
        root = roots[index if len(roots) == 2 else 0]
        final = paper_financial_actions.apply_paper_financial_action(root, settle)
        assert final["revision"] == 3
        assert balances(final)[quote.destination_scale.asset, "ASSET_AVAILABLE", ""] == quote.destination_credit_quanta
    closed = paper_portfolio_enrollment.inspect_enrolled_portfolio(roots[0], status_request, peer_roots=roots[1:])
    assert not closed["recovery_schedule"]["reviews"]
    assert apply(batch) == result
    changed = copy.deepcopy(packet)
    changed["actions"][1]["request_id"] = "different-leg"
    with pytest.raises(ValueError, match="identity"):
        apply((*batch[:3], changed))


def test_batch_rejects_duplicate_quote_and_stale_state(batch):
    _, _, _, packet = batch
    changed = copy.deepcopy(packet)
    changed["actions"][1]["operation"]["terms"]["quote_evidence_ref"] = changed["actions"][0]["operation"]["terms"]["quote_evidence_ref"]
    with pytest.raises(ValueError, match="quote"):
        apply((*batch[:3], changed))
    changed = copy.deepcopy(packet)
    changed["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        apply((*batch[:3], changed))
    assert_unchanged(batch)


def test_batch_rejects_insufficient_peer_cash(batch):
    _, _, _, packet = batch
    changed = copy.deepcopy(packet)
    quote = CashFXTerms.from_body(changed["actions"][1]["operation"]["terms"])
    changed["actions"][1]["operation"]["terms"] = replace(quote, source_quanta=20_000_000, max_source_quanta=20_000_000).body()
    with pytest.raises(ValueError, match="ASSET_AVAILABLE|custody|balance|cash"):
        apply((*batch[:3], changed))
    assert_unchanged(batch)


def test_batch_rolls_back_after_second_publication(batch, monkeypatch):
    original = paper_financial_actions.append_account_state

    def interrupted(*args, **kwargs):
        record = original(*args, **kwargs)
        if record["account_id"] == "destination":
            raise RuntimeError("interrupted batch")
        return record

    with monkeypatch.context() as fault:
        fault.setattr(paper_financial_actions, "append_account_state", interrupted)
        with pytest.raises(RuntimeError, match="interrupted batch"):
            apply(batch)
    assert_unchanged(batch)
    assert apply(batch)["states"]["destination"]["revision"] == 2


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_retry_detects_independent_restore(batch, tmp_path):
    roots, _, _, _ = batch
    peer_path = roots[1] / "experiments.sqlite3"
    backup = tmp_path / "before-fx-batch.sqlite"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    apply(batch)
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    with pytest.raises(ValueError, match="counterpart"):
        apply(batch)


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_restored_peer_cannot_admit_new_fx_after_batch(batch, tmp_path):
    roots, clock, accounts, packet = batch
    peer_path = roots[1] / "experiments.sqlite3"
    backup = tmp_path / "before-fx-batch.sqlite"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    for action in packet["actions"]:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        action["operation"]["terms"] = replace(quote, arrive_at=clock[0] + timedelta(seconds=1)).body()
    apply(batch)
    clock[0] += timedelta(seconds=1)
    quote = CashFXTerms.from_body(packet["actions"][0]["operation"]["terms"])
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), "close-source", accounts[0]["account_id"])
    settle.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    closed = paper_financial_actions.apply_paper_financial_action(roots[0], settle)
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    # Use the current histories rather than stale caller assertions. The
    # restored peer still has its enrollment but no batch completion receipt.
    clock[0] += timedelta(seconds=1)
    quote = replace(quote, conversion_id="next-exchange", quote_evidence_ref="fresh-quote",
                    send_at=clock[0], arrive_at=clock[0] + timedelta(seconds=1))
    request = instruction(clock[0], 3, CashFXPhase.EXECUTE.value, quote.body(), "next-fx", accounts[0]["account_id"])
    request.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    request["portfolio_guard"] = copy.deepcopy(packet["portfolio_guard"])
    request["portfolio_guard"]["members"][0]["expected_state_id"] = closed["state_id"]
    with pytest.raises(ValueError, match="counterpart"):
        paper_financial_actions.apply_paper_financial_action(roots[0], request, peer_roots=[roots[1]])
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == closed


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_completion_receipt_failure_rolls_back_all_journals(batch, monkeypatch):
    from gym.services.experiment_registry import RegistryEventView
    from gym.services.paper_fx_batch import RECORD

    roots, _, _, _ = batch
    append = RegistryEventView.append

    def interrupted(registry, kind, parent, value):
        result = append(registry, kind, parent, value)
        if registry.root == roots[1] and value.get("record_type") == RECORD:
            raise RuntimeError("interrupted reciprocal batch receipt")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(RegistryEventView, "append", interrupted)
        with pytest.raises(RuntimeError, match="interrupted reciprocal batch receipt"):
            apply(batch)
    assert_unchanged(batch)
    assert apply(batch)["states"]["destination"]["revision"] == 2


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_cli(batch, tmp_path, capsys):
    import json

    from gym.cli import main

    roots, _, _, packet = batch
    path = tmp_path / "fx-batch.json"
    path.write_text(json.dumps(packet), encoding="utf-8")
    assert main(["workbench", "paper-fx-batch", str(roots[0]), str(path), "--peer-root", str(roots[1])]) == 0
    assert json.loads(capsys.readouterr().out) == apply(batch)


@pytest.mark.parametrize("batch", ["risk"], indirect=True)
def test_combined_fx_losses_are_assessed_together(batch):
    from gym.services.paper_account_transfers import atomic_paper_journals
    from gym.services.paper_fx_batch import _actions, _prepare_effects
    from gym.services.paper_workspace import prepare_enrolled_cash_guard

    roots, clock, _, packet = batch
    for action in packet["actions"]:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        action["operation"]["terms"] = replace(quote, source_quanta=60_000_000, max_source_quanta=60_000_000,
                                               source_fee_quanta=0, rate_numerator=1,
                                               rate_denominator=1 if quote.destination_scale.asset == "TMN" else 100,
                                               destination_fee_quanta=0).body()
    refs = packet["portfolio_guard"]["journal_refs"]
    actions = _actions(packet, refs)
    paths = {ref: root / "experiments.sqlite3" for ref, root in zip(refs, roots, strict=True)}
    with atomic_paper_journals(paths, store="demo") as registries:
        assessment = prepare_enrolled_cash_guard(registries, refs, actions[0][1], consumed_at=clock[0])
        for action in actions:
            _, report = _prepare_effects(registries, [action], assessment, clock[0])
            assert report.allowed
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        apply(batch)
    assert_unchanged(batch)


def plan_packet(packet, *, weights=None, budget="1"):
    return {**packet, "schema": "tradinggym-paper-fx-plan/1", "max_marked_loss_quote": budget,
            "target_cash_weights": weights if weights is not None else {
                "USDT": str(Fraction(1008, 1010)), "USD": str(Fraction(1, 1010)), "TMN": str(Fraction(1, 1010))}}


def journal_metadata(roots):
    metadata = []
    for root in roots:
        with closing(sqlite3.connect((root / "experiments.sqlite3").as_uri() + "?mode=ro", uri=True)) as conn:
            metadata.append((conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                             conn.execute("PRAGMA journal_mode").fetchone()[0]))
    return metadata


def test_fx_plan_is_read_only_and_produces_an_executable_atomic_batch(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, accounts, packet = batch
    before = journal_metadata(roots)
    result = plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    assert result["status"] == "PROPOSED"
    assert result["selected_account_ids"] == sorted(row["account_id"] for row in accounts)
    assert result["read_only"] and not result["atomic_admission"] and not result["funded_authority"]
    assert Fraction(result["deviation_after"]) < Fraction(result["deviation_before"])
    assert result["before_values"] == {"USDT": "1010", "TMN": "0", "USD": "0"}
    assert result["execution"]["request"] == packet and result["execution"]["command"] == "paper-fx-batch"
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    assert apply((*batch[:3], result["execution"]["request"]))["states"]["destination"]["revision"] == 2


def test_fx_plan_can_select_no_trade(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, _, packet = batch
    before = journal_metadata(roots)
    result = plan_paper_fx_batch(roots[0], plan_packet(packet, weights={"USDT": "1", "USD": "0", "TMN": "0"}),
                                peer_roots=roots[1:])
    assert result["status"] == "NO_IMPROVING_FEASIBLE_ALLOCATION"
    assert result["selected_account_ids"] == [] and result["execution"] is None
    assert result["deviation_before"] == result["deviation_after"] == "0"
    assert journal_metadata(roots) == before
    assert_unchanged(batch)


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_fx_plan_single_peer_conversion_reorders_the_guard_and_reuses_native_execution(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, accounts, packet = batch
    result = plan_paper_fx_batch(roots[0], plan_packet(packet, weights={
        "USDT": str(Fraction(1009, 1010)), "USD": str(Fraction(1, 1010)), "TMN": "0"}), peer_roots=roots[1:])
    assert result["selected_account_ids"] == [accounts[1]["account_id"]]
    execution = result["execution"]
    assert execution["command"] == "paper-financial-action"
    assert execution["journal_refs"] == list(reversed(packet["portfolio_guard"]["journal_refs"]))
    final = paper_financial_actions.apply_paper_financial_action(roots[1], execution["request"], peer_roots=[roots[0]])
    assert balances(final)["USD", "CLEARING_UNSETTLED", "cash-fx:exchange-2"] == 99
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == accounts[0]


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_fx_plan_is_not_authority_to_execute_after_a_member_changes(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, clock, accounts, packet = batch
    planned = plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    policy = SpotAdmissionRisk.from_body(packet["portfolio_guard"]["risk"]).policy
    mandate = PortfolioRiskMandate("local-peer-policy", (account_scope(accounts[1]["account_id"]),),
                                  policy, clock[0], clock[0] + timedelta(minutes=3), "declared-marks", "declared-rights")
    update = instruction(clock[0], 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "advance-peer", accounts[1]["account_id"])
    update.update(owner_id=accounts[1]["owner_id"], mandate_id=accounts[1]["mandate_id"])
    advanced = paper_financial_actions.apply_paper_financial_action(roots[1], update)
    with pytest.raises(ValueError, match="state changed"):
        apply((*batch[:3], planned["execution"]["request"]))
    assert persistent_paper.read_paper_account(roots[1], accounts[1]["account_id"]) == advanced
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == accounts[0]


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_fx_plan_cli_is_read_only(batch, tmp_path, capsys):
    import json

    from gym.cli import main

    roots, _, _, packet = batch
    before = journal_metadata(roots)
    path = tmp_path / "fx-plan.json"
    path.write_text(json.dumps(plan_packet(packet)), encoding="utf-8")
    assert main(["workbench", "paper-fx-plan", str(roots[0]), str(path), "--peer-root", str(roots[1])]) == 0
    assert json.loads(capsys.readouterr().out)["read_only"] is True
    assert journal_metadata(roots) == before
    assert_unchanged(batch)


def test_fx_plan_selects_one_exact_size_per_account_and_preserves_quote_capacity(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, accounts, packet = batch
    smaller = copy.deepcopy(packet["actions"][0])
    smaller["request_id"] = "small-conversion"
    quote = CashFXTerms.from_body(smaller["operation"]["terms"])
    smaller["operation"]["terms"] = replace(quote, source_quanta=500_000, conversion_id="small-exchange").body()
    packet["actions"].insert(1, smaller)
    before = journal_metadata(roots)
    result = plan_paper_fx_batch(roots[0], plan_packet(packet, weights={
        "USDT": str(Fraction(2017, 2020)), "USD": str(Fraction(1, 1010)), "TMN": str(Fraction(1, 2020))}),
                                peer_roots=roots[1:])
    assert result["selected_account_ids"] == sorted(row["account_id"] for row in accounts)
    assert result["selected_request_ids"] == ["small-conversion", packet["actions"][2]["request_id"]]
    assert result["subsets_considered"] == 6
    execution = result["execution"]
    assert execution["command"] == "paper-fx-batch"
    assert execution["request"]["actions"] == [smaller, packet["actions"][2]]
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    with pytest.raises(ValueError, match="distinct account"):
        apply(batch)
    executed = apply((*batch[:3], execution["request"]))
    first = executed["states"][accounts[0]["account_id"]]
    assert balances(first)["TMN", "CLEARING_UNSETTLED", "cash-fx:small-exchange"] == 59900
    assert balances(first)["USDT", "ASSET_AVAILABLE", ""] == 999490000


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_fx_plan_rejects_duplicate_candidate_ids_and_inconsistent_shared_quotes(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, _, packet = batch
    duplicate = copy.deepcopy(packet["actions"][0])
    packet["actions"].insert(1, duplicate)
    with pytest.raises(ValueError, match="distinct candidate request"):
        plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    duplicate["request_id"] = "alternate"
    quote = CashFXTerms.from_body(duplicate["operation"]["terms"])
    duplicate["operation"]["terms"] = replace(quote, rate_numerator=quote.rate_numerator + 1).body()
    with pytest.raises(ValueError, match="distinct quote evidence"):
        plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    packet["actions"].pop(1)
    packet["actions"][1]["operation"]["terms"]["quote_evidence_ref"] = packet["actions"][0]["operation"]["terms"]["quote_evidence_ref"]
    with pytest.raises(ValueError, match="distinct quote evidence"):
        plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    assert_unchanged(batch)


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_fx_plan_rejects_excessive_alternatives_before_native_preparation(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, _, packet = batch
    source = packet["actions"][0]
    for index in range(4):
        candidate = copy.deepcopy(source)
        candidate["request_id"] = f"additional-choice-{index}"
        packet["actions"].append(candidate)
    with pytest.raises(ValueError, match="four alternatives"):
        plan_paper_fx_batch(roots[0], plan_packet(packet), peer_roots=roots[1:])
    assert_unchanged(batch)


def test_fx_plan_sizes_native_candidate_from_destination_quanta(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, _, packet = batch
    before = journal_metadata(roots)
    value = plan_packet(packet)
    candidate = packet["actions"][0]["request_id"]
    value["destination_credit_targets"] = {candidate: "59900"}
    result = plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    assert result["sizing"][candidate]["source_quanta"] == "499996"
    assert result["sizing"][candidate]["source_debit_quanta"] == "509996"
    assert result["sizing"][candidate]["destination_credit_quanta"] == "59900"
    assert result["status"] == "PROPOSED"
    assert result["execution"]["request"]["actions"][0]["operation"]["terms"]["source_quanta"] == "499996"
    assert packet["actions"][0]["operation"]["terms"]["source_quanta"] == "1000001"
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    value["destination_credit_targets"][candidate] = "999999999"
    with pytest.raises(ValueError, match="capacity|cash"):
        plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    assert journal_metadata(roots) == before


def test_fx_plan_derives_candidate_sizes_without_aggregate_gap_overshoot(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, _, packet = batch
    before = journal_metadata(roots)
    value = plan_packet(packet)
    value["derive_cash_targets"] = True
    result = plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    assert result["status"] == "PROPOSED"
    assert result["sizing"] and all(row["status"] == "SIZED" for row in result["sizing"].values())
    for asset, target in result["target_values"].items():
        initial, projected = Fraction(result["before_values"][asset]), Fraction(result["projected_values"][asset])
        assert min(initial, Fraction(target)) <= projected <= max(initial, Fraction(target))
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    value["target_cash_weights"] = {"USDT": "1", "USD": "0", "TMN": "0"}
    no_trade = plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    assert no_trade["status"] == "NO_IMPROVING_FEASIBLE_ALLOCATION" and no_trade["execution"] is None
    assert all(row["status"] == "NO_FEASIBLE_GAP" for row in no_trade["sizing"].values())
    assert journal_metadata(roots) == before


def test_fx_filtered_peer_candidates_keep_original_planning_guard_anchor():
    from gym.services.paper_fx_batch import _actions

    refs = ["a" * 64, "b" * 64]
    quote = terms()
    peer_quote = replace(quote, conversion_id="peer-quote", quote_evidence_ref="peer-evidence",
                         destination_scale=AssetScaleSpec("USD", 2), rate_numerator=1, destination_fee_quanta=1)
    local = instruction(quote.send_at, 1, CashFXPhase.EXECUTE.value, quote.body(), "local", "local")
    peer = instruction(peer_quote.send_at, 1, CashFXPhase.EXECUTE.value, peer_quote.body(), "peer", "peer")
    guard = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
             "members": [{"journal_index": i, "account_id": key, "expected_state_id": str(i + 1) * 64}
                         for i, key in enumerate(("local", "peer"))], "risk": {"minimum_quote_proceeds": "0"}}
    packet = {"schema": "tradinggym-paper-fx-batch/1", "request_id": "batch", "portfolio_guard": guard,
              "actions": [local, peer]}
    assert len(_actions(packet, refs, planning=True)) == 2
    filtered = {**packet, "actions": [peer]}
    with pytest.raises(ValueError, match="local proposal member"):
        _actions(filtered, refs, planning=True)
    result = _actions(filtered, refs, planning=True, planning_anchor="local")
    assert len(result) == 1
    ref, request, resolved_quote = result[0]
    assert ref == refs[1] and resolved_quote == peer_quote
    assert request["portfolio_guard"]["journal_refs"] == refs[::-1]
    assert request["portfolio_guard"]["members"] == [
        {**row, "journal_index": 1 - row["journal_index"]} for row in guard["members"]]
    with pytest.raises(ValueError, match="local proposal member"):
        _actions(filtered, refs, planning=True, planning_anchor="peer")
    with pytest.raises(ValueError, match="local account"):
        _actions(filtered, refs, planning=True, planning_anchor="unknown")
    with pytest.raises(ValueError, match="planning"):
        _actions(packet, refs, planning_anchor="local")


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_automatic_fx_gap_plan_retains_feasible_peer_after_removing_primary(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, accounts, packet = batch
    before = journal_metadata(roots)
    value = plan_packet(packet, weights={
        "USDT": str(Fraction(1009, 1010)), "USD": str(Fraction(1, 1010)), "TMN": "0"})
    value["derive_cash_targets"] = True
    result = plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    primary, peer = (row["request_id"] for row in packet["actions"])
    assert result["status"] == "PROPOSED"
    assert result["sizing"][primary]["status"] == "NO_FEASIBLE_GAP"
    assert result["sizing"][peer]["status"] == "SIZED"
    assert result["selected_request_ids"] == [peer]
    assert result["selected_account_ids"] == [accounts[1]["account_id"]]
    assert result["execution"]["command"] == "paper-financial-action"
    execution = result["execution"]
    assert execution["journal_refs"] == packet["portfolio_guard"]["journal_refs"][::-1]
    assert 0 < int(result["sizing"][peer]["destination_credit_quanta"]) <= 100
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    final = paper_financial_actions.apply_paper_financial_action(roots[1], execution["request"], peer_roots=[roots[0]])
    assert balances(final)["USD", "CLEARING_UNSETTLED", "cash-fx:exchange-2"] == int(
        result["sizing"][peer]["destination_credit_quanta"])
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == accounts[0]


def shared_gap_fixture(*, alternatives=1):
    from gym.domain.accounting.double_entry_ledger import AccountClass, LedgerAccount

    quote = terms(max_source_quanta=3_000_000)
    peer = replace(quote, conversion_id="peer-quote", quote_evidence_ref="peer-evidence",
                   destination_scale=AssetScaleSpec("USD", 2), rate_numerator=1, destination_fee_quanta=1)
    marks, cash_marks = {"BTC": Fraction(100)}, {"TMN": Fraction(1, 120001), "USD": Fraction(1)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)
    inputs, actions = {}, []
    for key, native in (("first", quote), ("second", peer)):
        scope = account_scope(key)
        inputs[scope] = (((LedgerAccount(native.source_scale, AccountClass.ASSET_AVAILABLE), 5_000_000),), ())
        for index in range(alternatives):
            candidate = replace(native, conversion_id=f"{key}-conversion-{index}",
                                quote_evidence_ref=f"{key}-evidence-{index}")
            request = {"request_id": f"{key}-{index}", "account_id": key,
                       "operation": {"type": CashFXPhase.EXECUTE.value, "terms": candidate.body()}}
            actions.append((key, request, candidate))
    batch = {"actions": [request for _, request, _ in actions]}
    return batch, actions, policy, inputs, {"USDT": "0.7", "TMN": "0.15", "USD": "0.15"}


def test_automatic_gap_sizing_can_coordinate_two_destinations_sharing_source_cash():
    from gym.domain.accounting.cash_fx import CashFXEvent
    from gym.domain.accounting.double_entry_ledger import cash_fx_transaction
    from gym.domain.portfolio.paper_sizing import choose_cash_alternatives
    from gym.services.paper_fx_batch import _derive_gap_candidates

    batch, actions, policy, inputs, weights = shared_gap_fixture()
    generated, audit = _derive_gap_candidates(batch, actions, policy, inputs, weights)
    assert len(generated["actions"]) == 4
    assert len(batch["actions"]) == 2
    shared = {audit[key]["shared_gap_candidate_id"] for key in ("first-0", "second-0")}
    assert len(shared) == 2
    states = {}
    for request in generated["actions"]:
        key = request["request_id"]
        scope = account_scope(request["account_id"])
        quote = CashFXTerms.from_body(request["operation"]["terms"])
        balances = dict(inputs[scope][0])
        for posting in cash_fx_transaction(scope, CashFXEvent(CashFXPhase.EXECUTE, quote)).postings:
            balances[posting.account] = balances.get(posting.account, 0) + posting.delta_quanta
        states.setdefault(scope, {})[key] = (tuple(balances.items()), ())
        if key in shared:
            assert quote.source_debit_quanta <= 1_500_000
            assert audit[key]["derived_from_request_id"] in ("first-0", "second-0")
    baseline = choose_cash_alternatives(policy, inputs, {
        scope: {key: value for key, value in choices.items() if key not in shared}
        for scope, choices in states.items()}, weights, "1", respect_target_gaps=True)
    selected = choose_cash_alternatives(policy, inputs, states, weights, "1", respect_target_gaps=True)
    assert len(baseline["selected"]) == 1
    assert {key for _, key in selected["selected_candidates"]} == shared
    assert selected["risk_report"].allowed and selected["subsets_considered"] == 9
    assert selected["deviation_after"] < baseline["deviation_after"]
    assert all(min(selected["before_values"][key], target) <= selected["projected_values"][key] <=
               max(selected["before_values"][key], target) for key, target in selected["target_values"].items())
    reordered, reversed_audit = _derive_gap_candidates({"actions": batch["actions"][::-1]}, actions[::-1], policy, inputs, weights)
    assert reversed_audit == audit
    assert {row["request_id"]: row for row in reordered["actions"]} == {
        row["request_id"]: row for row in generated["actions"]}


@pytest.mark.parametrize("alternatives", [2, 4])
def test_automatic_gap_alternatives_count_accounts_not_quotes_and_preserve_search_bound(alternatives):
    from gym.services.paper_fx_batch import _derive_gap_candidates

    batch, actions, policy, inputs, weights = shared_gap_fixture(alternatives=alternatives)
    result, audit = _derive_gap_candidates(batch, actions, policy, inputs, weights)
    if alternatives == 2:
        assert len(result["actions"]) == 8
        for row in batch["actions"]:
            extra = audit[audit[row["request_id"]]["shared_gap_candidate_id"]]
            assert extra["source_debit_limit_quanta"] == "1500000"
    else:
        assert len(result["actions"]) == len(batch["actions"]) == 8
        assert all(row["shared_gap_status"] == "CANDIDATE_BOUND" for row in audit.values())


def test_automatic_gap_sizing_shares_destination_capacity_across_distinct_sources():
    from gym.domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
    from gym.services.paper_fx_batch import _derive_gap_candidates

    batch, actions, _, inputs, _ = shared_gap_fixture()
    second_ref, second_request, second_quote = actions[1]
    second_quote = replace(second_quote, source_scale=AssetScaleSpec("USD", 2),
                           destination_scale=AssetScaleSpec("TMN", 0), source_quanta=100,
                           max_source_quanta=300, source_fee_quanta=1, rate_numerator=120001,
                           destination_fee_quanta=100)
    second_request = {**second_request, "operation": {**second_request["operation"], "terms": second_quote.body()}}
    actions[1] = (second_ref, second_request, second_quote)
    batch["actions"][1] = second_request
    inputs[account_scope("second")] = (((LedgerAccount(second_quote.source_scale, AccountClass.ASSET_AVAILABLE), 500),), ())
    marks = {"BTC": Fraction(100)}
    cash_marks = {"USD": Fraction(1), "TMN": Fraction(1, 120001), "IRR": Fraction(1, 1200010)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)
    result, audit = _derive_gap_candidates(batch, actions, policy, inputs,
        {"USDT": "0.3", "USD": "0.3", "TMN": "0.3", "IRR": "0.1"})
    assert len(result["actions"]) == 4
    for request in batch["actions"]:
        shared = audit[audit[request["request_id"]]["shared_gap_candidate_id"]]
        assert shared["destination_credit_limit_quanta"] == "180001"
        assert int(shared["destination_credit_quanta"]) <= 180001


def test_automatic_gap_sizing_does_not_expand_past_combination_budget():
    from gym.domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
    from gym.services.paper_fx_batch import _derive_gap_candidates

    _, _, policy, _, _ = shared_gap_fixture()
    quote = terms(max_source_quanta=3_000_000)
    actions, inputs = [], {}
    for index in range(8):
        key = f"member-{index}"
        native = replace(quote, conversion_id=key, quote_evidence_ref=key)
        request = {"request_id": key, "account_id": key,
                   "operation": {"type": CashFXPhase.EXECUTE.value, "terms": native.body()}}
        actions.append((key, request, native))
        inputs[account_scope(key)] = (((LedgerAccount(native.source_scale, AccountClass.ASSET_AVAILABLE), 5_000_000),), ())
    batch = {"actions": [request for _, request, _ in actions]}
    result, audit = _derive_gap_candidates(batch, actions, policy, inputs, {"USDT": "0.8", "TMN": "0.2", "USD": "0"})
    assert len(result["actions"]) == 8
    assert all(row["shared_gap_status"] == "CANDIDATE_BOUND" for row in audit.values())


def test_automatic_fx_plan_coordinates_shared_source_cash_and_executes_atomically(batch):
    from gym.services.paper_fx_batch import plan_paper_fx_batch

    roots, _, accounts, packet = batch
    for action in packet["actions"]:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        action["operation"]["terms"] = replace(quote, max_source_quanta=3_000_000).body()
    value = plan_packet(packet, weights={
        "USDT": str(Fraction(1007, 1010)), "USD": str(Fraction(3, 2020)), "TMN": str(Fraction(3, 2020))})
    value["derive_cash_targets"] = True
    before = journal_metadata(roots)
    result = plan_paper_fx_batch(roots[0], value, peer_roots=roots[1:])
    shared = {result["sizing"][action["request_id"]]["shared_gap_candidate_id"] for action in packet["actions"]}
    assert result["status"] == "PROPOSED" and set(result["selected_request_ids"]) == shared
    assert result["subsets_considered"] == 9
    assert result["execution"]["command"] == "paper-fx-batch"
    chosen = result["execution"]["request"]["actions"]
    assert len(chosen) == 2 and sum(CashFXTerms.from_body(action["operation"]["terms"]).source_debit_quanta
                                   for action in chosen) <= 3_000_000
    assert journal_metadata(roots) == before
    assert_unchanged(batch)
    execution = result["execution"]["request"]
    final = apply((*batch[:3], execution))
    for action in chosen:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        account = next(row for row in accounts if row["account_id"] == action["account_id"])
        state = final["states"][action["account_id"]]
        assert balances(state)[quote.source_scale.asset, "ASSET_AVAILABLE", ""] == (
            balances(account)[quote.source_scale.asset, "ASSET_AVAILABLE", ""] - quote.source_debit_quanta)
        assert balances(state)[quote.destination_scale.asset, "CLEARING_UNSETTLED", f"cash-fx:{quote.conversion_id}"] == (
            quote.destination_credit_quanta)
    assert apply((*batch[:3], execution)) == final
