"""Persistent canonical paper balances, recovery and no implicit recapitalization."""

import copy

import pytest

from gym.domain.persistent_paper import (
    ACCOUNT_SCHEMA,
    MAX_REVISIONS,
    SCHEMA,
    validate_decision,
    validate_opening,
)
from gym.services.persistent_paper_snapshots import (
    account_projection,
    capture_journal,
    opening_journal,
    restore_journal,
)
from tests.support import START
from tests.test_decision_workflow import request as isolated_request


def opening():
    return {"schema": ACCOUNT_SCHEMA, "initialization_id": "starting-account", "owner_id": "declared-owner",
            "mandate_id": "research-mandate", "account_id": "case-1", "venue_id": "paper", "quote_asset": "USDT",
            "opened_at": START.isoformat(), "opening_cash": "1000", "opening_positions": []}


def decision():
    value = isolated_request()
    value.update(schema=SCHEMA, expected_account_revision=1)
    del value["mandate"]["opening_cash"]
    return value


def test_opening_requires_exact_declared_scope_quanta_and_basis():
    validate_opening(opening())
    mutations = [lambda x: x.update(venue_id="wallex"), lambda x: x.update(opening_cash="0.0000001"),
                 lambda x: x.update(opening_cash="0"), lambda x: x.update(owner_id=""),
                 lambda x: x.update(opening_positions=[{"symbol": "BTCUSDT", "quantity": "1"}]),
                 lambda x: x.update(opening_positions=[{"symbol": "SOLUSDT", "quantity": "1", "cost_basis_quote": "1"}]),
                 lambda x: x.update(opening_positions=[{"symbol": "BTCUSDT", "quantity": "0", "cost_basis_quote": "1"}])]
    for mutate in mutations:
        value = opening()
        mutate(value)
        with pytest.raises(ValueError):
            validate_opening(value)
    value = opening()
    value.update(opening_cash="0", opening_positions=[{"symbol": "BTCUSDT", "quantity": "1.25", "cost_basis_quote": "100"}])
    validate_opening(value)


def test_continuation_rejects_cash_reset_and_requires_predecessor():
    value = decision()
    validate_decision(value)
    for change in ({"expected_account_revision": True}, {"expected_account_revision": 0},
                   {"expected_account_revision": MAX_REVISIONS}, {"schema": ACCOUNT_SCHEMA}):
        with pytest.raises(ValueError):
            validate_decision({**value, **change})
    value["mandate"]["opening_cash"] = "2000"
    with pytest.raises(ValueError, match="reset"):
        validate_decision(value)


