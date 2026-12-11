"""Mixed-currency valuation of coherent native and persistent account scopes."""

import copy
import json
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.cli import main
from gym.domain.accounting.cash_fx import CashFXPhase
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingTransaction, transfer
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import iso
from gym.services import paper_financial_actions, paper_workspace
from gym.services.trading import account_twin
from tests.test_cash_fx_settlement import (
    ACCOUNT,
    AT,
    OTHER,
    execute,
    open_account,
    terms,
)
from tests.test_persistent_financial_actions import account as account
from tests.test_persistent_financial_actions import balances, instruction


def mark(asset, mid, bid, ask, stress_bid, stress_ask, at=AT):
    return {"asset": asset, "observed_at": iso(at), "available_at": iso(at),
            "mid": mid, "bid": bid, "ask": ask, "stress_bid": stress_bid,
            "stress_ask": stress_ask, "source_ref": "declared-" + asset}


def valuation(at=AT):
    return {"numeraire": "USDT", "at": iso(at), "max_age_seconds": 60,
            "marks": [mark("TMN", "0.000008", "0.000007", "0.000009", "0.000006", "0.00001", at),
                      mark("USD", "1.02", "1.01", "1.03", "0.99", "1.05", at)]}


def native_fixture(tmp_path):
    path = tmp_path / "ledger.sqlite"
    store = FinancialStore(path)
    fx = execute(store, open_account(store))
    usd = AssetScaleSpec("USD", 2)
    store.commit_transaction(AccountingTransaction(OTHER, "opening", "OPENING", transfer(
        usd, 10000, C.EQUITY_OPENING, C.ASSET_AVAILABLE)), committed_at=AT)
    debt = store.commit_transaction(AccountingTransaction(OTHER, "loan", "LOAN", transfer(
        usd, 1000, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="loan")), committed_at=AT)
    request = {"schema": "portfolio-valuation/1", "scope_revisions": [
        {"venue_id": scope.venue_id, "account_id": scope.account_id, "scope_seq": receipt.seq}
        for scope, receipt in ((ACCOUNT, fx), (OTHER, debt))], **valuation()}
    return store, debt, request


def test_native_coherent_valuation_preserves_gross_debt_and_unsettled_fx(tmp_path):
    store, head, request = native_fixture(tmp_path)
    report = account_twin.portfolio_valuation_report(store.path, ACCOUNT, request)
    result = report["valuation"]
    assert report["head"]["tx_sha256"] == head.tx_sha256
    assert report["status"] == "VERIFIED" and result["status"] == "VALUED"
    assert Decimal(result["marked_nav"]) == Decimal("103.449208")
    assert Decimal(result["gross_assets_marked"]) == Decimal("113.649208")
    assert Decimal(result["gross_liabilities_marked"]) == Decimal("10.2")
    assert Decimal(result["encumbered_marked"]) == Decimal("0.959208")
    assert Decimal(result["executable_nav"]) == Decimal("101.29")
    assert Decimal(result["stress_nav"]) == Decimal("98.89")
    assert report["read_only"] and not report["funded_authority"]
    assert not report["atomic_admission"]
    assert report["accounts"][0]["valuation"]["encumbered_marked"] == "0.959208"
    assert report["accounts"][1]["valuation"]["gross_liabilities_marked"] == "10.2"
    assert store.verify() == head


def test_native_valuation_refuses_stale_vector_missing_scope_and_future_mark(tmp_path):
    store, head, request = native_fixture(tmp_path)
    bad = copy.deepcopy(request)
    bad["scope_revisions"][1]["scope_seq"] -= 1
    with pytest.raises(ValueError, match="scope changed"):
        account_twin.portfolio_valuation_report(store.path, ACCOUNT, bad)
    bad = copy.deepcopy(request)
    bad["scope_revisions"] = bad["scope_revisions"][1:]
    with pytest.raises(ValueError, match="selected scope"):
        account_twin.portfolio_valuation_report(store.path, ACCOUNT, bad)
    bad = copy.deepcopy(request)
    bad["marks"][0]["available_at"] = iso(AT + timedelta(seconds=1))
    result = account_twin.portfolio_valuation_report(store.path, ACCOUNT, bad)["valuation"]
    assert result["status"] == "MISSING_MARKS" and result["missing_assets"] == ("TMN",)
    assert all(result[key] is None for key in ("marked_nav", "gross_assets_marked", "executable_nav"))
    assert store.verify() == head


