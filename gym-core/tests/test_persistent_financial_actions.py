"""Persistent native financial instructions share the authoritative PAPER history."""

import copy
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.cash_fx import CashFXPhase
from gym.domain.model import iso
from gym.domain.persistent_paper import ACCOUNT_SCHEMA
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from gym.services import paper_financial_actions as actions
from gym.services.persistent_paper import initialize_paper_account, read_paper_account
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_cash_fx_settlement import AT, terms


@pytest.fixture
def account(tmp_path, monkeypatch):
    clock = [AT - timedelta(minutes=1)]
    for module in ("persistent_paper", "experiment_registry", "paper_financial_actions"):
        monkeypatch.setattr("gym.services." + module + ".now_utc", lambda: clock[0])
    opening = {"schema": ACCOUNT_SCHEMA, "initialization_id": "initialize", "owner_id": "owner",
               "mandate_id": "mandate", "account_id": "one", "venue_id": "paper", "quote_asset": "USDT",
               "opened_at": iso(clock[0]), "opening_cash": "10", "opening_positions": [],
               "treasury": {"minimum_buffer": "5", "liabilities": []}}
    initial = initialize_paper_account(tmp_path, opening)
    clock[0] = AT
    return tmp_path, clock, initial, opening


def instruction(at, revision, kind, body, request_id="execute", account_id="one"):
    return {"schema": actions.SCHEMA, "request_id": request_id, "owner_id": "owner", "mandate_id": "mandate",
            "account_id": account_id, "expected_account_revision": revision, "as_of": iso(at),
            "expires_at": iso(at + timedelta(minutes=5)), "operation": {"type": kind, "terms": body}}


def balances(response):
    return {(r["asset"], r["class"], r["sub_key"]): int(r["quanta"]) for r in response["report"]["account"]["balances"]}


def test_execute_settle_and_historical_retry(account):
    root, clock, initial, _ = account
    quote = terms()
    execute = instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body())
    executed = actions.apply_paper_financial_action(root, execute)
    assert executed["revision"] == 2 and executed["previous_state_id"] == initial["state_id"]
    assert balances(executed)[("USDT", "ASSET_AVAILABLE", "")] == 3_989_999
    assert balances(executed)[("TMN", "CLEARING_UNSETTLED", "cash-fx:exchange-1")] == 119_901
    assert executed["report"]["funded_authority"] is False
    assert read_paper_account(root, "one") == executed
    clock[0] = quote.arrive_at
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), "settle")
    settled = actions.apply_paper_financial_action(root, settle)
    assert settled["revision"] == 3 and balances(settled)[("TMN", "ASSET_AVAILABLE", "")] == 119_901
    assert balances(settled).get(("TMN", "CLEARING_UNSETTLED", "cash-fx:exchange-1"), 0) == 0
    assert actions.apply_paper_financial_action(root, execute) == executed
    assert actions.apply_paper_financial_action(root, settle) == settled
    assert read_paper_account(root, "one") == settled
    duplicate = {**settle, "request_id": "duplicate", "expected_account_revision": 3}
    with pytest.raises(ValueError, match="already|new native"):
        actions.apply_paper_financial_action(root, duplicate)


def test_scope_revision_cash_and_expiry_failures_leave_no_registration(account):
    root, clock, initial, _ = account
    quote = terms()
    request = instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body())
    for bad in ({**request, "owner_id": "wrong"}, {**request, "expected_account_revision": 2},
                {**request, "operation": {"type": CashFXPhase.EXECUTE.value,
                    "terms": replace(quote, source_fee_quanta=5_000_000).body()}}):
        with pytest.raises(ValueError):
            actions.apply_paper_financial_action(root, bad)
        assert read_paper_account(root, "one") == initial
    clock[0] = AT + timedelta(minutes=6)
    with pytest.raises(ValueError, match="expired"):
        actions.apply_paper_financial_action(root, request)
    clock[0] = AT
    assert actions.apply_paper_financial_action(root, request)["revision"] == 2