def test_opening_snapshot_rebuilds_cash_positions_and_cost_basis(tmp_path):
    value = opening()
    value["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "1.25", "cost_basis_quote": "100"}]
    store, scope = opening_journal(tmp_path / "working.db", value)
    artifact = capture_journal(store, scope, tmp_path / "snapshot.db")
    state = restore_journal(artifact, "case-1", tmp_path / "restored.db")
    assert state.head.seq == 1 and state.scope_seq == 1 and state.reconciliation_breaks == 0
    projection = account_projection(tmp_path / "restored.db", "case-1")
    balances = {(row["asset"], row["class"]): int(row["quanta"]) for row in projection["balances"]}
    assert balances[("USDT", "ASSET_AVAILABLE")] == 1000000000
    assert balances[("BTC", "ASSET_AVAILABLE")] == 125000000
    assert projection["lots"][0]["cost_basis_quanta"] == 100000000
    assert projection["lots"][0]["open_quanta"] == 125000000
    assert projection["funded_authority"] is False
    bad = copy.deepcopy(artifact)
    bad["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="identity"):
        restore_journal(bad, "case-1", tmp_path / "wrong.db")
    with pytest.raises(ValueError, match="scope"):
        restore_journal(artifact, "other-account", tmp_path / "other.db")


def test_initialization_is_once_and_readback_verifies_the_canonical_state(tmp_path, monkeypatch):
    from gym.services import persistent_paper as workflow

    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    value = opening()
    initial = workflow.initialize_paper_account(tmp_path, value)
    assert initial == workflow.initialize_paper_account(tmp_path, value)
    assert initial == workflow.read_paper_account(tmp_path, value["account_id"])
    assert initial["revision"] == 1 and initial["previous_state_id"] is None
    changed = {**value, "opening_cash": "2000"}
    with pytest.raises(ValueError, match="different declared inputs"):
        workflow.initialize_paper_account(tmp_path, changed)
    with pytest.raises(ValueError, match="not initialized"):
        workflow.read_paper_account(tmp_path, "unrelated")
    with pytest.raises(ValueError, match="not initialized"):
        workflow.read_paper_account(tmp_path, "case-1", store="live")


def test_existing_canonical_account_sells_and_retains_exact_lot_basis(tmp_path):
    from decimal import Decimal
    from fractions import Fraction

    from gym.services.decision_workflow_simulation import PaperDecisionSimulation
    from gym.services.decision_workflow_sources import capture_sources
    from tests.test_decision_workflow import proposal, source_fixture

    source_fixture(tmp_path / "evidence")
    value = opening()
    value["opening_cash"] = "0"
    value["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "1.00000001", "cost_basis_quote": "75.000001"}]
    path = tmp_path / "financial.db"
    opening_journal(path, value)
    request = decision()
    request["mandate"].update(max_gross_weight="1", max_order_quote="2000", max_total_notional="2000")
    request["proposals"] = [{**proposal(), "target_weight": "0"}]
    pinned = capture_sources(request, tmp_path / "evidence", "demo", START)
    simulation = PaperDecisionSimulation(path, request, pinned, existing_account=True)
    report = simulation.run()
    assert report["status"] == "SIMULATED"
    order, = report["orders"]
    assert order["side"] == "SELL" and order["status"] == "SETTLED_SIMULATION"
    lot, = report["account"]["lots"]
    assert lot["open_quanta"] == 0 and lot["cost_basis_quanta"] == 0
    fill = order["fill"]
    assert fill["base_quanta"] == 100000001
    assert fill["quote_quanta"] == 99000000
    assert fill["fee_quanta"] == 99001
    assert simulation.cash == Decimal(0)
    assert simulation.balance(simulation.store.capital_lease(simulation.scope, order["order_id"].replace("order", "lease")).grant.scale) == 0
    assert Fraction(report["attribution"]["closing_nav"]) == Fraction(98900999, 1000000)
    assert lot["realized_pnl_quanta"] == 98900999 - 75000001
    assert report["unresolved_order_holds"] == []


def test_missing_or_conflicted_target_preserves_existing_position(tmp_path):
    from gym.services.decision_workflow_simulation import PaperDecisionSimulation
    from gym.services.decision_workflow_sources import capture_sources
    from tests.test_decision_workflow import proposal, source_fixture

    source_fixture(tmp_path / "evidence")
    value = opening()
    value["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}]
    path = tmp_path / "financial.db"
    opening_journal(path, value)
    for proposals in ([], [proposal(), {**proposal(), "proposal_id": "conflict", "target_weight": "0.1"}]):
        request = decision()
        request["proposals"] = proposals
        report = PaperDecisionSimulation(path, request, capture_sources(request, tmp_path / "evidence", "demo", START),
                                         existing_account=True).run()
        assert report["status"] == "NO_ACTION" and not report["orders"]
        assert report["account"]["lots"][0]["open_quanta"] == 100000000


def test_persistent_buy_then_sell_appends_history_without_resetting_cash(tmp_path, monkeypatch):
    from datetime import timedelta

    from gym.services import persistent_paper as workflow
    from gym.services.experiment_registry import ExperimentRegistry
    from tests.test_decision_workflow import proposal, source_fixture

    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    initial = workflow.initialize_paper_account(root, opening())
    request = decision()
    request["proposals"] = [proposal()]
    bought = workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert bought["revision"] == 2 and bought["previous_state_id"] == initial["state_id"]
    assert bought["report"]["status"] == "SIMULATED"
    assert workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence") == bought
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(workflow, "now_utc", lambda: later)
    sell = copy.deepcopy(request)
    sell.update(request_id="sell-round", expected_account_revision=2, as_of=later.isoformat())
    sell["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    sell["proposals"][0]["target_weight"] = "0"
    sold = workflow.persistent_paper_decision(root, sell, evidence_root=tmp_path / "evidence")
    assert sold["revision"] == 3 and sold["previous_state_id"] == bought["state_id"]
    assert sold["report"]["orders"][0]["side"] == "SELL"
    balances = {(row["asset"], row["class"]): int(row["quanta"]) for row in sold["report"]["account"]["balances"]}
    assert 990000000 < balances[("USDT", "ASSET_AVAILABLE")] < 1000000000
    assert not balances.get(("BTC", "ASSET_AVAILABLE"), 0)
    assert sold["report"]["financial_head"]["seq"] > bought["report"]["financial_head"]["seq"] > 1
    assert workflow.initialize_paper_account(root, opening()) == initial
    assert workflow.read_paper_account(root, "case-1") == sold
    assert workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence") == bought
    with ExperimentRegistry(root, store="demo") as registry:
        kinds = [row[0] for row in registry.conn.execute("SELECT json_extract(body,'$.record_type') FROM events ORDER BY seq")]
    assert kinds == ["ACCOUNT_STATE", "DECISION", "ACCOUNT_STATE", "DECISION", "ACCOUNT_STATE"]


def test_missing_account_read_and_decision_do_not_create_journal(tmp_path):
    from gym.services.persistent_paper import (
        persistent_paper_decision,
        read_paper_account,
    )

    root = tmp_path / "missing"
    with pytest.raises(ValueError, match="existing regular"):
        read_paper_account(root, "case-1")
    with pytest.raises(ValueError, match="existing regular"):
        persistent_paper_decision(root, decision(), evidence_root=tmp_path / "evidence")
    assert not root.exists()


def test_two_stage_partial_sales_preserve_remaining_basis_and_base_holds(tmp_path, monkeypatch):
    from datetime import timedelta
    from fractions import Fraction

    from gym.services import persistent_paper as workflow
    from tests.test_decision_workflow import proposal, source_fixture

    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    value = opening()
    value.update(opening_cash="0", opening_positions=[{"symbol": "BTCUSDT", "quantity": "1.00000001", "cost_basis_quote": "75.000001"}])
    workflow.initialize_paper_account(root, value)
    request = decision()
    request.update(simulation="UNKNOWN_DELIVERY_LATE_FILL")
    request["proposals"] = [{**proposal(), "target_weight": "0.5"}]
    first = workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert first["report"]["orders"][0]["risk"]["allowed"] is True
    trace = first["report"]["execution_trace"]
    assert trace[0]["order_holds"]["BTC"] == 50000000
    assert all(row["order_holds"] == {"BTC": 50000000} for row in trace[:5])
    assert trace[5]["order_holds"] == trace[6]["order_holds"] == {"BTC": 25000000}
    lot = first["report"]["account"]["lots"][0]
    assert lot["open_quanta"] == 50000001 and lot["cost_basis_quanta"] > 0
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(workflow, "now_utc", lambda: later)
    request.update(request_id="sell-remainder", expected_account_revision=2, as_of=later.isoformat())
    request["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    request["proposals"][0]["target_weight"] = "0"
    final = workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    final_lot = final["report"]["account"]["lots"][0]
    assert final_lot["open_quanta"] == final_lot["cost_basis_quanta"] == 0
    fills = [row["fill"] for result in (first, final) for row in result["report"]["orders"][0]["fills"]]
    proceeds = sum(fill["quote_quanta"] - fill["fee_quanta"] for fill in fills)
    assert sum(fill["base_quanta"] for fill in fills) == 100000001
    assert final_lot["realized_pnl_quanta"] == proceeds - 75000001
    assert Fraction(final["report"]["attribution"]["closing_nav"]) == Fraction(proceeds, 1000000)
    assert all(not row["order_holds"] for row in final["report"]["execution_trace"][-2:])


def test_declared_initialization_cannot_borrow_ambient_decimal_context(tmp_path, monkeypatch):
    from decimal import ROUND_UP, Inexact, localcontext

    from gym.services import persistent_paper as workflow
    from tests.test_decision_workflow import proposal, source_fixture

    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    source_fixture(tmp_path / "evidence")
    value = opening()
    value["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "0.12345678", "cost_basis_quote": "17.123456"}]
    request = decision()
    request["proposals"] = [proposal()]
    workflow.initialize_paper_account(tmp_path / "normal", value)
    normal = workflow.persistent_paper_decision(tmp_path / "normal", request, evidence_root=tmp_path / "evidence")
    with localcontext() as context:
        context.prec, context.rounding, context.Emax, context.Emin = 3, ROUND_UP, 6, -6
        context.traps[Inexact] = True
        workflow.initialize_paper_account(tmp_path / "hostile", value)
        hostile = workflow.persistent_paper_decision(tmp_path / "hostile", request, evidence_root=tmp_path / "evidence")
    assert normal["report"] == hostile["report"]


def test_verified_snapshot_cannot_drop_history_or_contain_another_account(tmp_path):
    from decimal import Decimal

    from gym.domain.accounting.double_entry_ledger import (
        AccountClass,
        AccountingTransaction,
        transfer,
    )
    from gym.domain.decision_workflow import QUOTE
    from gym.services.persistent_paper_snapshots import (
        account_scope,
        require_history_prefix,
    )

    store, scope = opening_journal(tmp_path / "original.db", opening())
    artifact = capture_journal(store, scope, tmp_path / "original-snapshot.db")
    wrong = {**opening(), "opening_cash": "2000"}
    replaced, _ = opening_journal(tmp_path / "rewritten.db", wrong)
    with pytest.raises(ValueError, match="history prefix"):
        require_history_prefix(replaced.path, [artifact["head"]])
    transaction = AccountingTransaction(account_scope("other"), "opening", "OPENING", transfer(
        QUOTE, QUOTE.quanta(Decimal(1)), AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE))
    store.commit_transaction(transaction, committed_at=START)
    foreign = capture_journal(store, scope, tmp_path / "foreign.db")
    with pytest.raises(ValueError, match="another financial account"):
        restore_journal(foreign, "case-1", tmp_path / "refused.db")

def test_runnable_example_uses_actual_receipts_and_explicit_starting_holdings(tmp_path):
    from gym.services.persistent_paper import (
        initialize_paper_account,
        persistent_paper_decision,
        read_paper_account,
    )
    from gym.services.persistent_paper_example import create_persistent_paper_example

    example = create_persistent_paper_example(tmp_path / "evidence")
    root = tmp_path / "account"
    initial = initialize_paper_account(root, example["initialization"])
    # Capture a genuinely new synthetic source after the account exists.
    example = create_persistent_paper_example(tmp_path / "fresh-evidence")
    result = persistent_paper_decision(root, example["decision"], evidence_root=tmp_path / "fresh-evidence")
    assert initial["report"]["account"]["lots"][0]["open_quanta"] == 50000000
    assert result["report"]["status"] == "SIMULATED"
    assert read_paper_account(root, "paper-example") == result
    assert persistent_paper_decision(root, example["decision"], evidence_root=tmp_path / "fresh-evidence") == result
    assert example["initialization"]["owner_id"] == "synthetic-owner"
    assert result["report"]["funded_authority"] is False


def test_journal_portfolio_census_filters_owner_mandate_and_store(tmp_path):
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.paper_account_history import (
        journal_portfolio_member_ids,
        require_journal_portfolio_members,
    )
    from gym.services.persistent_paper import initialize_paper_account
    from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry

    base = opening()
    for key, changes in (("zeta", {}), ("alpha", {}), ("different-owner", {"owner_id": "other"}),
                         ("different-mandate", {"mandate_id": "other"})):
        initialize_paper_account(tmp_path, {**base, **changes, "account_id": key, "initialization_id": key})
    initialize_paper_account(tmp_path, {**base, "account_id": "live-only", "initialization_id": "live-only"}, store="live")
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        before = registry.event_query("SELECT COUNT(*) FROM {events}").fetchone()[0]
    with ReadOnlyExperimentRegistry(tmp_path, store="demo") as registry:
        owner, mandate = base["owner_id"], base["mandate_id"]
        assert journal_portfolio_member_ids(registry, owner, mandate) == ("alpha", "zeta")
        require_journal_portfolio_members(registry, owner, mandate, iter(("zeta", "alpha")))
        with pytest.raises(ValueError, match="every initialized account"):
            require_journal_portfolio_members(registry, owner, mandate, ("alpha",))
        assert journal_portfolio_member_ids(registry, owner, "absent") == ()
        assert registry.event_query("SELECT COUNT(*) FROM {events}").fetchone()[0] == before


def test_journal_portfolio_census_refuses_duplicate_openings(tmp_path):
    from gym.domain.persistent_paper import FAMILY
    from gym.domain.strategy import digest
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.paper_account_history import journal_portfolio_member_ids

    base = opening()
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        for request_id in ("first", "second"):
            registry.append("PORTFOLIO_CHECKPOINT", None, {
                "family": FAMILY, "record_type": "ACCOUNT_STATE", "revision": 1,
                "account_id": base["account_id"], "opening_declaration": base,
                "opening_sha256": digest(base), "request_id": request_id})
        with pytest.raises(ValueError, match="inconsistent portfolio opening membership"):
            journal_portfolio_member_ids(registry, base["owner_id"], base["mandate_id"])


def test_journal_portfolio_census_refuses_more_than_eight_accounts(tmp_path):
    from gym.domain.persistent_paper import FAMILY
    from gym.domain.strategy import digest
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.paper_account_history import journal_portfolio_member_ids

    with ExperimentRegistry(tmp_path, store="demo") as registry:
        for index in range(9):
            base = {**opening(), "account_id": f"account-{index}"}
            registry.append("PORTFOLIO_CHECKPOINT", None, {
                "family": FAMILY, "record_type": "ACCOUNT_STATE", "revision": 1,
                "account_id": base["account_id"], "opening_declaration": base,
                "opening_sha256": digest(base)})
        with pytest.raises(ValueError, match="at most eight"):
            journal_portfolio_member_ids(registry, base["owner_id"], base["mandate_id"])


def enrollment_transition_fixture():
    from datetime import timedelta
    from fractions import Fraction

    from gym.domain.model import iso
    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
    from gym.domain.strategy import digest
    from gym.services.paper_portfolio_enrollment import SCHEMA, _canonical_request
    from gym.services.persistent_paper_snapshots import account_scope
    from tests.support import START

    refs = ["a" * 64, "b" * 64, "c" * 64]
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    old = PortfolioRiskMandate("old-policy", tuple(account_scope(key) for key in ("a", "b")),
                              policy, START, START + timedelta(minutes=5), "marks", "rights")
    initial = {"schema": SCHEMA, "owner_id": "owner", "mandate_id": "mandate", "journal_refs": refs[:2],
               "members": [{"journal_index": i, "account_id": key, "expected_state_id": str(i + 1) * 64}
                           for i, key in enumerate(("a", "b"))], "terms": old.body()}
    previous = _canonical_request(initial, refs[:2])
    records = {ref: {"enrollment": previous, "recorded_at": iso(START)} for ref in refs[:2]}
    records[refs[2]] = None
    new_at = START + timedelta(minutes=1)
    successor = PortfolioRiskMandate("new-policy", tuple(account_scope(key) for key in ("a", "b", "c")),
                                    policy, new_at, new_at + timedelta(minutes=5), "marks", "rights", old.mandate_id)
    request = {**initial, "journal_refs": refs, "members": [*initial["members"],
               {"journal_index": 2, "account_id": "c", "expected_state_id": "3" * 64}],
               "terms": successor.body(), "previous_enrollment_sha256": digest(previous)}
    return refs, records, previous, request, successor


def test_enrollment_expansion_requires_exact_reciprocal_predecessor():
    from gym.services.paper_portfolio_enrollment import (
        _canonical_request,
        _registration_predecessor,
    )

    refs, records, previous, request, terms = enrollment_transition_fixture()
    body = _canonical_request(request, refs)
    assert body["previous_enrollment_sha256"] == request["previous_enrollment_sha256"]
    assert _registration_predecessor(records, body, terms) == previous
    with pytest.raises(ValueError, match="predecessor digest"):
        _registration_predecessor(records, {**body, "previous_enrollment_sha256": "0" * 64}, terms)
    with pytest.raises(ValueError, match="original counterpart"):
        _registration_predecessor({**records, refs[1]: None}, body, terms)
    with pytest.raises(ValueError, match="counterpart"):
        _registration_predecessor({**records, refs[2]: records[refs[0]]}, body, terms)


def test_enrollment_expansion_never_drops_or_moves_original_members():
    from gym.services.paper_portfolio_enrollment import (
        _canonical_request,
        _registration_predecessor,
    )

    refs, records, _, request, terms = enrollment_transition_fixture()
    body = _canonical_request(request, refs)
    members = body["members"]
    with pytest.raises(ValueError, match="preserve every original member"):
        _registration_predecessor(records, {**body, "members": members[1:]}, terms)
    with pytest.raises(ValueError, match="new journals"):
        _registration_predecessor(records, {**body, "members": [*members,
            {"journal_ref": refs[0], "account_id": "d", "expected_state_id": "4" * 64}]}, terms)


def test_enrollment_expansion_cannot_backdate_or_replace_policy_predecessor():
    from dataclasses import replace
    from datetime import timedelta

    from gym.domain.model import iso
    from gym.services.paper_portfolio_enrollment import (
        _canonical_request,
        _registration_predecessor,
    )

    refs, records, _, request, terms = enrollment_transition_fixture()
    body = _canonical_request(request, refs)
    with pytest.raises(ValueError, match="advance its policy predecessor"):
        _registration_predecessor(records, body, replace(terms, supersedes="unrelated"))
    with pytest.raises(ValueError, match="publication"):
        _registration_predecessor({**records, refs[1]: {**records[refs[1]],
            "recorded_at": iso(terms.valid_from + timedelta(seconds=1))}}, body, terms)
    with pytest.raises(ValueError, match="counterpart"):
        _registration_predecessor(records, {key: value for key, value in body.items()
                                           if key != "previous_enrollment_sha256"}, terms)


def test_enrollment_initial_and_fixed_membership_renewal_remain_compatible():
    from dataclasses import replace

    from gym.services.paper_portfolio_enrollment import (
        _canonical_request,
        _registration_predecessor,
    )

    refs, records, previous, request, terms = enrollment_transition_fixture()
    same_terms = replace(terms, scopes=terms.scopes[:2])
    renewal = {key: value for key, value in request.items() if key != "previous_enrollment_sha256"}
    renewal.update(journal_refs=refs[:2], members=request["members"][:2], terms=same_terms.body())
    body = _canonical_request(renewal, refs[:2])
    assert _registration_predecessor({ref: records[ref] for ref in refs[:2]}, body, same_terms) == previous
    initial_terms = replace(same_terms, supersedes=None)
    assert _registration_predecessor(dict.fromkeys(refs[:2]), body, initial_terms) is None
    with pytest.raises(ValueError, match="prior registration"):
        _registration_predecessor(dict.fromkeys(refs[:2]), body, same_terms)
    with pytest.raises(ValueError):
        _canonical_request({**request, "previous_enrollment_sha256": "not-a-digest"}, refs)
