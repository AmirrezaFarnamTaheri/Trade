"""Paired PAPER transfers keep principal in one account until acknowledged."""

from datetime import timedelta

import pytest

from gym.services import experiment_registry, paper_account_transfers, persistent_paper
from tests.support import START
from tests.test_paper_treasury_actions import balances
from tests.test_persistent_paper import opening


def initialize_destination(root, clock):
    return persistent_paper.initialize_paper_account(root, {
        **opening(), "account_id": "destination", "initialization_id": "destination-opening",
        "opened_at": clock[0].isoformat(), "opening_cash": "10", "opening_positions": []})


def setup_accounts(tmp_path, monkeypatch, *, paired=True):
    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "accounts"
    source = persistent_paper.initialize_paper_account(root, opening())
    destination = initialize_destination(root, clock) if paired else None
    return root, clock, source, destination


def transfer_request(clock, ordinal=1, *, operation=None, source_revision=None, destination_revision=None):
    clock[0] = START + timedelta(seconds=ordinal)
    at = clock[0].isoformat()
    facts = {"status": "ACTIVE", "access_expires_at": None, "observed_at": at,
             "known_at": at, "evidence_ref": "declared-access"}
    original = opening()
    return {"schema": "tradinggym-paper-account-transfer/1", "request_id": f"paired-{ordinal}",
            "transfer_id": "cash-transfer", "owner_id": original["owner_id"], "asset": "USDT",
            "source": {"account_id": "case-1", "mandate_id": original["mandate_id"],
                       "expected_account_revision": source_revision or ordinal},
            "destination": {"account_id": "destination", "mandate_id": original["mandate_id"],
                            "expected_account_revision": destination_revision or ordinal},
            "as_of": at, "expires_at": (clock[0] + timedelta(minutes=5)).isoformat(),
            "max_fact_age_seconds": 60, "source_facts": dict(facts), "destination_facts": dict(facts),
            "operation": operation or {"type": "INITIATE", "amount": "100.000001", "fee": "0.000002"}}


def acknowledgement(clock, ordinal=2, outcome="SETTLED", **kwargs):
    value = transfer_request(clock, ordinal, **kwargs)
    value["operation"] = {"type": "ACKNOWLEDGE", "outcome": outcome, "acknowledgement": {
        "observed_at": value["as_of"], "known_at": value["as_of"],
        "evidence_ref": "declared-settlement", "amount": "100.000001"}}
    return value


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_pair_moves_principal_only_after_acknowledgement_and_never_duplicates(tmp_path, monkeypatch, outcome):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    request = transfer_request(clock)
    pending = paper_account_transfers.apply_paper_account_transfer(root, request)
    assert pending["source"]["revision"] == pending["destination"]["revision"] == 2
    assert balances(pending["source"])["USDT", "ASSET_AVAILABLE", ""] == 899999997
    assert balances(pending["source"])["USDT", "ASSET_IN_TRANSIT", "paper-treasury:cash-transfer"] == 100000001
    assert balances(pending["destination"]) == balances(destination)
    assert pending["destination"]["report"]["financial_head"] == destination["report"]["financial_head"]
    ack = acknowledgement(clock, outcome=outcome)
    result = paper_account_transfers.apply_paper_account_transfer(root, ack)
    assert result["source"]["revision"] == result["destination"]["revision"] == 3
    source_cash = balances(result["source"])["USDT", "ASSET_AVAILABLE", ""]
    destination_cash = balances(result["destination"])["USDT", "ASSET_AVAILABLE", ""]
    assert source_cash == (899999997 if outcome == "SETTLED" else 999999998)
    assert destination_cash == (110000001 if outcome == "SETTLED" else 10000000)
    assert source_cash + destination_cash == 1009999998
    assert balances(result["source"])["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert not result["source"]["pending_treasury_movements"]
    assert paper_account_transfers.apply_paper_account_transfer(root, ack) == result
    assert paper_account_transfers.apply_paper_account_transfer(root, request) == pending
    assert persistent_paper.read_paper_account(root, "case-1") == result["source"]
    assert persistent_paper.read_paper_account(root, "destination") == result["destination"]
    assert persistent_paper.initialize_paper_account(root, opening()) == source


def foreign_cash_accounts(tmp_path, monkeypatch, asset, exponent, *, settle=True):
    from gym.domain.accounting.cash_fx import CashFXPhase
    from gym.domain.instruments.quanta import AssetScaleSpec
    from gym.services import paper_financial_actions
    from tests.test_cash_fx_settlement import terms
    from tests.test_persistent_financial_actions import instruction

    # Admit FX before expanding the portfolio to two accounts. Standalone FX
    # with an existing peer requires portfolio-wide admission.
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch, paired=False)
    monkeypatch.setattr(paper_financial_actions, "now_utc", lambda: clock[0])
    clock[0] = START + timedelta(seconds=1)
    quote = terms(destination_scale=AssetScaleSpec(asset, exponent),
                  rate_numerator=120001 if exponent == 0 else 2, destination_fee_quanta=0,
                  quote_observed_at=START, quote_known_at=START,
                  quote_expires_at=START + timedelta(minutes=1),
                  send_at=clock[0], arrive_at=START + timedelta(seconds=2),
                  rights_expires_at=START + timedelta(minutes=1))
    def fx(kind, revision, key):
        request = instruction(clock[0], revision, kind, quote.body(), key, account_id="case-1")
        request.update(owner_id=opening()["owner_id"], mandate_id=opening()["mandate_id"])
        return paper_financial_actions.apply_paper_financial_action(root, request)
    source = fx(CashFXPhase.EXECUTE.value, 1, "foreign-execute")
    clock[0] = quote.arrive_at
    if settle:
        source = fx(CashFXPhase.SETTLE.value, 2, "foreign-settle")
    destination = initialize_destination(root, clock)
    return root, clock, source, destination, quote.destination_credit_quanta


@pytest.mark.parametrize("asset,exponent,outcome", [("TMN", 0, "SETTLED"), ("USD", 2, "RETURNED"),
                                                     ("IRR", 0, "SETTLED")])