def test_quote_cannot_be_reused_across_persistent_accounts(account):
    root, clock, _, opening = account
    initialize_paper_account(root, {**opening, "account_id": "two", "mandate_id": "other-mandate"})
    request = instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body())
    actions.apply_paper_financial_action(root, request)
    other = instruction(AT, 1, CashFXPhase.EXECUTE.value,
                        replace(terms(), conversion_id="other").body(), account_id="two")
    other["mandate_id"] = "other-mandate"
    with pytest.raises(ValueError, match="quote already"):
        actions.apply_paper_financial_action(root, other)
    assert read_paper_account(root, "two")["revision"] == 1


def test_atomic_publication_failure_can_retry_without_partial_effect(account, monkeypatch):
    root, _, initial, _ = account
    request = instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body())
    real = actions.append_account_state
    def fail(*args, **kwargs):
        real(*args, **kwargs)
        raise RuntimeError("injected publication failure")
    with monkeypatch.context() as patch:
        patch.setattr(actions, "append_account_state", fail)
        with pytest.raises(RuntimeError, match="injected"):
            actions.apply_paper_financial_action(root, request)
    assert read_paper_account(root, "one") == initial
    assert actions.apply_paper_financial_action(root, request)["revision"] == 2


def test_risk_enrollment_renewal_and_exact_historical_response(account):
    root, clock, _, _ = account
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    first = PortfolioRiskMandate("risk-one", (account_scope("one"),), policy, AT,
                                AT + timedelta(minutes=10), "declared-marks", "declared-rights")
    request = instruction(AT, 1, "REGISTER_PORTFOLIO_RISK", first.body(), "register")
    enrolled = actions.apply_paper_financial_action(root, request)
    assert enrolled["revision"] == 2
    assert enrolled["report"]["operation"]["terms"] == first.body()
    clock[0] = AT + timedelta(minutes=11)
    second = replace(first, mandate_id="risk-two", supersedes="risk-one", valid_from=clock[0],
                     expires_at=clock[0] + timedelta(minutes=10))
    renewed = actions.apply_paper_financial_action(root, instruction(clock[0], 2, "REGISTER_PORTFOLIO_RISK",
                                                                     second.body(), "renew"))
    assert renewed["revision"] == 3
    assert actions.apply_paper_financial_action(root, request) == enrolled
    assert read_paper_account(root, "one") == renewed
    altered = copy.deepcopy(request)
    altered["operation"]["terms"]["marks_evidence_ref"] = "different"
    with pytest.raises(ValueError, match="identity"):
        actions.apply_paper_financial_action(root, altered)


def test_pending_fx_rejected_before_decision_registration(account):
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.persistent_paper_decisions import _account_preflight
    from tests.test_persistent_paper import decision

    root, _, _, _ = account
    actions.apply_paper_financial_action(root, instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body()))
    request = decision()
    request.update(expected_account_revision=2, as_of=iso(AT))
    request["mandate"].update(owner_id="owner", mandate_id="mandate", account_id="one")
    with ExperimentRegistry(root, store="demo") as registry, pytest.raises(ValueError, match="unsettled FX"):
        _account_preflight(registry, request, AT)


