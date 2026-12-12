"""Budget arithmetic is independently checked in integer quote quanta."""

from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import experiment_registry, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_policy import gate_proposals, rolling_budget
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_controller_contracts import envelope, plan
from tests.test_persistent_paper import decision, opening


def test_rolling_counts_manual_native_fills_and_no_action_once(tmp_path, monkeypatch):
    clock = [START]
    monkeypatch.setattr(persistent_paper, "now_utc", lambda: clock[0])
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    persistent_paper.initialize_paper_account(root, opening())
    value = decision()
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["proposals"] = [proposal()]
    first = persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=10)
    value.update(request_id="second", expected_account_revision=2, as_of=iso(clock[0]), proposals=[])
    second = persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": plan()}, second, clock[0])
        principal = sum(fill["fill"]["quote_quanta"] for order in first["report"]["orders"] for fill in order["fills"])
        assert budget["committed_principal_quote_quanta"] == principal
        assert budget["remaining_principal_quote_quanta"] == 700000000 - principal
        assert budget["committed_decisions"] == 2
        assert budget["included_state_ids"] == [first["state_id"], second["state_id"]]
        with pytest.raises(ValueError, match="changed"):
            rolling_budget(registry, {"request": plan()}, first, clock[0])
        with pytest.raises(ValueError, match="clock"):
            rolling_budget(registry, {"request": plan()}, second, START)
        expired = rolling_budget(registry, {"request": plan()}, second, clock[0] + timedelta(days=1))
        assert expired["committed_decisions"] == expired["committed_principal_quote_quanta"] == 0


def test_declared_entry_hold_exit_preserves_existing_positions():
    value = envelope()
    value["decision"]["proposals"] = [proposal()]
    value["signals"] = [{"signal_id": "signal-1", "instrument_id": "paper:BTCUSDT", "action": "ENTRY",
                         "available_at": iso(START)}]
    account = {"report": {"account": {"balances": [{"asset": "BTC", "class": "ASSET_AVAILABLE", "quanta": 1}]}}}
    retained, trace = gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)
    assert retained == [] and trace[0]["decision"] == "PRESERVE_POSITION"
    account["report"]["account"]["balances"] = []
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0] == [proposal()]
    value["signals"][0]["action"] = "HOLD"
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0] == []
    value["signals"][0]["action"] = "EXIT"
    with pytest.raises(ValueError, match="zero target"):
        gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)
    value["decision"]["proposals"][0]["target_weight"] = "0"
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0][0]["target_weight"] == "0"
    with pytest.raises(ValueError, match="borrow"):
        gate_proposals(value, "DECLARED_POLICY_TARGETS_V1", account)
    value["signals"] = []
    with pytest.raises(ValueError, match="every proposed"):
        gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)


def test_controller_cycle_reuses_native_history_and_retains_exact_retry(tmp_path, monkeypatch):
    from gym.services import paper_controller_cycle as cycles
    from gym.services import paper_controller_records as records
    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )

    monkeypatch.setattr(persistent_paper, "now_utc", lambda: START)
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START)
    monkeypatch.setattr(records, "now_utc", lambda: START)
    monkeypatch.setattr(cycles, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    persistent_paper.initialize_paper_account(root, opening())
    paths = {"inbox_root": str(tmp_path / "inbox"), "evidence_root": str(tmp_path / "evidence"), "delivery_root": str(tmp_path / "delivery")}
    registered = records.register_plan(root, plan(), paths, "demo")
    value = envelope()
    value["decision"]["proposals"] = [proposal()]
    publish_controller_input(tmp_path / "inbox", value)
    cycle = records.acquire_cycle(root, registered, acquire_controller_input(tmp_path / "inbox", 1), "demo")
    receipt = cycles.execute_controller_cycle(root, cycle["id"])
    saved = cycles.saved_controller_cycle(root, cycle["id"])
    assert receipt["result_id"] == saved["result_id"]
    assert saved["native_result"]["revision"] == 2
    monkeypatch.setattr(cycles, "engine_identity", lambda: pytest.fail("completed cycle inspected changed code"))
    assert cycles.execute_controller_cycle(root, cycle["id"]) == receipt
    assert records.read_paper_controller(root, "daily-controller")["cycles"][0]["native_revision"] == 2


def test_non_usdt_controller_rolls_exact_quote_budget_and_replays(tmp_path, monkeypatch):
    from gym.services import paper_controller_cycle as cycles
    from gym.services import paper_controller_records as records
    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )
    from tests.test_paper_instruments import denominated_account, denominated_decision

    for module in (persistent_paper, experiment_registry, records, cycles):
        monkeypatch.setattr(module, "now_utc", lambda: START)
    root = tmp_path / "account"
    source_fixture(tmp_path / "evidence", symbol="SOLTMN")
    persistent_paper.initialize_paper_account(root, denominated_account("TMN", 0))
    paths = {"inbox_root": str(tmp_path / "inbox"), "evidence_root": str(tmp_path / "evidence"),
             "delivery_root": str(tmp_path / "delivery")}
    with pytest.raises(ValueError, match="quote"):
        records.register_plan(root, plan(), paths, "demo")
    contract = {**plan(), "quote_asset": "TMN"}
    registered = records.register_plan(root, contract, paths, "demo")
    value = envelope()
    native = denominated_decision("TMN", 0)
    del native["request_id"], native["expected_account_revision"]
    value["decision"] = native
    publish_controller_input(tmp_path / "inbox", value)
    cycle = records.acquire_cycle(root, registered, acquire_controller_input(tmp_path / "inbox", 1), "demo")
    receipt = cycles.execute_controller_cycle(root, cycle["id"])
    saved = cycles.saved_controller_cycle(root, cycle["id"])
    final = saved["native_result"]
    assert final["report"]["status"] == "SIMULATED"
    principal = sum(fill["fill"]["quote_quanta"] for order in final["report"]["orders"] for fill in order["fills"])
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": contract}, final, START)
        assert budget["remaining_principal_quote_quanta"] == 700 - principal
        assert budget["committed_decisions"] == 1
    assert cycles.execute_controller_cycle(root, cycle["id"]) == receipt