def test_paired_foreign_cash_preserves_denomination_and_exact_retry(tmp_path, monkeypatch, asset, exponent, outcome):
    from decimal import Decimal

    from gym.domain.instruments.quanta import AssetScaleSpec
    from gym.services import paper_workspace
    from tests.test_coherent_portfolio_valuation import mark

    root, clock, source, destination, initial_cash = foreign_cash_accounts(tmp_path, monkeypatch, asset, exponent)
    scale = AssetScaleSpec(asset, exponent)
    principal, fee = initial_cash // 2, 1
    request = transfer_request(clock, 3, source_revision=3, destination_revision=1,
        operation={"type": "INITIATE", "amount": scale.encode(principal), "fee": scale.encode(fee)})
    request.update(schema="tradinggym-paper-account-transfer/2", asset=asset)
    pending = paper_account_transfers.apply_paper_account_transfer(root, request)
    row = pending["source"]["pending_treasury_movements"][0]
    assert (row["asset"], row["atomic_exponent"], row["amount_quanta"]) == (asset, exponent, principal)
    assert balances(pending["source"])[asset, "ASSET_AVAILABLE", ""] == initial_cash - principal - fee
    assert balances(pending["source"])[asset, "ASSET_IN_TRANSIT", "paper-treasury:cash-transfer"] == principal
    assert balances(pending["destination"]) == balances(destination)
    assert balances(pending["source"])["USDT", "ASSET_AVAILABLE", ""] == balances(source)["USDT", "ASSET_AVAILABLE", ""]
    assert pending["source"]["treasury"]["contract"] == source["treasury"]["contract"]
    monkeypatch.setattr(paper_workspace, "now_utc", lambda: clock[0])
    valuation_request = {"schema": "tradinggym-paper-workspace/2",
        "owner_id": opening()["owner_id"], "mandate_id": opening()["mandate_id"],
        "account_ids": ["case-1", "destination"], "history_limit": 1,
        "expected_states": {pending[side]["account_id"]: pending[side]["state_id"] for side in ("source", "destination")},
        "valuation": {"numeraire": "USDT", "at": clock[0].isoformat(), "max_age_seconds": 60,
                      "marks": [mark(asset, "1", "1", "1", "1", "1", clock[0])]}}
    view = paper_workspace.paper_workspace(root, valuation_request)
    assert Decimal(view["valuation"]["encumbered_marked"]) == Decimal(scale.encode(principal))
    assert all(row["pending_account_transfers"][0]["asset"] == asset for row in view["accounts"])
    ack = acknowledgement(clock, 4, outcome, source_revision=4, destination_revision=2)
    ack.update(schema=request["schema"], asset=asset)
    ack["operation"]["acknowledgement"]["amount"] = scale.encode(principal)
    result = paper_account_transfers.apply_paper_account_transfer(root, ack)
    sb, db = balances(result["source"]), balances(result["destination"])
    assert sb[asset, "ASSET_AVAILABLE", ""] == initial_cash - fee - (principal if outcome == "SETTLED" else 0)
    assert db.get((asset, "ASSET_AVAILABLE", ""), 0) == (principal if outcome == "SETTLED" else 0)
    assert sb[asset, "EXPENSE_TRANSFER", ""] == fee
    assert sb.get((asset, "ASSET_IN_TRANSIT", "paper-treasury:cash-transfer"), 0) == 0
    assert not result["source"]["pending_treasury_movements"]
    valuation_request["expected_states"] = {result[side]["account_id"]: result[side]["state_id"]
                                            for side in ("source", "destination")}
    valuation_request["valuation"]["at"] = clock[0].isoformat()
    final_valuation = paper_workspace.paper_workspace(root, valuation_request)["valuation"]
    assert Decimal(final_valuation["marked_nav"]) == Decimal(view["valuation"]["marked_nav"])
    assert final_valuation["encumbered_marked"] == "0"
    assert paper_account_transfers.apply_paper_account_transfer(root, request) == pending
    assert paper_account_transfers.apply_paper_account_transfer(root, ack) == result
    assert persistent_paper.read_paper_account(root, "case-1") == result["source"]
    assert persistent_paper.read_paper_account(root, "destination") == result["destination"]


def test_foreign_pair_rejects_invalid_funding_and_wrong_ack_before_registration(tmp_path, monkeypatch):
    from tests.test_paper_treasury_actions import records

    root, clock, _, _, cash = foreign_cash_accounts(tmp_path, monkeypatch, "TMN", 0)
    value = transfer_request(clock, 3, source_revision=3, destination_revision=1,
        operation={"type": "INITIATE", "amount": "100", "fee": "1"})
    value.update(schema="tradinggym-paper-account-transfer/2", asset="TMN")
    before = records(root)
    for bad in ({**value, "operation": {**value["operation"], "amount": str(cash)}},
                {**value, "operation": {**value["operation"], "fee": "0.1"}},
                {**value, "asset": "USD"}, {**value, "asset": "BTC"},
                {**value, "schema": "tradinggym-paper-account-transfer/1"}):
        with pytest.raises(ValueError):
            paper_account_transfers.apply_paper_account_transfer(root, bad)
        assert records(root) == before
    pending = paper_account_transfers.apply_paper_account_transfer(root, value)
    ack = acknowledgement(clock, 4, source_revision=4, destination_revision=2)
    ack.update(schema=value["schema"], asset="TMN")
    ack["operation"]["acknowledgement"]["amount"] = "100"
    before = records(root)
    for bad in ({**ack, "asset": "IRR"}, {**ack, "schema": "tradinggym-paper-account-transfer/1", "asset": "USDT"},
                {**ack, "operation": {**ack["operation"], "acknowledgement": {
                    **ack["operation"]["acknowledgement"], "amount": "99"}}}):
        with pytest.raises(ValueError):
            paper_account_transfers.apply_paper_account_transfer(root, bad)
        assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == pending["source"]
    result = paper_account_transfers.apply_paper_account_transfer(root, ack)
    assert balances(result["destination"])["TMN", "ASSET_AVAILABLE", ""] == 100
    # A legacy USDT pair after a foreign pair must preserve the new movement and old shape.
    later = transfer_request(clock, 5, source_revision=5, destination_revision=3)
    later["transfer_id"] = "legacy-after-foreign"
    moved = paper_account_transfers.apply_paper_account_transfer(root, later)
    rows = moved["source"]["treasury"]["movements"]
    assert rows[0] == result["source"]["treasury"]["movements"][0]
    assert "asset" not in rows[1] and "atomic_exponent" not in rows[1]
    later_ack = acknowledgement(clock, 6, source_revision=6, destination_revision=4)
    later_ack["transfer_id"] = later["transfer_id"]
    final = paper_account_transfers.apply_paper_account_transfer(root, later_ack)
    assert balances(final["destination"])["TMN", "ASSET_AVAILABLE", ""] == 100
    assert balances(final["destination"])["USDT", "ASSET_AVAILABLE", ""] == 110000001