def test_registered_policy_is_projected_and_applied_in_persistent_decisions(tmp_path, monkeypatch):
    from gym.services import persistent_paper as workflow
    from tests.support import START
    from tests.test_persistent_paper_recovery import setup

    root, initial, value, run = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: START)
    marks = {"BTC": Fraction(100)}
    # Deliberately different from the request's decision-local policy; stricter.
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(0), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("strict", (account_scope("case-1"),), policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    enrollment = instruction(START, 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll", "case-1")
    enrollment.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    enrolled = actions.apply_paper_financial_action(root, enrollment)
    assert enrolled["report"]["account"]["portfolio_risk_mandate"] == mandate.body()
    value["expected_account_revision"] = 2
    report = run()["report"]
    assert report["orders"][0]["status"] == "REJECTED"
    assert report["orders"][0]["registered_portfolio_risk"]["allowed"] is False
    assert report["financial_account_updated"] is False
    assert workflow.read_paper_account(root, "case-1")["revision"] == 3


def test_expired_or_missing_marks_mandate_refuses_before_registration(tmp_path, monkeypatch):
    from gym.services import persistent_paper as workflow
    from tests.support import START
    from tests.test_persistent_paper_recovery import records, setup

    root, initial, value, run = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: START)
    marks = {"ETH": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("missing", (account_scope("case-1"),), policy, START,
                                  START + timedelta(seconds=1), "declared-marks", "declared-rights")
    enrollment = instruction(START, 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll", "case-1")
    enrollment.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    actions.apply_paper_financial_action(root, enrollment)
    value["expected_account_revision"] = 2
    with pytest.raises(ValueError, match="risk mark"):
        run()
    monkeypatch.setattr(workflow, "now_utc", lambda: START + timedelta(seconds=2))
    with pytest.raises(ValueError, match="risk mandate.*expired"):
        run()
    assert len(records(root)) == 3


def test_financial_action_cli_and_paged_history_retry(account, capsys, tmp_path):
    import json

    from gym.cli import main
    from gym.services.paper_history_storage import migrate_paper_history

    root, clock, _, _ = account
    migrate_paper_history(root, {"schema": "tradinggym-paper-history-migration/1", "request_id": "migrate",
        "owner_id": "owner", "mandate_id": "mandate", "account_id": "one", "expected_account_revision": 1})
    quote = terms()
    execute = instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body())
    path = tmp_path / "fx.json"
    path.write_text(json.dumps(execute), encoding="utf-8")
    argv = ["workbench", "paper-financial-action", str(root), str(path)]
    assert main(argv) == 0
    applied = json.loads(capsys.readouterr().out)
    assert applied["report"]["financial_journal"]["format"] == "SQLITE3_PAGESET_V1"
    assert main(["workbench", "paper-account", str(root), "one"]) == 0
    assert json.loads(capsys.readouterr().out) == applied
    clock[0] = quote.arrive_at
    settled = actions.apply_paper_financial_action(root, instruction(clock[0], 2, CashFXPhase.SETTLE.value,
                                                                    quote.body(), "settle"))
    assert settled["revision"] == 3
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out) == applied


def test_risk_enrollment_preserves_pending_order_closure_capacity(tmp_path, monkeypatch):
    from gym.services import paper_history_policy, paper_order_actions
    from tests.support import START
    from tests.test_paper_order_actions import admission, setup

    root, clock, initial = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: clock[0])
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    assert opened["pending_order_ids"]
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT"))
    clock[0] = START + timedelta(seconds=1)
    mandate = PortfolioRiskMandate("mandate", (account_scope("case-1"),), policy, clock[0],
                                  clock[0] + timedelta(minutes=10), "declared-marks", "declared-rights")
    request = instruction(clock[0], opened["revision"], "REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll", "case-1")
    request.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: opened["revision"] + 2)
    with pytest.raises(ValueError, match="revision budget"):
        actions.apply_paper_financial_action(root, request)
    assert read_paper_account(root, "case-1") == opened


def test_workspace_exposes_financial_controls_without_mutation(account, monkeypatch):
    from gym.services import paper_workspace as desk
    from tests.test_paper_workspace import events

    root, clock, _, _ = account
    monkeypatch.setattr(desk, "now_utc", lambda: clock[0])
    quote = terms()
    executed = actions.apply_paper_financial_action(root, instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body()))
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("risk", (account_scope("one"),), policy, AT,
                                  AT + timedelta(minutes=10), "declared-marks", "declared-rights")
    actions.apply_paper_financial_action(root, instruction(AT, executed["revision"], "REGISTER_PORTFOLIO_RISK",
                                                          mandate.body(), "risk"))
    before = events(root)
    request = {"owner_id": "owner", "mandate_id": "mandate", "account_ids": ["one"], "history_limit": 3}
    result = desk.paper_workspace(root, request)["accounts"][0]
    assert result["portfolio_risk_mandate"] == mandate.body()
    assert result["pending_cash_fx"][0]["sub_key"] == "cash-fx:exchange-1"
    assert result["spot_financial_controls"]["status"] == "BLOCKED"
    assert events(root) == before


