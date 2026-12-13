"""Native multilateral net positions must conserve cash and preserve gross fees."""

import copy
from datetime import UTC, datetime, timedelta

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from gym.domain.paper_account_transfers import (
    CLEARING_PLAN_SCHEMA,
    clearing_positions,
    plan_multilateral_net_settlement,
    project_clearing_cash,
)
from gym.domain.paper_instruments import cash_scale
from gym.domain.persistent_paper import TREASURY_HOLD
from gym.domain.strategy import digest

AT = datetime(2026, 12, 13, tzinfo=UTC)


def facts():
    return {"status": "ACTIVE", "access_expires_at": None, "observed_at": AT.isoformat(),
            "known_at": AT.isoformat(), "evidence_ref": "declared-access"}


def states(tmp_path, asset="USDT", *, reserve=0):
    scale = cash_scale(asset)
    store = FinancialStore(tmp_path / "ledger.sqlite")
    previous, scopes = {}, {}
    for key, available in (("a", 32), ("b", 3), ("c", 4)):
        scope = LedgerScope(FinancialEnvironment.PAPER, "paper", key)
        scopes[key] = scope
        held = reserve if key == "b" else 0
        store.commit_transaction(AccountingTransaction(scope, "opening", "OPENING", transfer(
            scale, available + held, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE)), committed_at=AT)
        if held:
            store.commit_transaction(ProposalAdmissionCommand(AccountingTransaction(scope, "reserve", "TREASURY_RESERVE",
                transfer(scale, held, AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                         destination_key=TREASURY_HOLD), origin_frame_id="declared-reserve"),
                store.scope_sequence(scope)), committed_at=AT)
        native = FinancialStore.scope_snapshot(store.path, scope)
        balances = [{"asset": account.scale.asset, "atomic_exponent": account.scale.atomic_exponent,
                     "class": account.account_class.value, "sub_key": account.sub_key, "quanta": str(quantity)}
                    for account, quantity in native.balances]
        previous[key] = {"id": digest({"opening": key}), "account_id": key, "revision": 1,
            "opening_declaration": {"account_id": key, "venue_id": "paper", "owner_id": "owner", "mandate_id": "mandate",
                "quote_asset": asset, "treasury": {"minimum_buffer": scale.encode(held), "liabilities": []}},
            "decision_as_of": AT.isoformat(), "recorded_at": AT.isoformat(),
            "report": {"account": {"balances": balances, "orders": [], "journal_through": AT.isoformat(),
                                    "reconciliation_breaks": 0}}}
    return store, scopes, previous


def packet(previous, asset="USDT"):
    scale = cash_scale(asset)
    return {"schema": CLEARING_PLAN_SCHEMA, "request_id": "clearing-request", "clearing_id": "cycle",
            "clearing_venue_id": "declared-venue", "owner_id": "owner", "mandate_id": "mandate", "asset": asset,
            "as_of": AT.isoformat(), "expires_at": (AT + timedelta(minutes=5)).isoformat(), "max_fact_age_seconds": 60,
            "participants": [{"account_id": key, "expected_account_revision": row["revision"],
                              "expected_state_id": row["id"], "facts": facts()} for key, row in previous.items()],
            "obligations": [{"transfer_id": key, "source_account_id": source, "destination_account_id": target,
                             "amount": scale.encode(amount), "fee": scale.encode(fee)}
                            for key, source, target, amount, fee in (("ab", "a", "b", 100, 2),
                                                                     ("bc", "b", "c", 80, 3),
                                                                     ("ca", "c", "a", 70, 4))],
            "agreement": {"evidence_ref": "agreement", "observed_at": AT.isoformat(), "known_at": AT.isoformat(),
                          "expires_at": (AT + timedelta(minutes=5)).isoformat()}}