def test_foreign_pair_rollback_on_second_leg_and_recovery(tmp_path, monkeypatch):
    from gym.services.experiment_registry import ExperimentRegistry

    root, clock, _, _, _ = foreign_cash_accounts(tmp_path, monkeypatch, "TMN", 0)
    request = transfer_request(clock, 3, source_revision=3, destination_revision=1,
        operation={"type": "INITIATE", "amount": "100", "fee": "1"})
    request.update(schema="tradinggym-paper-account-transfer/2", asset="TMN")
    pending = paper_account_transfers.apply_paper_account_transfer(root, request)
    ack = acknowledgement(clock, 4, source_revision=4, destination_revision=2)
    ack.update(schema=request["schema"], asset="TMN")
    ack["operation"]["acknowledgement"]["amount"] = "100"
    original = ExperimentRegistry.append
    def interrupt(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("record_type") == "ACCOUNT_STATE" and body["account_id"] == "destination":
            raise KeyboardInterrupt("injected foreign transfer interruption")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(ExperimentRegistry, "append", interrupt)
        with pytest.raises(KeyboardInterrupt, match="injected"):
            paper_account_transfers.apply_paper_account_transfer(root, ack)
    assert persistent_paper.read_paper_account(root, "case-1") == pending["source"]
    assert persistent_paper.read_paper_account(root, "destination") == pending["destination"]
    result = paper_account_transfers.apply_paper_account_transfer(root, ack)
    assert balances(result["destination"])["TMN", "ASSET_AVAILABLE", ""] == 100
    assert paper_account_transfers.apply_paper_account_transfer(root, ack) == result


@pytest.mark.parametrize("asset", ["USDT", "TMN"])
def test_pair_cannot_block_an_existing_fx_settlement(tmp_path, monkeypatch, asset):
    from tests.test_paper_treasury_actions import records

    root, clock, source, destination, _ = foreign_cash_accounts(tmp_path, monkeypatch, "TMN", 0, settle=False)
    request = transfer_request(clock, 3, source_revision=2, destination_revision=1)
    if asset == "TMN":
        request.update(schema="tradinggym-paper-account-transfer/2", asset=asset,
                       operation={"type": "INITIATE", "amount": "10", "fee": "1"})
    before = records(root)
    with pytest.raises(ValueError, match="settled native orders, FX"):
        paper_account_transfers.apply_paper_account_transfer(root, request)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination


def test_transfer_from_non_usdt_quote_to_different_quote_cannot_spend_reserve(tmp_path, monkeypatch):
    from tests.test_paper_instruments import denominated_account

    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "accounts"
    source = persistent_paper.initialize_paper_account(root, {**denominated_account("USD", 2),
        "treasury": {"minimum_buffer": "900", "liabilities": []}})
    destination = persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "destination",
        "initialization_id": "destination-opening", "opening_positions": []})
    value = transfer_request(clock, operation={"type": "INITIATE", "amount": "100", "fee": "0.01"})
    value.update(schema="tradinggym-paper-account-transfer/2", asset="USD")
    with pytest.raises(ValueError, match="cannot fund"):
        paper_account_transfers.apply_paper_account_transfer(root, value)
    assert persistent_paper.read_paper_account(root, "case-1") == source
    value["operation"]["amount"] = "99.99"
    pending = paper_account_transfers.apply_paper_account_transfer(root, value)
    assert balances(pending["source"]).get(("USD", "ASSET_AVAILABLE", ""), 0) == 0
    assert balances(pending["destination"]) == balances(destination)
    ack = acknowledgement(clock)
    ack.update(schema=value["schema"], asset="USD")
    ack["operation"]["acknowledgement"]["amount"] = "99.99"
    final = paper_account_transfers.apply_paper_account_transfer(root, ack)
    assert balances(final["source"])["USD", "RESERVATION_HOLD", "paper-treasury-reserve"] == 90000
    assert balances(final["destination"])["USD", "ASSET_AVAILABLE", ""] == 9999
    assert balances(final["destination"])["USDT", "ASSET_AVAILABLE", ""] == balances(destination)["USDT", "ASSET_AVAILABLE", ""]
    assert paper_account_transfers.apply_paper_account_transfer(root, ack) == final


def net_request(clock, ordinal=1, *, amount="100", reverse="99", fee="0.000002", reverse_fee="0.000003", **kwargs):
    value = transfer_request(clock, ordinal, **kwargs)
    value["schema"] = "tradinggym-paper-account-transfer/3"
    value["operation"] = {"type": "NET_SETTLE", "amount": amount, "fee": fee,
        "reverse_amount": reverse, "reverse_fee": reverse_fee,
        "agreement": {"evidence_ref": "declared-reciprocal-agreement", "observed_at": value["as_of"],
                      "known_at": value["as_of"], "expires_at": value["expires_at"]}}
    return value