def test_native_valuation_does_not_net_unreconciled_scope_into_spendable_wealth(tmp_path):
    store, _, request = native_fixture(tmp_path)
    usd = AssetScaleSpec("USD", 2)
    updated = store.commit_transaction(AccountingTransaction(OTHER, "unknown", "UNKNOWN", transfer(
        usd, 100, C.SUSPENSE_UNRECONCILED, C.ASSET_AVAILABLE, source_key="unknown")), committed_at=AT)
    request["scope_revisions"][1]["scope_seq"] = updated.seq
    report = account_twin.portfolio_valuation_report(store.path, ACCOUNT, request)
    assert report["valuation"]["status"] == "UNRECONCILED"
    assert report["valuation"]["executable_nav"] is None
    assert report["valuation"]["stress_nav"] is None
    assert report["valuation"]["marked_nav"] == "103.449208"
    assert report["accounts"][0]["valuation"]["status"] == "VALUED"
    assert store.verify() == updated


def test_existing_cli_valuation_flag_supports_versioned_portfolio_request(tmp_path, capsys):
    store, _, request = native_fixture(tmp_path)
    source = tmp_path / "valuation.json"
    source.write_text(json.dumps(request), encoding="utf-8")
    argv = ["account-twin", str(store.path), "--environment", "paper", "--venue", ACCOUNT.venue_id,
            "--account", ACCOUNT.account_id, "--valuation", str(source)]
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["valuation"]["marked_nav"] == "103.449208"
    request["marks"] = []
    source.write_text(json.dumps(request), encoding="utf-8")
    assert main(argv) == 3
    assert json.loads(capsys.readouterr().out)["valuation"]["status"] == "MISSING_MARKS"


def test_persistent_workspace_valuation_binds_exact_account_state_and_fx_settlement(account, monkeypatch):
    root, clock, initial, _ = account
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    quote = terms()
    executed = paper_financial_actions.apply_paper_financial_action(root, instruction(
        AT, initial["revision"], CashFXPhase.EXECUTE.value, quote.body()))
    req = {"schema": "tradinggym-paper-workspace/2", "owner_id": "owner", "mandate_id": "mandate",
           "account_ids": ["one"], "history_limit": 2, "expected_states": {"one": executed["state_id"]},
           "valuation": valuation()}
    report = paper_workspace.paper_workspace(root, req)
    assert report["schema"] == req["schema"]
    assert report["valuation"]["marked_nav"] == "9.949207"
    assert report["valuation"]["executable_nav"] == "3.989999"
    assert report["valuation"]["encumbered_marked"] == "5.959208"
    assert report["accounts"][0]["spot_financial_controls"]["status"] == "BLOCKED"
    assert not report["funded_authority"]
    clock[0] = quote.arrive_at
    settled = paper_financial_actions.apply_paper_financial_action(root, instruction(
        clock[0], executed["revision"], CashFXPhase.SETTLE.value, quote.body(), "settled"))
    with pytest.raises(ValueError, match="state changed"):
        paper_workspace.paper_workspace(root, req)
    req["expected_states"]["one"] = settled["state_id"]
    req["valuation"] = valuation(clock[0])
    report = paper_workspace.paper_workspace(root, req)
    assert report["valuation"]["marked_nav"] == "9.949207"
    assert report["valuation"]["executable_nav"] == "4.829306"
    assert report["valuation"]["encumbered_marked"] == "5"
    assert balances(settled)[("TMN", "ASSET_AVAILABLE", "")] == 119901
    assert report["accounts"][0]["spot_financial_controls"]["status"] == "BLOCKED"
    req["valuation"]["at"] = iso(AT)
    with pytest.raises(ValueError, match="precedes"):
        paper_workspace.paper_workspace(root, req)
    req["valuation"] = valuation(clock[0] + timedelta(seconds=1))
    with pytest.raises(ValueError, match="future"):
        paper_workspace.paper_workspace(root, req)