def test_controller_uses_registered_policy_without_reenrollment(tmp_path, monkeypatch):
    from gym.services import paper_controller_cycle as cycles
    from tests.support import START
    from tests.test_paper_controller import run, setup

    root, initial, value, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(0), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("risk", (account_scope("case-1"),), policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    request = instruction(START, 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll", "case-1")
    request.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    enrolled = actions.apply_paper_financial_action(root, request)
    value["max_cycles"] = 1
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "COMPLETED", outcome
    saved = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    native = saved["native_result"]
    assert native["revision"] == enrolled["revision"] + 1
    assert native["report"]["orders"][0]["registered_portfolio_risk"]["allowed"] is False
    assert native["report"]["financial_account_updated"] is False
    assert native["report"]["account"]["portfolio_risk_mandate"] == mandate.body()


def test_return_conversion_clears_foreign_cash_gate(account):
    from gym.domain.paper_financial_actions import require_spot_financial_controls

    root, clock, _, opening = account
    quote = terms()
    execute = actions.apply_paper_financial_action(root, instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body()))
    clock[0] = quote.arrive_at
    settled = actions.apply_paper_financial_action(root, instruction(clock[0], execute["revision"],
                        CashFXPhase.SETTLE.value, quote.body(), "settle"))
    with pytest.raises(ValueError, match="foreign cash"):
        require_spot_financial_controls(settled["report"]["account"], opening, clock[0])
    at = clock[0] + timedelta(seconds=1)
    clock[0] = at
    reverse = replace(quote, conversion_id="reverse", source_scale=quote.destination_scale,
                      destination_scale=quote.source_scale, source_quanta=119901, source_fee_quanta=0,
                      destination_fee_quanta=1, rate_numerator=1, rate_denominator=120001,
                      max_source_quanta=119901, quote_observed_at=at, quote_known_at=at,
                      quote_expires_at=at + timedelta(minutes=5), rights_expires_at=at + timedelta(minutes=5),
                      send_at=at, arrive_at=at + timedelta(seconds=10), quote_evidence_ref="reverse-quote")
    returned = actions.apply_paper_financial_action(root, instruction(at, settled["revision"],
                        CashFXPhase.EXECUTE.value, reverse.body(), "reverse"))
    clock[0] = reverse.arrive_at
    final = actions.apply_paper_financial_action(root, instruction(clock[0], returned["revision"],
                         CashFXPhase.SETTLE.value, reverse.body(), "return-settle"))
    assert require_spot_financial_controls(final["report"]["account"], opening, clock[0]) == {}
    assert balances(final).get(("TMN", "ASSET_AVAILABLE", ""), 0) == 0
    assert balances(final)[("USDT", "ASSET_AVAILABLE", "")] == 3989999 + reverse.destination_credit_quanta


def test_registered_permissive_policy_and_decision_local_check_both_hold(tmp_path, monkeypatch):
    from tests.support import START
    from tests.test_persistent_paper_recovery import setup

    root, initial, value, run = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: START)
    marks = {"BTC": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("permissive", (account_scope("case-1"),), policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    request = instruction(START, 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll", "case-1")
    request.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    actions.apply_paper_financial_action(root, request)
    value["expected_account_revision"] = 2
    report = run()["report"]
    order = report["orders"][0]
    assert order["risk"]["allowed"] and order["registered_portfolio_risk"]["allowed"]
    assert order["fills"] and report["financial_account_updated"] is True


@pytest.mark.parametrize("explicit_order", [False, True])
def test_settled_foreign_cash_stays_outside_spot_trading_sleeve(tmp_path, monkeypatch, explicit_order):
    from gym.services import paper_order_actions, paper_workspace
    from gym.services import persistent_paper as workflow
    from tests.support import START
    from tests.test_paper_order_actions import admission, observe, settle, submit
    from tests.test_persistent_paper_recovery import records, setup

    root, initial, value, run = setup(tmp_path, monkeypatch)
    clock = [START]
    monkeypatch.setattr(workflow, "now_utc", lambda: clock[0])
    monkeypatch.setattr(actions, "now_utc", lambda: clock[0])
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    monkeypatch.setattr(paper_order_actions, "now_utc", lambda: clock[0])
    if explicit_order:
        def run():
            return paper_order_actions.apply_paper_order_action(root, admission(
                revision=value["expected_account_revision"], at=clock[0]), evidence_root=tmp_path / "evidence")
    quote = terms(source_quanta=400_000_000, source_fee_quanta=0, destination_fee_quanta=0,
                  max_source_quanta=400_000_000, rate_numerator=120_000,
                  quote_observed_at=START, quote_known_at=START, send_at=START,
                  arrive_at=START + timedelta(seconds=1), quote_expires_at=START + timedelta(minutes=5),
                  rights_expires_at=START + timedelta(minutes=5))

    def apply(kind, body, request_id):
        current = read_paper_account(root, "case-1")
        req = instruction(clock[0], current["revision"], kind, body, request_id, "case-1")
        req.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
        return actions.apply_paper_financial_action(root, req)

    apply(CashFXPhase.EXECUTE.value, quote.body(), "exchange")
    clock[0] = quote.arrive_at
    settled = apply(CashFXPhase.SETTLE.value, quote.body(), "settle")
    value.update(expected_account_revision=settled["revision"], as_of=iso(clock[0]))
    before = records(root)
    with pytest.raises(ValueError, match="foreign cash"):
        run()
    assert records(root) == before

    marks, cash = {"BTC": Fraction(100)}, {"TMN": Fraction(1, 120_000)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT", cash), cash)
    mandate = PortfolioRiskMandate("mixed-cash", (account_scope("case-1"),), policy, clock[0],
                                  clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    enrolled = apply("REGISTER_PORTFOLIO_RISK", mandate.body(), "enroll")
    value["expected_account_revision"] = enrolled["revision"]
    workspace = paper_workspace.paper_workspace(root, {"owner_id": initial["owner_id"],
        "mandate_id": initial["mandate_id"], "account_ids": ["case-1"], "history_limit": 2})
    assert workspace["accounts"][0]["spot_financial_controls"]["status"] == "NO_KNOWN_FX_OR_MANDATE_BLOCK"
    result = run()
    report = result["report"]
    if not explicit_order:
        assert report["attribution"]["opening_nav"] == "600"
    planning = report["planner"] if explicit_order else report
    assert planning["excluded_foreign_cash"] == {"TMN": {"atomic_exponent": 0, "quanta": "48000000", "mark_quote": "1/120000"}}
    assert report["orders"][0]["risk"]["allowed"] and report["orders"][0]["registered_portfolio_risk"]["allowed"]
    if not explicit_order:
        assert report["orders"][0]["fills"]
    local, registered = (next(bound for bound in report["orders"][0][key]["bounds"]
                              if bound["scenario"] == "HARD" and bound["name"] == "gross_spot_weight")
                         for key in ("risk", "registered_portfolio_risk"))
    assert Fraction(local["worst"]) > Fraction(registered["worst"])
    assert balances(result)[("TMN", "ASSET_AVAILABLE", "")] == 48_000_000
    assert balances(result)[("USDT", "ASSET_AVAILABLE", "")] < 600_000_000
    assert run() == result
    if explicit_order:
        order_id, = result["pending_order_ids"]
        partial, _ = submit(tmp_path, clock, result, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100_000_000})
        terminal = observe(tmp_path, clock, partial, "TERMINAL", 100_000_000)
        closed = settle(tmp_path, clock, terminal)
        assert not closed["pending_order_ids"]
        assert balances(closed)[("TMN", "ASSET_AVAILABLE", "")] == 48_000_000
        assert balances(closed)[("USDT", "ASSET_AVAILABLE", "")] == 499_900_000


@pytest.mark.parametrize("case", ["expired", "risky-mark", "unsettled", "wrong-scale", "cash-as-base"])
def test_foreign_cash_controls_fail_closed(case):
    from gym.domain.paper_financial_actions import require_spot_financial_controls

    row = {"asset": "TMN", "atomic_exponent": 0, "class": "ASSET_AVAILABLE", "sub_key": "", "quanta": "100"}
    marks, cash = {"BTC": Fraction(100)}, {"TMN": Fraction(1, 120_000)}
    if case == "risky-mark":
        marks["TMN"] = cash.pop("TMN")
    if case == "wrong-scale":
        row["atomic_exponent"] = 2
    if case == "unsettled":
        row.update({"class": "CLEARING_UNSETTLED", "sub_key": "cash-fx:pending"})
    if case == "cash-as-base":
        cash["BTC"] = marks.pop("BTC")
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1), illustrative_spot_stresses(marks, "USDT", cash), cash)
    mandate = PortfolioRiskMandate("mixed", (account_scope("one"),), policy, AT,
                                  AT + timedelta(minutes=5), "declared-marks", "declared-rights")
    at = mandate.expires_at if case == "expired" else AT
    with pytest.raises(ValueError):
        require_spot_financial_controls({"balances": [row], "portfolio_risk_mandate": mandate.body()}, {}, at,
                                        markets=[{"symbol": "BTCUSDT"}])


def test_non_usdt_risk_enrollment_rejects_mismatched_policy_and_checks_trade(tmp_path, monkeypatch):
    from gym.services import persistent_paper
    from tests.support import START
    from tests.test_decision_workflow import source_fixture
    from tests.test_paper_instruments import denominated_account, denominated_decision

    clock = [START]
    for module in ("persistent_paper", "experiment_registry", "paper_financial_actions"):
        monkeypatch.setattr("gym.services." + module + ".now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = initialize_paper_account(root, denominated_account("USD", 2))
    marks = {"SOL": Fraction(100)}
    def enrollment(asset):
        policy = SpotGrossRiskPolicy(asset, marks, Fraction(1), illustrative_spot_stresses(marks, asset))
        mandate = PortfolioRiskMandate("risk", (account_scope("case-1"),), policy, clock[0],
                                      clock[0] + timedelta(minutes=10), "declared-marks", "declared-rights")
        request = instruction(clock[0], 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), "risk", "case-1")
        request.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
        return request
    with pytest.raises(ValueError, match="quote"):
        actions.apply_paper_financial_action(root, enrollment("USDT"))
    assert read_paper_account(root, "case-1") == initial
    request = enrollment("USD")
    enrolled = actions.apply_paper_financial_action(root, request)
    assert enrolled["revision"] == 2
    source_fixture(tmp_path / "evidence", symbol="SOLUSD")
    clock[0] += timedelta(seconds=1)
    trade = denominated_decision("USD", 2)
    trade.update(expected_account_revision=2, as_of=iso(clock[0]))
    final = persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert final["report"]["orders"][0]["status"] == "SETTLED_SIMULATION"
    assert final["report"]["account"]["portfolio_risk_mandate"] == request["operation"]["terms"]
    assert actions.apply_paper_financial_action(root, request) == enrolled
    assert read_paper_account(root, "case-1") == final


@pytest.mark.parametrize("field, stamp", [
    ("as_of", "2026-12-10T00:00:00.0000001Z"),
    ("expires_at", "2026-12-10T01:05:00+00:60"),
    ("expires_at", "9999-12-31T23:59:59-00:01"),
])
def test_new_fx_instruction_rejects_ambiguous_clocks_before_publication(account, field, stamp):
    root, _, initial, _ = account
    good = instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body())
    bad = {**good, field: stamp}
    with pytest.raises(ValueError):
        actions.apply_paper_financial_action(root, bad)
    assert read_paper_account(root, "one") == initial
    assert actions.apply_paper_financial_action(root, good)["revision"] == 2


def test_previously_accepted_fx_clock_replays_without_rewriting_receipt(account, monkeypatch):
    from gym.domain.paper_financial_actions import validate_consumption

    root, _, _, _ = account
    request = instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body())
    request["as_of"] = "2026-12-10T00:00:00.0000001Z"
    # Model a v1 registration accepted before the new admission check.
    with monkeypatch.context() as legacy:
        legacy.setattr(actions, "validate_consumption",
                       lambda request, terms, consumed: validate_consumption(request, terms, consumed, historical=True))
        saved = actions.apply_paper_financial_action(root, request)
    assert saved["report"]["as_of"] == request["as_of"]
    assert read_paper_account(root, "one") == saved
    assert actions.apply_paper_financial_action(root, request) == saved