@pytest.mark.parametrize("amount,reverse,source_cash,destination_cash", [
    ("100", "99", 998999998, 10999997),
    ("100", "101", 1000999998, 8999997),
    ("100", "100", 999999998, 9999997),
])
def test_atomic_reciprocal_netting_moves_only_net_principal_and_retains_both_fees(
        tmp_path, monkeypatch, amount, reverse, source_cash, destination_cash):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    request = net_request(clock, amount=amount, reverse=reverse)
    result = paper_account_transfers.apply_paper_account_transfer(root, request)
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb["USDT", "ASSET_AVAILABLE", ""] == source_cash
    assert db["USDT", "ASSET_AVAILABLE", ""] == destination_cash
    assert sb["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert db["USDT", "EXPENSE_TRANSFER", ""] == 3
    assert source_cash + destination_cash == 1009999995
    for side in ("source", "destination"):
        state = result[side]
        assert state["revision"] == 2
        assert not state["pending_treasury_movements"]
        assert state["report"]["status"] == "PAIRED_TRANSFER_NET_SETTLED"
        assert state["report"]["funded_authority"] is False
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
    assert paper_account_transfers.apply_paper_account_transfer(root, request) == result


def test_zero_net_and_zero_fees_leave_native_journal_unchanged(tmp_path, monkeypatch):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    request = net_request(clock, amount="10000", reverse="10000", fee="0", reverse_fee="0")
    result = paper_account_transfers.apply_paper_account_transfer(root, request)
    for side, prior in (("source", source), ("destination", destination)):
        assert balances(result[side]) == balances(prior)
        assert result[side]["report"]["financial_head"] == prior["report"]["financial_head"]
        assert result[side]["revision"] == 2
        assert result[side]["report"]["financial_account_updated"] is False


@pytest.mark.parametrize("asset,exponent", [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_netting_preserves_quote_reserve_and_other_denomination_cash(tmp_path, monkeypatch, asset, exponent):
    from gym.domain.instruments.quanta import AssetScaleSpec
    from tests.test_paper_instruments import denominated_account

    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "accounts"
    source = persistent_paper.initialize_paper_account(root, {**denominated_account(asset, exponent),
        "treasury": {"minimum_buffer": "900", "liabilities": []}})
    destination = persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "destination",
        "initialization_id": "destination-opening", "opening_positions": []})
    scale = AssetScaleSpec(asset, exponent)
    request = net_request(clock, amount="200", reverse="100", fee=scale.encode(1), reverse_fee="0")
    request["asset"] = asset
    with pytest.raises(ValueError, match="cannot fund"):
        paper_account_transfers.apply_paper_account_transfer(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == source
    request["operation"]["amount"] = scale.encode(scale.decode("200") - 1)
    result = paper_account_transfers.apply_paper_account_transfer(root, request)
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb.get((asset, "ASSET_AVAILABLE", ""), 0) == 0
    assert sb[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == scale.decode("900")
    assert sb[asset, "EXPENSE_TRANSFER", ""] == 1
    assert db[asset, "ASSET_AVAILABLE", ""] == scale.decode("100") - 1
    assert db["USDT", "ASSET_AVAILABLE", ""] == balances(destination)["USDT", "ASSET_AVAILABLE", ""]
    assert paper_account_transfers.apply_paper_account_transfer(root, request) == result


def separate_accounts(tmp_path, monkeypatch):
    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    roots = tmp_path / "source", tmp_path / "destination"
    source = persistent_paper.initialize_paper_account(roots[0], opening())
    destination = persistent_paper.initialize_paper_account(roots[1], {
        **opening(), "account_id": "destination", "initialization_id": "destination-opening",
        "opening_cash": "10", "opening_positions": []})
    return roots, clock, source, destination


def cross_request(clock, **kwargs):
    request = net_request(clock, **kwargs)
    request["schema"] = "tradinggym-paper-account-transfer/4"
    return request


@pytest.mark.parametrize("amount,reverse,source_cash,destination_cash", [
    ("100", "99", 998999998, 10999997),
    ("100", "101", 1000999998, 8999997),
    ("2", "0", 997999998, 11999997),
    ("100", "100", 999999998, 9999997),
])
def test_cross_journal_local_net_settlement_and_exact_retry(tmp_path, monkeypatch, amount, reverse,
                                                            source_cash, destination_cash):
    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    request = cross_request(clock, amount=amount, reverse=reverse)
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert result["schema"] == "tradinggym-paper-account-transfer-result/2"
    assert result["funded_authority"] is False
    assert result["source"]["report"]["settlement_scope"] == "ATOMIC_LOCAL_CROSS_JOURNAL_USDT_PAPER_ACCOUNTS"
    assert balances(result["source"])["USDT", "ASSET_AVAILABLE", ""] == source_cash
    assert balances(result["destination"])["USDT", "ASSET_AVAILABLE", ""] == destination_cash
    assert source_cash + destination_cash == 1009999995
    assert balances(result["source"])["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert balances(result["destination"])["USDT", "EXPENSE_TRANSFER", ""] == 3
    for side, root in zip(("source", "destination"), roots):
        state = result[side]
        assert state["revision"] == 2
        assert state["report"]["paired_transfer"]["external_settlement_verified"] is False
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
    clock[0] += timedelta(days=1)
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1]) == result


def test_cross_journal_second_leg_failure_rolls_back_both_journals(tmp_path, monkeypatch):
    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    request = cross_request(clock)
    original = paper_account_transfers._publish_side
    def interrupted(registry, batch, leg, previous):
        if leg["side"] == "destination":
            raise RuntimeError("interrupted second journal")
        return original(registry, batch, leg, previous)
    with monkeypatch.context() as patch:
        patch.setattr(paper_account_transfers, "_publish_side", interrupted)
        with pytest.raises(RuntimeError, match="interrupted second journal"):
            paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    for root, prior in zip(roots, (source, destination)):
        assert persistent_paper.read_paper_account(root, prior["account_id"]) == prior
        with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
            assert not paper_account_transfers.find_batches(registry, "request_id", request["request_id"])
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert result["source"]["revision"] == result["destination"]["revision"] == 2


def test_cross_journal_retry_refuses_missing_counterpart_after_independent_restore(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    roots, clock, _, destination = separate_accounts(tmp_path, monkeypatch)
    backup = tmp_path / "backup.sqlite3"
    with closing(sqlite3.connect(roots[1] / "experiments.sqlite3")) as live, closing(sqlite3.connect(backup)) as saved:
        live.backup(saved)
    request = cross_request(clock)
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    with closing(sqlite3.connect(backup)) as saved, closing(sqlite3.connect(roots[1] / "experiments.sqlite3")) as live:
        saved.backup(live)
    with pytest.raises(ValueError, match="counterpart"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert persistent_paper.read_paper_account(roots[0], "case-1") == result["source"]
    assert persistent_paper.read_paper_account(roots[1], "destination") == destination


def test_cross_journal_rejects_missing_explicit_root_and_same_file(tmp_path, monkeypatch):
    roots, clock, source, _ = separate_accounts(tmp_path, monkeypatch)
    request = cross_request(clock)
    with pytest.raises(ValueError, match="destination root"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request)
    with pytest.raises(ValueError, match="distinct"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[0])
    with pytest.raises(ValueError, match="schema"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], net_request(clock), destination_root=roots[1])
    assert persistent_paper.read_paper_account(roots[0], "case-1") == source


def test_cross_journal_process_death_before_commit_recovers_both(tmp_path, monkeypatch):
    import json
    import subprocess
    import sys

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    request = cross_request(clock)
    path = tmp_path / "cross-request.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    # Terminate without running a Python rollback or closing either journal.
    script = """
import json, os, sys
from pathlib import Path
from gym.domain.market_models import instant
from gym.services import experiment_registry, paper_account_transfers as transfers
request = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
transfers.now_utc = experiment_registry.now_utc = lambda: instant(request['as_of'])
original = transfers._publish_side
def interrupted(registry, batch, leg, previous):
    state = original(registry, batch, leg, previous)
    if leg['side'] == 'source':
        os._exit(73)
    return state
transfers._publish_side = interrupted
transfers.apply_paper_account_transfer(sys.argv[1], request, destination_root=sys.argv[2])
"""
    process = subprocess.run([sys.executable, "-c", script, str(roots[0]), str(roots[1]), str(path)],
                             capture_output=True, timeout=30, check=False)
    assert process.returncode == 73, process.stderr.decode()
    for root, prior in zip(roots, (source, destination)):
        assert persistent_paper.read_paper_account(root, prior["account_id"]) == prior
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert result["counterpart_native_histories_verified"] is True
    assert result["source"]["revision"] == result["destination"]["revision"] == 2


@pytest.mark.parametrize("asset,exponent", [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_cross_journal_protects_native_reserves_in_each_currency(tmp_path, monkeypatch, asset, exponent):
    from gym.domain.instruments.quanta import AssetScaleSpec
    from tests.test_paper_instruments import denominated_account

    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    roots = tmp_path / "source", tmp_path / "destination"
    source = persistent_paper.initialize_paper_account(roots[0], {**denominated_account(asset, exponent),
        "treasury": {"minimum_buffer": "900", "liabilities": []}})
    destination = persistent_paper.initialize_paper_account(roots[1], {**opening(), "account_id": "destination",
        "initialization_id": "destination-opening", "opening_positions": []})
    scale = AssetScaleSpec(asset, exponent)
    request = cross_request(clock, amount="200", reverse="100", fee=scale.encode(1), reverse_fee="0")
    request["asset"] = asset
    with pytest.raises(ValueError, match="cannot fund"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert persistent_paper.read_paper_account(roots[0], "case-1") == source
    assert persistent_paper.read_paper_account(roots[1], "destination") == destination
    request["operation"]["amount"] = scale.encode(scale.decode("200") - 1)
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb.get((asset, "ASSET_AVAILABLE", ""), 0) == 0
    assert sb[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == scale.decode("900")
    assert sb[asset, "EXPENSE_TRANSFER", ""] == 1
    assert db[asset, "ASSET_AVAILABLE", ""] == scale.decode("100") - 1
    assert db["USDT", "ASSET_AVAILABLE", ""] == balances(destination)["USDT", "ASSET_AVAILABLE", ""]


def test_cross_journal_paged_history_is_scoped_to_its_own_database(tmp_path, monkeypatch):
    from gym.services.paper_history_storage import (
        inspect_paper_history_storage,
        migrate_paper_history,
    )

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    for root, prior in zip(roots, (source, destination)):
        migrate_paper_history(root, {"schema": "tradinggym-paper-history-migration/1", "request_id": "paged",
            "account_id": prior["account_id"], "owner_id": prior["owner_id"], "mandate_id": prior["mandate_id"],
            "expected_account_revision": 1})
    request = cross_request(clock)
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    for side, root in zip(("source", "destination"), roots):
        account = result[side]
        storage = inspect_paper_history_storage(root, account["account_id"])
        assert storage["paged_revisions"] == 1
        assert account["report"]["financial_journal"]["format"] == "SQLITE3_PAGESET_V1"
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1]) == result


def test_cross_journal_cli_explicit_destination(tmp_path, monkeypatch, capsys):
    import json

    from gym.cli import main
    from tests.test_workbench_cli import write

    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    value = cross_request(clock)
    args = ["workbench", "paper-account-transfer", str(roots[0]), write(tmp_path / "transfer.json", value),
            "--destination-root", str(roots[1])]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["counterpart_native_histories_verified"] is True
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result


def pending_reciprocal_accounts(tmp_path, monkeypatch, *, cross=False, amount="3", reverse="2"):
    from gym.services import paper_treasury_actions
    from tests.test_paper_treasury_actions import operation

    if cross:
        roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    else:
        root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
        roots = (root, root)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    pending = {}
    for ordinal, side, account_id, peer, principal, fee, root in (
        (1, "source", "case-1", "destination", amount, "0.000002", roots[0]),
        (2, "destination", "destination", "case-1", reverse, "0.000003", roots[1]),
    ):
        value = operation(clock, ordinal, {"type": "TRANSFER_INITIATE", "movement_id": "pending-" + side,
            "amount": principal, "fee": fee, "destination_ref": peer}, revision=1)
        value["account_id"] = account_id
        pending[side] = paper_treasury_actions.apply_paper_treasury_action(root, value)
    request = net_request(clock, 3, amount=amount, reverse=reverse, source_revision=2, destination_revision=2)
    request.update(schema="tradinggym-paper-account-transfer/5", journal_scope="CROSS_JOURNAL" if cross else "SAME_JOURNAL")
    request["operation"].update(type="NET_PENDING", source_movement_id="pending-source", destination_movement_id="pending-destination")
    return roots, clock, pending, request


@pytest.mark.parametrize("cross", [False, True])
@pytest.mark.parametrize("amount,reverse", [("3", "2"), ("2", "3"), ("2", "2")])
def test_pending_reciprocal_netting_drains_original_transit_without_second_fee(tmp_path, monkeypatch, cross, amount, reverse):
    roots, clock, pending, request = pending_reciprocal_accounts(tmp_path, monkeypatch, cross=cross, amount=amount, reverse=reverse)
    kwargs = {"destination_root": roots[1]} if cross else {}
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, **kwargs)
    for side, root, incoming, fee in (("source", roots[0], int(reverse), 2), ("destination", roots[1], int(amount), 3)):
        state = result[side]
        native = balances(state)
        assert state["revision"] == 3 and not state["pending_treasury_movements"]
        assert native.get(("USDT", "ASSET_IN_TRANSIT", "paper-treasury:pending-" + side), 0) == 0
        assert native["USDT", "EXPENSE_TRANSFER", ""] == fee
        assert native["USDT", "ASSET_AVAILABLE", ""] == balances(pending[side])["USDT", "ASSET_AVAILABLE", ""] + incoming * 10**6
        assert state["treasury"]["movements"][0]["status"] == "SETTLED"
        assert state["report"]["paired_transfer"]["participant_fee_quanta"] == 0
        assert state["report"]["paired_transfer"]["previously_charged_fee_quanta"] == fee
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
    assert sum(balances(result[side])["USDT", "ASSET_AVAILABLE", ""] for side in ("source", "destination")) == 1009999995
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, **kwargs) == result


@pytest.mark.parametrize("key,value", [("source_movement_id", "wrong-movement"), ("amount", "4"), ("reverse_fee", "0"),
                                        ("destination_movement_id", "pending-source")])
def test_pending_netting_rejects_mismatched_native_obligations(tmp_path, monkeypatch, key, value):
    roots, _, pending, request = pending_reciprocal_accounts(tmp_path, monkeypatch)
    request["operation"][key] = value
    with pytest.raises(ValueError, match="pending reciprocal"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request)
    for side, root in zip(("source", "destination"), roots):
        assert persistent_paper.read_paper_account(root, pending[side]["account_id"]) == pending[side]


@pytest.mark.parametrize("asset,exponent", [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_pending_cross_journal_netting_preserves_quote_reserve_and_later_history(tmp_path, monkeypatch, asset, exponent):
    from gym.domain.instruments.quanta import AssetScaleSpec
    from gym.services import paper_treasury_actions
    from tests.test_paper_instruments import denominated_account
    from tests.test_paper_treasury_actions import operation

    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry, paper_treasury_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    roots = tmp_path / "source", tmp_path / "destination"
    scale = AssetScaleSpec(asset, exponent)
    opening_source = {**denominated_account(asset, exponent), "treasury": {"minimum_buffer": "900", "liabilities": []}}
    opening_destination = {**denominated_account(asset, exponent), "account_id": "destination",
        "initialization_id": "destination-opening", "opening_positions": [], "opening_cash": "10"}
    for root, value in zip(roots, (opening_source, opening_destination)):
        persistent_paper.initialize_paper_account(root, value)
    for ordinal, side, account_id, peer, principal, root in (
        (1, "source", "case-1", "destination", "3", roots[0]),
        (2, "destination", "destination", "case-1", "2", roots[1]),
    ):
        value = operation(clock, ordinal, {"type": "TRANSFER_INITIATE", "movement_id": "pending-" + side,
            "amount": principal, "fee": scale.encode(1), "destination_ref": peer}, revision=1)
        value.update(schema="tradinggym-paper-treasury-action/2", quote_asset=asset, account_id=account_id)
        paper_treasury_actions.apply_paper_treasury_action(root, value)
    request = net_request(clock, 3, amount="3", reverse="2", fee=scale.encode(1), reverse_fee=scale.encode(1),
                          source_revision=2, destination_revision=2)
    request.update(schema="tradinggym-paper-account-transfer/5", asset=asset, journal_scope="CROSS_JOURNAL")
    request["operation"].update(type="NET_PENDING", source_movement_id="pending-source", destination_movement_id="pending-destination")
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == scale.decode("900")
    assert sb[asset, "ASSET_AVAILABLE", ""] == scale.decode("99") - 1
    assert db[asset, "ASSET_AVAILABLE", ""] == scale.decode("11") - 1
    assert sb[asset, "EXPENSE_TRANSFER", ""] == db[asset, "EXPENSE_TRANSFER", ""] == 1
    later = operation(clock, 4, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "899", "liabilities": []},
                                 "reason_ref": "later-reserve-review"}, revision=3)
    later.update(schema="tradinggym-paper-treasury-action/2", quote_asset=asset)
    with pytest.raises(ValueError, match="original journal and account"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], later)
    assert persistent_paper.read_paper_account(roots[0], "case-1") == result["source"]
    assert persistent_paper.read_paper_account(roots[1], "destination") == result["destination"]
    # Reciprocal movement preparation remains supported until a coordinated
    # replacement exists. Use this valid subsequent revision to exercise retry.
    prepare = operation(clock, 5, {"type": "TRANSFER_INITIATE", "movement_id": "later-movement",
        "amount": "1", "fee": scale.encode(1), "destination_ref": "destination"}, revision=3)
    prepare.update(schema="tradinggym-paper-treasury-action/2", quote_asset=asset)
    state = paper_treasury_actions.apply_paper_treasury_action(roots[0], prepare)
    assert state["revision"] == 4
    assert balances(state)[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == scale.decode("900")
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1]) == result
    assert persistent_paper.read_paper_account(roots[0], "case-1") == state


def pending_batch_accounts(tmp_path, monkeypatch, *, cross=False, reverse="2"):
    from decimal import Decimal

    from gym.services import paper_treasury_actions
    from tests.test_paper_treasury_actions import operation

    roots, clock, _, request = pending_reciprocal_accounts(tmp_path, monkeypatch, cross=cross, reverse=reverse)
    for ordinal, side, account_id, peer, principal, fee, root in (
        (3, "source", "case-1", "destination", "1", "0.000004", roots[0]),
        (4, "destination", "destination", "case-1", "0.5", "0.000005", roots[1]),
    ):
        value = operation(clock, ordinal, {"type": "TRANSFER_INITIATE", "movement_id": "extra-" + side,
            "amount": principal, "fee": fee, "destination_ref": peer}, revision=2)
        value["account_id"] = account_id
        paper_treasury_actions.apply_paper_treasury_action(root, value)
    request = net_request(clock, 5, amount="4", reverse=str(Decimal(reverse) + Decimal("0.5")),
                          source_revision=3, destination_revision=3)
    request.update(schema="tradinggym-paper-account-transfer/6", journal_scope="CROSS_JOURNAL" if cross else "SAME_JOURNAL")
    request["operation"].update(type="NET_PENDING", fee="0.000006", reverse_fee="0.000008",
        source_movement_ids=["pending-source", "extra-source"],
        destination_movement_ids=["pending-destination", "extra-destination"])
    return roots, request


@pytest.mark.parametrize("cross", [False, True])
@pytest.mark.parametrize("reverse,incoming_quanta", [("2", 2500000), ("3.5", 4000000), ("5", 5500000)])
def test_pending_batch_settlement_preserves_all_original_fees_and_exact_retry(tmp_path, monkeypatch, cross, reverse, incoming_quanta):
    roots, request = pending_batch_accounts(tmp_path, monkeypatch, cross=cross, reverse=reverse)
    before = {side: persistent_paper.read_paper_account(root, request[side]["account_id"])
              for side, root in zip(("source", "destination"), roots)}
    kwargs = {"destination_root": roots[1]} if cross else {}
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, **kwargs)
    for side, root, incoming, fee in (("source", roots[0], incoming_quanta, 6),
                                      ("destination", roots[1], 4000000, 8)):
        state = result[side]
        native = balances(state)
        assert state["revision"] == 4 and not state["pending_treasury_movements"]
        assert all(m["status"] == "SETTLED" for m in state["treasury"]["movements"])
        assert not any(key[1] == "ASSET_IN_TRANSIT" and amount for key, amount in native.items())
        assert native["USDT", "EXPENSE_TRANSFER", ""] == fee
        assert native["USDT", "ASSET_AVAILABLE", ""] == balances(before[side])["USDT", "ASSET_AVAILABLE", ""] + incoming
        assert state["report"]["paired_transfer"]["participant_fee_quanta"] == 0
        assert state["report"]["paired_transfer"]["previously_charged_fee_quanta"] == fee
        assert state["report"]["paired_transfer"]["pending_movement_ids"] == request["operation"][side + "_movement_ids"]
        assert state["report"]["financial_head"]["seq"] == before[side]["report"]["financial_head"]["seq"] + 1
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
    assert sum(balances(result[side])["USDT", "ASSET_AVAILABLE", ""] for side in ("source", "destination")) == 1009999986
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, **kwargs) == result