def _aggregate_plan(*, marks=None, limit="250"):
    from fractions import Fraction

    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import (
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )
    from gym.services.persistent_paper_snapshots import account_scope

    cash = {"USD": Fraction(5, 4), "IRR": Fraction(1, 3_000_000), "TMN": Fraction(1, 300_000)} if marks is None else marks
    bases = {"SOL": Fraction(100), "ETH": Fraction(100), "BTC": Fraction(100), "XRP": Fraction(100)}
    policy = SpotGrossRiskPolicy("USDT", bases, Fraction(1), illustrative_spot_stresses(bases, "USDT", cash), cash)
    mandate = PortfolioRiskMandate("aggregate-policy", (account_scope("case-1"),), policy, START,
                                  START + timedelta(minutes=5), "declared-fx-marks", "declared-rights")
    result = {**plan(), "schema": "tradinggym-paper-controller/3", "quote_asset": "USD",
              "risk_numeraire": "USDT", "risk_schedule": [mandate.body()]}
    result["rolling"]["max_notional_numeraire"] = limit
    return result


def test_aggregate_turnover_contract_is_opt_in_managed_and_exact():
    from gym.domain.paper_controller import validate_plan

    controls = _aggregate_plan()
    assert validate_plan(controls, "demo") == controls
    legacy = plan()
    legacy["rolling"]["max_notional_numeraire"] = "250"
    with pytest.raises(ValueError):
        validate_plan(legacy, "demo")
    for invalid in ("0", "-1", "0.0000001", 250, True, None, "NaN", "1000000000001"):
        bad = _aggregate_plan(limit=invalid)
        with pytest.raises(ValueError):
            validate_plan(bad, "demo")


def _aggregate_history(monkeypatch, controls):
    from gym.domain.persistent_paper import FAMILY
    from gym.domain.strategy import digest
    from gym.services import paper_controller_policy
    from tests.test_paper_instruments import instruments

    contracts, receipts, parents = [], [], {}
    for asset, base, exponent, principal in (("USDT", "SOL", 6, 100_000_000), ("USD", "ETH", 2, 8_000),
                                               ("IRR", "BTC", 0, 1), ("TMN", "XRP", 0, 1)):
        contract = instruments()[0]
        symbol = base + asset
        contract["symbol"] = symbol
        contract["rules"].update(instrument_id="paper:" + symbol, base_asset=base, quote_asset=asset,
                                 quote_exponent=exponent, price_tick="1")
        contracts.append(contract)
        key = "decision-" + asset
        parents[key] = {"family": FAMILY, "record_type": "DECISION",
                        "request": {"instruments": [contract], "mandate": {"quote_asset": asset}}}
        report = {"principal_quote": {"asset": asset, "atomic_exponent": exponent},
                  "orders": [{"fills": [{"fill": {"quote_quanta": principal}}]}]}
        receipts.append({"id": "receipt-" + asset, "parent": key, "recorded_at": iso(START),
                         "report": report, "report_sha256": digest(report)})
    initial = {"schema": "tradinggym-persistent-paper-account/3", "quote_asset": "USDT", "instruments": contracts}
    history = [{"id": "opening", "parent": None, "opening_declaration": initial, "recorded_at": iso(START),
                "report": {}, "report_sha256": digest({})}, *receipts]
    monkeypatch.setattr(paper_controller_policy, "read_account_history", lambda *_: history)

    class Registry:
        def read(self, key):
            return parents[key]

    account = {"state_id": history[-1]["id"], "report": {"account": {
        "portfolio_risk_mandate": controls["risk_schedule"][0]}}}
    return Registry(), account