def test_new_standalone_fx_requires_complete_known_portfolio(account):
    root, _, initial, opening = account
    peer = initialize_paper_account(root, {**opening, "account_id": "two", "initialization_id": "peer"})
    execute = instruction(AT, 1, CashFXPhase.EXECUTE.value, terms().body())
    with pytest.raises(ValueError, match="every initialized account"):
        actions.apply_paper_financial_action(root, execute)
    assert read_paper_account(root, "one") == initial
    assert read_paper_account(root, "two") == peer


def test_existing_fx_settlement_and_retry_survive_later_peer(account):
    root, clock, _, opening = account
    quote = terms()
    execute = instruction(AT, 1, CashFXPhase.EXECUTE.value, quote.body())
    applied = actions.apply_paper_financial_action(root, execute)
    clock[0] += timedelta(seconds=1)
    peer = initialize_paper_account(root, {**opening, "account_id": "two", "initialization_id": "peer",
                                          "opened_at": iso(clock[0])})
    assert actions.apply_paper_financial_action(root, execute) == applied
    clock[0] = quote.arrive_at
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), "settle")
    settled = actions.apply_paper_financial_action(root, settle)
    assert settled["revision"] == 3
    assert balances(settled)["TMN", "ASSET_AVAILABLE", ""] == quote.destination_credit_quanta
    assert read_paper_account(root, "two") == peer
    assert actions.apply_paper_financial_action(root, execute) == applied
    assert actions.apply_paper_financial_action(root, settle) == settled


def test_fx_admission_cannot_omit_a_previously_recorded_cross_journal_peer(tmp_path, monkeypatch):
    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import cross_request, separate_accounts

    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(actions, "now_utc", lambda: clock[0])
    transferred = paper_account_transfers.apply_paper_account_transfer(
        roots[0], cross_request(clock), destination_root=roots[1])
    clock[0] += timedelta(seconds=1)
    at = clock[0]
    quote = replace(terms(), quote_observed_at=at, quote_known_at=at, quote_expires_at=at + timedelta(minutes=5),
                    rights_expires_at=at + timedelta(minutes=5), send_at=at, arrive_at=at + timedelta(minutes=10))
    for root, side in zip(roots, ("source", "destination"), strict=True):
        state = transferred[side]
        execute = instruction(at, state["revision"], CashFXPhase.EXECUTE.value, quote.body(),
                              account_id=state["account_id"])
        execute.update(owner_id=state["owner_id"], mandate_id=state["mandate_id"])
        with pytest.raises(ValueError, match="original journal and account"):
            actions.apply_paper_financial_action(root, execute)
        assert read_paper_account(root, state["account_id"]) == state