@pytest.mark.parametrize("key,value", [
    ("source_movement_ids", ["pending-source", "pending-source"]),
    ("source_movement_ids", ["pending-source"]),
    ("destination_movement_ids", ["pending-destination", "foreign"]),
    ("amount", "5"), ("reverse_fee", "0"),
])
def test_pending_batch_rejects_mismatched_selection_without_any_effect(tmp_path, monkeypatch, key, value):
    roots, request = pending_batch_accounts(tmp_path, monkeypatch)
    before = {side: persistent_paper.read_paper_account(root, request[side]["account_id"])
              for side, root in zip(("source", "destination"), roots)}
    request["operation"][key] = value
    with pytest.raises(ValueError, match="pending reciprocal"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request)
    for side, root in zip(("source", "destination"), roots):
        assert persistent_paper.read_paper_account(root, request[side]["account_id"]) == before[side]


@pytest.mark.parametrize("asset,exponent", [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_pending_batch_settles_unequal_movement_counts_without_touching_reserves(tmp_path, monkeypatch, asset, exponent):
    from gym.domain.instruments.quanta import AssetScaleSpec
    from gym.services import paper_treasury_actions
    from tests.test_paper_instruments import denominated_account
    from tests.test_paper_treasury_actions import operation

    clock = [START]
    for module in (persistent_paper, paper_account_transfers, experiment_registry, paper_treasury_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    roots = tmp_path / "source", tmp_path / "destination"
    scale = AssetScaleSpec(asset, exponent)
    source = {**denominated_account(asset, exponent), "treasury": {"minimum_buffer": "900", "liabilities": []}}
    destination = {**denominated_account(asset, exponent), "account_id": "destination", "initialization_id": "destination-opening",
                   "opening_positions": [], "opening_cash": "10"}
    for root, value in zip(roots, (source, destination)):
        persistent_paper.initialize_paper_account(root, value)
    for ordinal, root, account_id, peer, principal, revision in (
        (1, roots[0], "case-1", "destination", "2", 1),
        (2, roots[0], "case-1", "destination", "3", 2),
        (3, roots[1], "destination", "case-1", "4", 1),
    ):
        value = operation(clock, ordinal, {"type": "TRANSFER_INITIATE", "movement_id": f"movement-{ordinal}",
            "amount": principal, "fee": scale.encode(1), "destination_ref": peer}, revision=revision)
        value.update(schema="tradinggym-paper-treasury-action/2", account_id=account_id, quote_asset=asset)
        paper_treasury_actions.apply_paper_treasury_action(root, value)
    request = net_request(clock, 4, amount="5", reverse="4", fee=scale.encode(2), reverse_fee=scale.encode(1),
                          source_revision=3, destination_revision=2)
    request.update(schema="tradinggym-paper-account-transfer/6", journal_scope="CROSS_JOURNAL", asset=asset)
    request["operation"].update(type="NET_PENDING", source_movement_ids=["movement-1", "movement-2"],
                                 destination_movement_ids=["movement-3"])
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == scale.decode("900")
    assert sb[asset, "ASSET_AVAILABLE", ""] == scale.decode("99") - 2
    assert db[asset, "ASSET_AVAILABLE", ""] == scale.decode("11") - 1
    assert sb[asset, "EXPENSE_TRANSFER", ""] == 2 and db[asset, "EXPENSE_TRANSFER", ""] == 1
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1]) == result


def test_pending_batch_rolls_back_both_journals_before_exact_retry(tmp_path, monkeypatch):
    roots, request = pending_batch_accounts(tmp_path, monkeypatch, cross=True)
    before = {side: persistent_paper.read_paper_account(root, request[side]["account_id"])
              for side, root in zip(("source", "destination"), roots)}
    original = paper_account_transfers._publish_side
    def interrupted(registry, batch, leg, previous):
        if leg["side"] == "destination":
            raise RuntimeError("batch interrupted")
        return original(registry, batch, leg, previous)
    with monkeypatch.context() as patch:
        patch.setattr(paper_account_transfers, "_publish_side", interrupted)
        with pytest.raises(RuntimeError, match="batch interrupted"):
            paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    for side, root in zip(("source", "destination"), roots):
        assert persistent_paper.read_paper_account(root, request[side]["account_id"]) == before[side]
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    assert all(not result[side]["pending_treasury_movements"] for side in ("source", "destination"))


def _journal_mode(path):
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(path / "experiments.sqlite3")) as connection:
        return connection.execute("PRAGMA journal_mode").fetchone()[0]