def test_persistent_portfolio_counts_paired_cash_in_transit_exactly_once(tmp_path, monkeypatch):
    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import (
        acknowledgement,
        setup_accounts,
        transfer_request,
    )

    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    pending = paper_account_transfers.apply_paper_account_transfer(root, transfer_request(clock))
    request = {"schema": "tradinggym-paper-workspace/2", "owner_id": source["owner_id"],
               "mandate_id": source["mandate_id"], "account_ids": [source["account_id"], destination["account_id"]],
               "history_limit": 2, "expected_states": {row["account_id"]: row["state_id"]
               for row in (pending["source"], pending["destination"])},
               "valuation": {"numeraire": "USDT", "at": iso(clock[0]), "max_age_seconds": 60, "marks": []}}
    observed = paper_workspace.paper_workspace(root, request)["valuation"]
    assert observed["marked_nav"] == "1009.999998"
    assert observed["encumbered_marked"] == "100.000001"
    assert observed["executable_nav"] == "909.999997"
    settled = paper_account_transfers.apply_paper_account_transfer(root, acknowledgement(clock))
    request["expected_states"] = {row["account_id"]: row["state_id"] for row in
                                  (settled["source"], settled["destination"])}
    request["valuation"]["at"] = iso(clock[0])
    observed = paper_workspace.paper_workspace(root, request)["valuation"]
    assert observed["marked_nav"] == "1009.999998"
    assert observed["encumbered_marked"] == "0"
    assert observed["executable_nav"] == "1009.999998"


def paper_risk_packet(source, destination, at, *, proposal="destination", reserve=20_000_000, quantity=10_000_000):
    from fractions import Fraction

    from gym.domain.spot_risk import (
        SpotAdmissionRisk,
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )

    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    return {"schema": "tradinggym-paper-portfolio-assessment/1", "owner_id": source["owner_id"],
            "mandate_id": source["mandate_id"], "members": [
                {"journal_index": index, "account_id": row["account_id"], "expected_state_id": row["state_id"]}
                for index, row in enumerate((source, destination))],
            "as_of": iso(at), "proposal_account_id": proposal, "risk": SpotAdmissionRisk(policy, 0).body(),
            "terms": {"base": {"asset": "BTC", "atomic_exponent": 8},
                      "quote": {"asset": "USDT", "atomic_exponent": 6}, "side": "BUY",
                      "limit_price": "100", "proceeds_on_settlement": False},
            "quantity_quanta": quantity, "quote_reserve_quanta": reserve,
            "valuation": {"numeraire": "USDT", "at": iso(at), "max_age_seconds": 60,
                          "marks": [mark("BTC", "100", "99", "101", "90", "110", at)]}}


def test_persistent_portfolio_risk_cannot_borrow_cash_from_another_journal(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    request = paper_risk_packet(source, destination, clock[0])
    before = [(root / "experiments.sqlite3").read_bytes() for root in roots]
    result = paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    assert result["allowed"] is False
    assert any(row["custody"] and Decimal(row["worst"]) > 0 for row in result["bounds"] if row["scenario"] == "HARD")
    assert result["valuation"]["marked_nav"] == "1010"
    assert result["read_only"] and not result["atomic_admission"] and not result["funded_authority"]
    assert [row["state_id"] for row in result["members"]] == [source["state_id"], destination["state_id"]]
    assert before == [(root / "experiments.sqlite3").read_bytes() for root in roots]
    request["proposal_account_id"] = source["account_id"]
    assert paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])["allowed"]


