"""Current treasury contracts remain separate from immutable opening declarations."""

import copy

import pytest

from gym.domain.persistent_paper_treasury import (
    initial_state,
    reserved_quanta,
    treasury_state,
    validate_projection,
    validate_state,
)
from gym.domain.strategy import digest
from gym.services import persistent_paper as accounts
from tests.support import START
from tests.test_persistent_paper import opening


def test_legacy_state_and_public_ownership_survive_upgrade(tmp_path, monkeypatch):
    value = opening()
    assert treasury_state({"opening_declaration": value}) == initial_state(value)
    monkeypatch.setattr(accounts, "now_utc", lambda: START)
    actual = accounts.initialize_paper_account(tmp_path, value)
    assert actual["owner_id"] == "declared-owner"
    assert actual["mandate_id"] == "research-mandate"
    assert actual["treasury"]["contract"] == {"minimum_buffer": "0", "liabilities": []}
    assert actual["pending_treasury_movements"] == []
    assert accounts.read_paper_account(tmp_path, "case-1") == actual


def state():
    value = initial_state(opening())
    value["contract"] = {"minimum_buffer": "100.000001", "liabilities": [
        {"liability_id": "rent", "amount": "200.000001", "due_at": START.isoformat(),
         "priority": 1, "evidence_ref": "declaration"}]}
    value["movements"] = [{"movement_id": "payment-1", "kind": "PAYMENT", "liability_id": "rent",
        "amount_quanta": 100000000, "fee_quanta": 12345, "destination_ref": "creditor-declaration",
        "initiated_at": START.isoformat(), "status": "IN_TRANSIT", "acknowledgement": None}]
    return value


def test_reserve_excludes_only_pending_liability_principal_and_checks_transit():
    value = state()
    validate_state(value)
    assert reserved_quanta(value) == 200000002
    balances = [{"asset": "USDT", "class": "ASSET_IN_TRANSIT", "sub_key": "paper-treasury:payment-1", "quanta": "100000000"}]
    validate_projection(value, balances)
    with pytest.raises(ValueError, match="canonical in-transit"):
        validate_projection(value, [{**balances[0], "quanta": "99999999"}])
    with pytest.raises(ValueError, match="canonical in-transit"):
        validate_projection(value, [])
    transfer = copy.deepcopy(value["movements"][0])
    transfer.update(movement_id="transfer-1", kind="TRANSFER", liability_id=None)
    value["movements"].append(transfer)
    assert reserved_quanta(value) == 200000002


@pytest.mark.parametrize("mutation", [
    lambda x: x["movements"].append(copy.deepcopy(x["movements"][0])),
    lambda x: x["movements"][0].update(amount_quanta=200000002),
    lambda x: x["movements"][0].update(status="SETTLED"),
    lambda x: x["movements"][0].update(fee_quanta=-1),
    lambda x: x["movements"][0].update(kind="UNKNOWN"),
    lambda x: x["movements"][0].update(kind="TRANSFER"),
])
def test_state_rejects_duplicate_unbacked_or_unacknowledged_movements(mutation):
    value = state()
    mutation(value)
    with pytest.raises(ValueError):
        validate_state(value)


def test_treasury_state_digest_is_verified_independently_of_opening():
    value = state()
    record = {"opening_declaration": opening(), "treasury_state": value, "treasury_state_sha256": digest(value)}
    assert treasury_state(record) == value
    record["treasury_state"]["contract"]["minimum_buffer"] = "99"
    with pytest.raises(ValueError, match="identity"):
        treasury_state(record)


def test_changed_contract_requires_a_registered_account_transition(tmp_path, monkeypatch):
    from gym.services.experiment_registry import ExperimentRegistry

    monkeypatch.setattr(accounts, "now_utc", lambda: START)
    accounts.initialize_paper_account(tmp_path, opening())
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        previous = accounts._history(registry, "case-1")[-1]
        changed = initial_state(opening())
        changed["contract"]["minimum_buffer"] = "1"
        registry.conn.execute("BEGIN IMMEDIATE")
        accounts._append_state(registry, previous["id"], opening(), previous, previous["report"],
            previous["financial_journal_snapshot"], "unregistered-change", decision_as_of=START.isoformat(),
            current_treasury=changed)
        registry.conn.commit()
    with pytest.raises(ValueError, match="without its registered"):
        accounts.read_paper_account(tmp_path, "case-1")


def test_foreign_transit_requires_exact_explicit_denomination():
    from gym.domain.persistent_paper_treasury import MULTICURRENCY_SCHEMA

    value = state()
    value['schema'] = MULTICURRENCY_SCHEMA
    value['movements'][0].update(kind='TRANSFER', liability_id=None, asset='TMN',
                                atomic_exponent=0, amount_quanta=12345)
    validate_state(value)
    balance = {'asset': 'TMN', 'atomic_exponent': 0, 'class': 'ASSET_IN_TRANSIT',
               'sub_key': 'paper-treasury:payment-1', 'quanta': '12345'}
    validate_projection(value, [balance])
    for wrong in ({k: v for k, v in balance.items() if k != 'atomic_exponent'},
                  {**balance, 'atomic_exponent': 6}, {**balance, 'asset': 'IRR'}):
        with pytest.raises(ValueError, match='canonical in-transit'):
            validate_projection(value, [wrong])