def test_cross_journal_success_restores_both_original_wal_modes(tmp_path, monkeypatch):
    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    assert [_journal_mode(root) for root in roots] == ["wal", "wal"]

    paper_account_transfers.apply_paper_account_transfer(
        roots[0], cross_request(clock), destination_root=roots[1]
    )

    assert [_journal_mode(root) for root in roots] == ["wal", "wal"]


def test_cross_journal_rollback_restores_both_original_wal_modes(tmp_path, monkeypatch):
    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    original = paper_account_transfers._publish_side

    def fail_second_side(registry, batch, leg, previous):
        if leg["side"] == "destination":
            raise RuntimeError("injected second-side failure")
        return original(registry, batch, leg, previous)

    with monkeypatch.context() as patch:
        patch.setattr(paper_account_transfers, "_publish_side", fail_second_side)
        with pytest.raises(RuntimeError, match="injected second-side failure"):
            paper_account_transfers.apply_paper_account_transfer(
                roots[0], cross_request(clock), destination_root=roots[1]
            )

    assert [_journal_mode(root) for root in roots] == ["wal", "wal"]

def test_cross_journal_success_restores_each_original_journal_mode(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    with closing(sqlite3.connect(roots[1] / "experiments.sqlite3")) as connection:
        assert connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
    assert [_journal_mode(root) for root in roots] == ["wal", "delete"]

    paper_account_transfers.apply_paper_account_transfer(
        roots[0], cross_request(clock), destination_root=roots[1]
    )

    assert [_journal_mode(root) for root in roots] == ["wal", "delete"]


@pytest.mark.parametrize("kind", ["INITIATE", "NET_SETTLE"])
def test_new_pair_cannot_omit_third_same_journal_member(tmp_path, monkeypatch, kind):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    third = persistent_paper.initialize_paper_account(root, {
        **opening(), "account_id": "third", "initialization_id": "third-opening", "opening_positions": []})
    request = transfer_request(clock) if kind == "INITIATE" else net_request(clock)
    with pytest.raises(ValueError, match="every initialized account"):
        paper_account_transfers.apply_paper_account_transfer(root, request)
    for state in (source, destination, third):
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
    with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
        assert not paper_account_transfers.find_batches(registry, "request_id", request["request_id"])


@pytest.mark.parametrize("journal_index", [0, 1])
def test_new_cross_journal_pair_cannot_omit_local_member(tmp_path, monkeypatch, journal_index):
    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    third = persistent_paper.initialize_paper_account(roots[journal_index], {
        **opening(), "account_id": "third", "initialization_id": "third-opening", "opening_positions": []})
    request = cross_request(clock)
    with pytest.raises(ValueError, match="every initialized account"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=roots[1])
    for root, state in zip(roots, (source, destination), strict=True):
        assert persistent_paper.read_paper_account(root, state["account_id"]) == state
        with experiment_registry.ExperimentRegistry(root, store="demo") as registry:
            assert not paper_account_transfers.find_batches(registry, "request_id", request["request_id"])
    assert persistent_paper.read_paper_account(roots[journal_index], "third") == third


def test_new_cross_journal_pair_cannot_substitute_previously_recorded_peer(tmp_path, monkeypatch):
    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    original = cross_request(clock)
    first = paper_account_transfers.apply_paper_account_transfer(roots[0], original, destination_root=roots[1])
    third_root = tmp_path / "third"
    third = persistent_paper.initialize_paper_account(third_root, {
        **opening(), "account_id": "third", "initialization_id": "third-opening", "opening_positions": []})
    request = cross_request(clock, ordinal=2, source_revision=2, destination_revision=1, amount="2", reverse="0")
    request["transfer_id"] = "new-transfer"
    request["destination"]["account_id"] = "third"
    with pytest.raises(ValueError, match="original journal and account"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], request, destination_root=third_root)
    assert persistent_paper.read_paper_account(roots[0], "case-1") == first["source"]
    assert persistent_paper.read_paper_account(roots[1], "destination") == first["destination"]
    assert persistent_paper.read_paper_account(third_root, "third") == third
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], original, destination_root=roots[1]) == first


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_existing_paired_acknowledgement_and_retry_survive_scope_expansion(tmp_path, monkeypatch, outcome):
    root, clock, _, _ = setup_accounts(tmp_path, monkeypatch)
    start = transfer_request(clock)
    pending = paper_account_transfers.apply_paper_account_transfer(root, start)
    third = persistent_paper.initialize_paper_account(root, {
        **opening(), "account_id": "third", "initialization_id": "third-opening", "opening_positions": []})
    assert paper_account_transfers.apply_paper_account_transfer(root, start) == pending
    close = acknowledgement(clock, outcome=outcome)
    final = paper_account_transfers.apply_paper_account_transfer(root, close)
    assert final["source"]["revision"] == final["destination"]["revision"] == 3
    assert not final["source"]["pending_treasury_movements"]
    assert paper_account_transfers.apply_paper_account_transfer(root, close) == final
    assert persistent_paper.read_paper_account(root, "third") == third