def test_persistent_portfolio_assessment_rejects_stale_membership_and_aliases(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    request = paper_risk_packet(source, destination, clock[0])
    bad = copy.deepcopy(request)
    bad["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        paper_workspace.assess_paper_portfolio(roots[0], bad, peer_roots=[roots[1]])
    bad = copy.deepcopy(request)
    bad["members"][1]["account_id"] = source["account_id"]
    with pytest.raises(ValueError, match="unique account"):
        paper_workspace.assess_paper_portfolio(roots[0], bad, peer_roots=[roots[1]])
    with pytest.raises(ValueError, match="distinct journals"):
        paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[0]])
    bad = copy.deepcopy(request)
    bad["owner_id"] = "another-owner"
    with pytest.raises(ValueError, match="owner or mandate"):
        paper_workspace.assess_paper_portfolio(roots[0], bad, peer_roots=[roots[1]])
    bad = copy.deepcopy(request)
    bad["as_of"] = iso(clock[0] + timedelta(seconds=1))
    bad["valuation"]["at"] = bad["as_of"]
    with pytest.raises(ValueError, match="future"):
        paper_workspace.assess_paper_portfolio(roots[0], bad, peer_roots=[roots[1]])


def test_persistent_portfolio_assessment_verifies_cross_journal_counterpart(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import cross_request, separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    backup = tmp_path / "before.sqlite"
    with closing(sqlite3.connect(roots[1] / "experiments.sqlite3")) as live, closing(sqlite3.connect(backup)) as saved:
        live.backup(saved)
    settled = paper_account_transfers.apply_paper_account_transfer(roots[0], cross_request(clock, amount="100", reverse="99"),
                                                                   destination_root=roots[1])
    request = paper_risk_packet(settled["source"], settled["destination"], clock[0])
    report = paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    assert report["cross_journal_pairs_verified"] == [settled["coordination_sha256"]]
    assert report["valuation"]["marked_nav"] == "1009.999995"
    with closing(sqlite3.connect(backup)) as saved, closing(sqlite3.connect(roots[1] / "experiments.sqlite3")) as live:
        saved.backup(live)
    request["members"][1]["expected_state_id"] = destination["state_id"]
    with pytest.raises(ValueError, match="counterpart"):
        paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    request["members"] = request["members"][:1]
    request["proposal_account_id"] = source["account_id"]
    with pytest.raises(ValueError, match="counterpart"):
        paper_workspace.assess_paper_portfolio(roots[0], request)


def test_persistent_portfolio_assessment_cli_and_same_journal(tmp_path, monkeypatch, capsys):
    from tests.test_paper_account_transfers import setup_accounts

    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    request = paper_risk_packet(source, destination, clock[0], proposal="case-1")
    request["members"][1]["journal_index"] = 0
    path = tmp_path / "assessment.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    assert main(["workbench", "paper-portfolio-assess", str(root), str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["allowed"] and report["cross_journal_pairs_verified"] == []
    assert report["valuation"]["marked_nav"] == "1010"


def test_persistent_mixed_quote_assessment_keeps_each_denomination_and_cash_custody(tmp_path, monkeypatch):
    from fractions import Fraction

    from gym.domain.spot_risk import (
        SpotAdmissionRisk,
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )
    from gym.services import experiment_registry, persistent_paper
    from tests.test_paper_instruments import denominated_account
    from tests.test_persistent_paper import opening

    for module in (persistent_paper, experiment_registry, paper_workspace):
        monkeypatch.setattr(module, "now_utc", lambda: AT)
    root, peer = tmp_path / "usd", tmp_path / "usdt"
    value = denominated_account("USD", 2)
    value["opened_at"] = iso(AT)
    for row in value["instruments"]:
        row.update(effective_from=iso(AT), known_from=iso(AT), effective_to=None)
    source = persistent_paper.initialize_paper_account(root, value)
    dest = persistent_paper.initialize_paper_account(peer, {**opening(), "account_id": "destination",
        "initialization_id": "peer-opening", "opened_at": iso(AT), "opening_cash": "10"})
    request = paper_risk_packet(source, dest, AT)
    with pytest.raises(ValueError, match="member quote"):
        paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])
    marks, cash = {"BTC": Fraction(100), "ETH": Fraction(10), "SOL": Fraction(100)}, {"USD": Fraction(1)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT", cash), cash)
    request["risk"] = SpotAdmissionRisk(policy, 0).body()
    request["valuation"]["marks"].append(mark("USD", "1", "1", "1", "1", "1"))
    report = paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])
    assert not report["allowed"] and report["valuation"]["marked_nav"] == "1010"
    request.update(proposal_account_id=source["account_id"], quantity_quanta=100_000, quote_reserve_quanta=2_000)
    request["terms"].update(base={"asset": "SOL", "atomic_exponent": 6}, quote={"asset": "USD", "atomic_exponent": 2})
    assert paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])["allowed"]
    request["terms"]["quote"]["atomic_exponent"] = 6
    with pytest.raises(ValueError, match="declared PAPER instrument"):
        paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])