def test_aggregate_turnover_converts_all_four_denominations_without_rounding_down(monkeypatch):
    controls = _aggregate_plan()
    registry, account = _aggregate_history(monkeypatch, controls)
    budget = rolling_budget(registry, {"request": controls}, account, START)
    aggregate = budget["aggregate_turnover"]
    assert aggregate["numeraire"] == "USDT" and aggregate["atomic_exponent"] == 6
    assert aggregate["policy_id"] == "aggregate-policy"
    assert aggregate["marks"] == {"USDT": "1", "USD": "5/4", "IRR": "1/3000000", "TMN": "1/300000"}
    assert aggregate["committed_principal_quanta"] == 200_000_004
    assert aggregate["remaining_principal_quanta"] == 49_999_996
    assert budget["committed_principal_quote_quanta"] == 8_000
    assert budget["remaining_principal_quote_quanta"] == 3_999
    assert budget["committed_decisions"] == 4
    controls["rolling"]["max_notional_quote"] = "100"
    assert rolling_budget(registry, {"request": controls}, account, START)["remaining_principal_quote_quanta"] == 2_000
    controls["rolling"]["max_notional_numeraire"] = "200"
    assert rolling_budget(registry, {"request": controls}, account, START)["remaining_principal_quote_quanta"] == 0


@pytest.mark.parametrize("failure", ["missing_mark", "expired", "different_policy"])
def test_aggregate_turnover_refuses_unpriced_or_unregistered_conversion(monkeypatch, failure):
    from fractions import Fraction

    controls = _aggregate_plan(marks={"USD": Fraction(5, 4), "IRR": Fraction(1, 3_000_000)} if failure == "missing_mark" else None)
    registry, account = _aggregate_history(monkeypatch, controls)
    at = START + timedelta(minutes=5) if failure == "expired" else START
    if failure == "different_policy":
        account["report"]["account"]["portfolio_risk_mandate"] = None
    with pytest.raises(ValueError, match="risk policy|cash mark"):
        rolling_budget(registry, {"request": controls}, account, at)


def test_aggregate_turnover_cap_limits_actual_controller_orders_and_survives_retry(tmp_path, monkeypatch):
    from dataclasses import replace
    from fractions import Fraction

    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.services import paper_controller, paper_financial_actions
    from tests.test_controller_risk_schedule import policies
    from tests.test_paper_controller import run, setup

    root, _, controls, clock, _ = setup(tmp_path, monkeypatch)
    for module in (paper_controller, paper_financial_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    initial = policies()[0]
    mandate = replace(initial, policy=replace(initial.policy, max_gross_weight=Fraction(1)),
                      expires_at=START + timedelta(minutes=5))
    assert isinstance(mandate, PortfolioRiskMandate)
    controls.update(schema="tradinggym-paper-controller/3", risk_schedule=[mandate.body()], max_cycles=1)
    controls["rolling"]["max_notional_numeraire"] = "110"
    outcome = run(root, controls, tmp_path)
    assert outcome["state"] == "COMPLETED", outcome
    final = persistent_paper.read_paper_account(root, "case-1")
    principal = sum(fill["fill"]["quote_quanta"] for order in final["report"]["orders"] for fill in order["fills"])
    assert 0 < principal <= 110_000_000
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": controls}, final, clock[0])
        assert budget["aggregate_turnover"]["committed_principal_quanta"] == principal
        assert budget["remaining_principal_quote_quanta"] == 110_000_000 - principal
    clock[0] = mandate.expires_at
    retry = run(root, controls, tmp_path)
    assert retry["state"] == "COMPLETED" and retry["workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == final