@pytest.mark.parametrize("asset", ["USDT", "USD", "IRR", "TMN"])
def test_native_plan_conserves_principal_and_charges_each_original_fee(tmp_path, asset):
    store, scopes, previous = states(tmp_path, asset, reserve=10)
    request = packet(previous, asset)
    original, head = copy.deepcopy(previous), store.verify()
    positions, plans = plan_multilateral_net_settlement(previous, request, consumed_at=AT)
    assert {row.node_id: (row.net_payable_quanta, row.net_receivable_quanta, row.fee_quanta) for row in positions} == {
        "a": (30, 0, 2), "b": (0, 20, 3), "c": (0, 10, 4)}
    assert previous == original and store.verify() == head
    scale = cash_scale(asset)
    for key, (treasury, steps) in plans.items():
        assert treasury["contract"] == previous[key]["opening_declaration"]["treasury"]
        assert not treasury["movements"]
        assert steps[0].kind == "MULTILATERAL_PAPER_NET_SETTLEMENT" and not steps[0].acknowledged
        scope = scopes[key]
        preview = dict(project_clearing_cash(scope, FinancialStore.scope_snapshot(store.path, scope).balances, steps))
        tx = AccountingTransaction(scope, "clearing:" + key, steps[0].kind, steps[0].postings,
                                   origin_frame_id=digest(request))
        store.commit_transaction(ProposalAdmissionCommand(tx, store.scope_sequence(scope)), committed_at=AT)
        assert dict(FinancialStore.scope_snapshot(store.path, scope).balances) == preview
    assert {key: store.balance(scope, LedgerAccount(scale, AccountClass.ASSET_AVAILABLE))
            for key, scope in scopes.items()} == {"a": 0, "b": 20, "c": 10}
    assert {key: store.balance(scope, LedgerAccount(scale, AccountClass.EXPENSE_TRANSFER))
            for key, scope in scopes.items()} == {"a": 2, "b": 3, "c": 4}
    assert sum(store.balance(scope, LedgerAccount(scale, AccountClass.EQUITY_EXTERNAL_FLOW))
               for scope in scopes.values()) == 0
    assert store.balance(scopes["b"], LedgerAccount(scale, AccountClass.RESERVATION_HOLD, TREASURY_HOLD)) == 10
    store.verify()


@pytest.mark.parametrize("node, available", [("a", 31), ("b", 2), ("c", 0)])
def test_prefunding_is_required_before_any_net_credit(tmp_path, node, available):
    store, _, previous = states(tmp_path, reserve=10)
    row = next(item for item in previous[node]["report"]["account"]["balances"] if item["class"] == "ASSET_AVAILABLE")
    row["quanta"] = str(available)
    original, head = copy.deepcopy(previous), store.verify()
    with pytest.raises(ValueError, match="net payable principal and fee"):
        plan_multilateral_net_settlement(previous, packet(previous), consumed_at=AT)
    assert previous == original and store.verify() == head