def test_persistent_portfolio_risk_counts_independent_working_orders_and_treasury_reserve(tmp_path, monkeypatch):
    from gym.services import paper_order_actions, persistent_paper
    from tests.test_paper_order_actions import admission, setup
    from tests.test_persistent_paper import opening

    value = opening()
    value["treasury"] = {"minimum_buffer": "100", "liabilities": []}
    root, clock, source = setup(tmp_path, monkeypatch, initial=value)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    peer = tmp_path / "peer"
    destination = persistent_paper.initialize_paper_account(peer, {**opening(), "account_id": "destination",
        "initialization_id": "peer-opening"})
    request = paper_risk_packet(source, destination, clock[0], reserve=600_000_000, quantity=600_000_000)
    assert paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])["allowed"]
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    assert opened["pending_order_ids"]
    request["members"][0]["expected_state_id"] = opened["state_id"]
    report = paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])
    assert not report["allowed"]
    assert any(not row["custody"] and row["scenario"] != "HARD" for row in report["bounds"])
    assert report["valuation"]["encumbered_marked"] != "0"
    request.update(proposal_account_id=opened["account_id"], quantity_quanta=600_000_000, quote_reserve_quanta=600_000_000)
    report = paper_workspace.assess_paper_portfolio(root, request, peer_roots=[peer])
    assert not report["allowed"]


def test_persistent_portfolio_rejects_non_cash_risk_classification(tmp_path, monkeypatch):
    from fractions import Fraction

    from gym.domain.spot_risk import (
        SpotAdmissionRisk,
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )
    from tests.test_paper_account_transfers import separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    request = paper_risk_packet(source, destination, clock[0])
    # A caller cannot turn a risky holding into non-risky cash in this profile.
    cash, marks = {"ETH": Fraction(10)}, {"BTC": Fraction(100)}
    request["risk"] = SpotAdmissionRisk(SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2),
        illustrative_spot_stresses(marks, "USDT", cash), cash), 0).body()
    with pytest.raises(ValueError, match="supported cash denominations"):
        paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])


def test_persistent_portfolio_risk_cannot_understate_reserved_principal(tmp_path, monkeypatch):
    from tests.test_paper_account_transfers import separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    request = paper_risk_packet(source, destination, clock[0], reserve=1)
    with pytest.raises(ValueError, match="full limit-price principal"):
        paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    request["terms"]["limit_price"] = None
    with pytest.raises(ValueError, match="bounded limit price"):
        paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])


def test_persistent_portfolio_assesses_paged_state_with_noncontributing_verification_peer(tmp_path, monkeypatch):
    from gym.services import paper_account_transfers
    from gym.services.paper_history_storage import migrate_paper_history
    from tests.test_paper_account_transfers import cross_request, separate_accounts

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    for root, prior in zip(roots, (source, destination), strict=True):
        migrate_paper_history(root, {"schema": "tradinggym-paper-history-migration/1", "request_id": "paged",
            "account_id": prior["account_id"], "owner_id": prior["owner_id"], "mandate_id": prior["mandate_id"],
            "expected_account_revision": 1})
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], cross_request(clock, amount="100", reverse="99"),
                                                                destination_root=roots[1])
    request = paper_risk_packet(result["source"], result["destination"], clock[0], proposal=source["account_id"])
    request["members"] = request["members"][:1]
    report = paper_workspace.assess_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    assert result["source"]["report"]["financial_journal"]["format"] == "SQLITE3_PAGESET_V1"
    assert report["cross_journal_pairs_verified"] == [result["coordination_sha256"]]
    assert len(report["members"]) == 1 and len(report["journal_refs"]) == 2
    assert report["valuation"] == report["members"][0]["valuation"]
