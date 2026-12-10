"""Frozen native policy allocations map into fresh canonical paper decisions only."""

import copy
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.autonomous_paper_bridge import (
    EXECUTION_POLICY,
    SCHEMA,
    TARGET_SEMANTICS,
)
from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services import autonomous_paper as autonomous
from gym.services import autonomous_paper_bridge as bridge
from gym.services import experiment_registry
from gym.services import persistent_paper as accounts
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_autonomous_paper import native_fixture
from tests.test_autonomous_paper import request as autonomous_request
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import reserve_in


def bridge_fixture(tmp_path, monkeypatch):
    published = START + timedelta(minutes=31)
    at = START + timedelta(minutes=32)
    monkeypatch.setattr(autonomous, "now_utc", lambda: published)
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: published)
    monkeypatch.setattr(accounts, "now_utc", lambda: at)
    monkeypatch.setattr(bridge, "now_utc", lambda: at)
    native_fixture(tmp_path / "source").c.close()
    native_request = autonomous_request()
    native_request["mandate"]["mandate_id"] = "research-mandate"
    native_request["accounts"][0]["account_id"] = "case-1"
    native = autonomous.autonomous_paper_research(tmp_path / "autonomous", native_request, market_root=tmp_path / "source")
    for symbol in ("BTCUSDT", "ETHUSDT"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    original = opening()
    native_account = native_request["accounts"][0]
    original["treasury"] = {key: copy.deepcopy(native_account[key]) for key in ("minimum_buffer", "liabilities")}
    initial = accounts.initialize_paper_account(tmp_path / "account", original)
    value = decision()
    value.update(schema=SCHEMA, as_of=iso(at), expires_at=iso(at + timedelta(minutes=5)))
    value["mandate"]["max_gross_weight"] = "1"
    del value["proposals"]
    value["markets"][0].update(observed_at=iso(at), available_at=iso(at))
    value["markets"].append({**value["markets"][0], "symbol": "ETHUSDT", "bid": "49", "ask": "50"})
    target = native["report"]["accounts"][0]["targets"][-1]
    value["source"] = {"registration_id": native["registration_id"], "result_id": native["record_id"],
        "report_sha256": native["report_sha256"], "account_id": "case-1", "venue_id": "wallex",
        "target_at": target["at"], "max_target_age_seconds": 3600}
    value["mapping"] = {"source_venue_id": "wallex", "target_venue_id": "paper", "execution_policy": EXECUTION_POLICY,
                        "target_semantics": TARGET_SEMANTICS}
    references = []
    for symbol in ("BTCUSDT", "ETHUSDT"):
        reference = copy.deepcopy(proposal()["evidence"][0])
        reference["subject"] = "paper:" + symbol
        references.append({"symbol": symbol, "references": [reference]})
    value["proposal"] = {"purpose": "STRATEGIC", "horizon_seconds": 3600, "priority": 1, "evidence": references}
    run = lambda: bridge.autonomous_paper_account_bridge(tmp_path / "account", value,
        autonomous_root=tmp_path / "autonomous", evidence_root=tmp_path / "evidence")
    return value, native, initial, run


def test_bridge_binds_policy_provenance_and_uses_actual_account_fresh_books(tmp_path, monkeypatch):
    value, native, initial, run = bridge_fixture(tmp_path, monkeypatch)
    result = run()
    assert result["revision"] == 2 and result["previous_state_id"] == initial["state_id"]
    report = result["report"]
    assert report["status"] == "SIMULATED"
    assert report["proposal_basis"] == "AUTONOMOUS_POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"
    context = report["automation_source"]
    assert context["result_id"] == native["record_id"] and context["report_sha256"] == native["report_sha256"]
    assert context["selected_target_sha256"] == digest(native["report"]["accounts"][0]["targets"][-1])
    assert not context["native_fills_imported"] and not context["native_balances_imported"]
    assert reserve_in(report) == 300000000
    assert report["treasury_payments_executed"] is False
    assert {Decimal(row["modeled_price"]) for row in report["orders"]} <= {Decimal(100), Decimal(50)}
    assert report["account"]["scope"]["venue_id"] == "paper"
    assert run() == result
    with ExperimentRegistry(tmp_path / "account", store="demo") as registry:
        rows = [registry.read_record(*row) for row in registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.record_type')='DECISION'")]
    assert len(rows) == 1 and rows[0]["automation_source"] == context


@pytest.mark.parametrize("mutation,reason", [
    (lambda x: x["source"].update(report_sha256="0" * 64), "selected registration and report"),
    (lambda x: x["source"].update(target_at=iso(START + timedelta(seconds=1))), "exactly one READY"),
    (lambda x: x["source"].update(max_target_age_seconds=1), "target is stale"),
    (lambda x: x["source"].update(account_id="other"), "account selection"),
    (lambda x: x["mandate"].update(owner_id="different-owner"), "declared owner"),
    (lambda x: x["mapping"].update(execution_policy="COPY_NATIVE_FILL_AMOUNTS"), "explicit source-venue"),
    (lambda x: x.update(as_of=iso(START + timedelta(minutes=30))), "chronology"),
])
def test_bridge_refuses_unmatched_stale_future_or_implicit_source_mapping(tmp_path, monkeypatch, mutation, reason):
    value, _, initial, run = bridge_fixture(tmp_path, monkeypatch)
    mutation(value)
    if "chronology" in reason:
        for quote in value["markets"]:
            quote.update(observed_at=value["as_of"], available_at=value["as_of"])
    with pytest.raises(ValueError, match=reason):
        run()
    assert accounts.read_paper_account(tmp_path / "account", "case-1") == initial


def test_bridge_uses_investable_canonical_equity_instead_of_native_cash_or_protected_cash(tmp_path, monkeypatch):
    value, _, _, _ = bridge_fixture(tmp_path, monkeypatch)
    original = opening()
    native = autonomous_request()["accounts"][0]
    original.update(opening_cash="1500", treasury={key: copy.deepcopy(native[key]) for key in ("minimum_buffer", "liabilities")})
    accounts.initialize_paper_account(tmp_path / "different-cash", original)
    value["mandate"].update(max_order_quote="2000", max_total_notional="2000")
    result = bridge.autonomous_paper_account_bridge(tmp_path / "different-cash", value,
        autonomous_root=tmp_path / "autonomous", evidence_root=tmp_path / "evidence")
    report = result["report"]
    assert reserve_in(report) == 300000000
    for order in report["orders"]:
        quote = next(row for row in value["markets"] if row["symbol"] == order["symbol"])
        mid = (Fraction(quote["bid"]) + Fraction(quote["ask"])) / 2
        expected_quanta = (Fraction(1200) * Fraction(2, 5) / mid * 10**8).__floor__()
        assert Fraction(order["planned_quantity"]) == Fraction(expected_quanta, 10**8)
    assert Fraction(report["attribution"]["opening_nav"]) == 1500


def test_new_bridge_checks_target_freshness_again_at_consumption(tmp_path, monkeypatch):
    value, _, initial, run = bridge_fixture(tmp_path, monkeypatch)
    value["source"]["max_target_age_seconds"] = 121
    monkeypatch.setattr(bridge, "now_utc", lambda: START + timedelta(minutes=32, seconds=5))
    with pytest.raises(ValueError, match="stale at native consumption"):
        run()
    assert accounts.read_paper_account(tmp_path / "account", "case-1") == initial


def test_bridge_cannot_omit_treasury_declarations_or_substitute_equal_total_obligations(tmp_path, monkeypatch):
    value, _, _, _ = bridge_fixture(tmp_path, monkeypatch)
    native = autonomous_request()["accounts"][0]
    for ordinal, contract in enumerate((None, {"minimum_buffer": "300", "liabilities": []},
                                       {"minimum_buffer": native["minimum_buffer"], "liabilities": [
                                           {**native["liabilities"][0], "evidence_ref": "unrelated"}]})):
        original = opening()
        if contract is not None:
            original["treasury"] = contract
        root = tmp_path / f"unmatched-{ordinal}"
        initial = accounts.initialize_paper_account(root, original)
        with pytest.raises(ValueError, match="exact autonomous buffer"):
            bridge.autonomous_paper_account_bridge(root, value, autonomous_root=tmp_path / "autonomous", evidence_root=tmp_path / "evidence")
        assert accounts.read_paper_account(root, "case-1") == initial