@pytest.mark.parametrize("mutation, message", [
    ("missing", "exact"), ("duplicate", "distinct"), ("duplicate-obligation", "obligation identity"),
    ("self-transfer", "endpoints"), ("foreign", "owner"), ("mandate", "mandate"),
    ("state", "predecessor"), ("revision", "predecessor"), ("future", "clock"),
    ("frozen", "active unexpired"), ("expired-access", "active unexpired"),
    ("stale-access", "stale"), ("expired-agreement", "agreement"), ("future-agreement", "agreement"),
    ("unsettled-order", "settled"), ("unsettled-fx", "settled"), ("reconciliation", "reconciled"),
    ("scale", "denomination"), ("fractional", "quantum"), ("negative-fee", "nonnegative"),
])
def test_native_plan_rejects_invalid_membership_clocks_or_custody(tmp_path, mutation, message):
    store, _, previous = states(tmp_path)
    request = packet(previous)
    account = previous["b"]["report"]["account"]
    member = request["participants"][1]
    if mutation == "missing":
        previous.pop("c")
    elif mutation == "duplicate":
        request["participants"][2] = copy.deepcopy(member)
    elif mutation == "duplicate-obligation":
        request["obligations"][1]["transfer_id"] = request["obligations"][0]["transfer_id"]
    elif mutation == "self-transfer":
        request["obligations"][0]["destination_account_id"] = "a"
    elif mutation in ("foreign", "mandate"):
        previous["b"]["opening_declaration"]["owner_id" if mutation == "foreign" else "mandate_id"] = "different"
    elif mutation == "state":
        member["expected_state_id"] = "0" * 64
    elif mutation == "revision":
        member["expected_account_revision"] = 2
    elif mutation == "future":
        previous["b"]["recorded_at"] = (AT + timedelta(seconds=1)).isoformat()
    elif mutation == "frozen":
        member["facts"]["status"] = "FROZEN"
    elif mutation == "expired-access":
        member["facts"]["access_expires_at"] = AT.isoformat()
    elif mutation == "stale-access":
        member["facts"].update(observed_at=(AT - timedelta(seconds=60)).isoformat())
    elif mutation == "expired-agreement":
        request["agreement"]["expires_at"] = (AT + timedelta(seconds=1)).isoformat()
    elif mutation == "future-agreement":
        request["agreement"]["known_at"] = (AT + timedelta(seconds=1)).isoformat()
    elif mutation == "unsettled-order":
        account["orders"] = [{"state": "WORKING"}]
    elif mutation == "unsettled-fx":
        account["balances"].append({"asset": "USD", "atomic_exponent": 2, "class": "CLEARING_UNSETTLED",
                                    "sub_key": "cash-fx:pending", "quanta": "1"})
    elif mutation == "reconciliation":
        account["reconciliation_breaks"] = 1
    elif mutation == "scale":
        account["balances"][0]["atomic_exponent"] = 2
    elif mutation == "fractional":
        request["obligations"][0]["amount"] = "0.0000001"
    elif mutation == "negative-fee":
        request["obligations"][0]["fee"] = "-1"
    original, head = copy.deepcopy(previous), store.verify()
    with pytest.raises(ValueError, match=message):
        plan_multilateral_net_settlement(previous, request, consumed_at=AT + timedelta(seconds=1))
    assert previous == original and store.verify() == head


def test_shared_netting_positions_are_deterministic_and_conserve_all_fees():
    legs = (("a", "b", 100, 2), ("b", "c", 80, 3), ("c", "a", 70, 4))
    original = clearing_positions(("a", "b", "c"), legs)
    assert clearing_positions(("c", "a", "b"), tuple(reversed(legs))) == original
    assert sum(row.gross_outgoing_quanta for row in original) == 250
    assert sum(row.net_payable_quanta for row in original) == sum(row.net_receivable_quanta for row in original) == 30
    assert sum(row.prefund_quanta for row in original) == 39


def test_zero_net_principal_keeps_gross_fees(tmp_path):
    _, _, previous = states(tmp_path)
    request = packet(previous)
    for obligation in request["obligations"]:
        obligation["amount"] = "0.0001"
    positions, plans = plan_multilateral_net_settlement(previous, request, consumed_at=AT)
    assert all(not row.net_payable_quanta and not row.net_receivable_quanta for row in positions)
    assert all(len(steps[0].postings) == 2 for _, steps in plans.values())
    assert sum(row.prefund_quanta for row in positions) == 9


def test_clearing_accepts_registered_multi_quote_sleeves(tmp_path):
    from tests.test_paper_instruments import instruments

    _, _, previous = states(tmp_path)
    spot = instruments()[0]
    other = copy.deepcopy(spot)
    other.update(symbol="ETHUSD")
    other["rules"].update(instrument_id="paper:ETHUSD", base_asset="ETH", quote_asset="USD", quote_exponent=2)
    previous["a"]["opening_declaration"].update(
        schema="tradinggym-persistent-paper-account/3", instruments=[spot, other])
    positions, plans = plan_multilateral_net_settlement(previous, packet(previous), consumed_at=AT)
    assert len(positions) == len(plans) == 3
