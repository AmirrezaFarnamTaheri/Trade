"""Independent integer expectations for reserve and separately acknowledged cash legs."""

import copy
from datetime import timedelta

import pytest

from gym.domain.paper_treasury_actions import (
    SCHEMA,
    validate_consumption,
    validate_request,
)
from gym.domain.paper_treasury_transition import plan_treasury_transition
from gym.domain.persistent_paper_treasury import initial_state, reserved_quanta
from gym.domain.strategy import digest
from tests.support import START
from tests.test_persistent_paper import opening
from tests.test_persistent_paper_treasury import treasury


def request(operation=None):
    return {"schema": SCHEMA, "request_id": "treasury-1", "owner_id": "declared-owner",
        "mandate_id": "research-mandate", "account_id": "case-1", "expected_account_revision": 1,
        "as_of": START.isoformat(), "expires_at": (START + timedelta(minutes=5)).isoformat(),
        "max_fact_age_seconds": 60,
        "facts": {"status": "ACTIVE", "access_expires_at": None, "observed_at": START.isoformat(),
                  "known_at": START.isoformat(), "evidence_ref": "declared-cash-access"},
        "operation": operation or {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "declared-budget"}}


def record(current=None):
    current = current or initial_state({**opening(), "treasury": treasury()})
    return {"opening_declaration": opening(), "treasury_state": current, "treasury_state_sha256": digest(current),
        "report": {"account": {"balances": [{"asset": "USDT", "class": "ASSET_AVAILABLE", "quanta": "700000000"}]}}}


def initiation(kind="PAYMENT_INITIATE"):
    value = {"type": kind, "movement_id": "cash-leg-1", "amount": "100.000001", "fee": "0.000002",
             "destination_ref": "declared-creditor"}
    if kind == "PAYMENT_INITIATE":
        value["liability_id"] = "due-1"
    return value


def acknowledge(kind="PAYMENT_ACKNOWLEDGE", outcome="SETTLED"):
    return {"type": kind, "movement_id": "cash-leg-1", "outcome": outcome,
        "acknowledgement": {"observed_at": START.isoformat(), "known_at": START.isoformat(),
                            "evidence_ref": "declared-settlement", "amount": "100.000001"}}


def deltas(steps):
    result = {}
    for step in steps:
        for posting in step.postings:
            key = posting.account.account_class.value, posting.account.sub_key
            result[key] = result.get(key, 0) + posting.delta_quanta
    return result


def test_payment_keeps_principal_unsettled_until_ack_and_retains_fee_on_return():
    current, steps = plan_treasury_transition(record(), request(initiation()))
    assert reserved_quanta(current) == 199999999
    assert deltas(steps) == {("RESERVATION_HOLD", "paper-treasury-reserve"): -100000001,
        ("ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"): 100000001,
        ("ASSET_AVAILABLE", ""): -2, ("EXPENSE_TRANSFER", ""): 2}
    settled, settlement = plan_treasury_transition(record(current), request(acknowledge()))
    assert reserved_quanta(settled) == 199999999
    assert settled["contract"]["liabilities"][0]["amount"] == "99.999999"
    assert deltas(settlement) == {("ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"): -100000001,
                                  ("EQUITY_EXTERNAL_FLOW", ""): 100000001}
    returned, returning = plan_treasury_transition(record(current), request(acknowledge(outcome="RETURNED")))
    assert reserved_quanta(returned) == 300000000
    assert deltas(returning) == {("ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"): -100000001,
        ("ASSET_AVAILABLE", ""): 0, ("RESERVATION_HOLD", "paper-treasury-reserve"): 100000001}
    assert returned["movements"][0]["fee_quanta"] == 2
    assert returning[0].acknowledged and not returning[1].acknowledged


def test_transfer_does_not_spend_or_discharge_declared_liabilities():
    current, steps = plan_treasury_transition(record(), request(initiation("TRANSFER_INITIATE")))
    assert reserved_quanta(current) == 300000000
    assert deltas(steps)[("ASSET_AVAILABLE", "")] == -100000003
    settled, _ = plan_treasury_transition(record(current), request(acknowledge("TRANSFER_ACKNOWLEDGE")))
    assert settled["contract"] == treasury()


@pytest.mark.parametrize("mutation", [
    lambda x: x.update(expected_account_revision=True),
    lambda x: x.update(expires_at=x["as_of"]),
    lambda x: x["facts"].update(known_at=(START + timedelta(seconds=1)).isoformat()),
    lambda x: x["facts"].update(evidence_ref=""),
    lambda x: x["operation"].update(amount="0.0000001"),
    lambda x: x["operation"].update(fee="-1"),
    lambda x: x["operation"].update(type="IMPLICIT_PAY_ALL"),
])
def test_request_validation_rejects_ambiguous_clocks_precision_and_actions(mutation):
    value = request(initiation())
    validate_request(value)
    mutation(value)
    with pytest.raises(ValueError):
        validate_request(value)


def test_inactive_access_blocks_new_outflow_but_not_acknowledgement():
    value = request(initiation())
    value["facts"]["status"] = "FROZEN"
    with pytest.raises(ValueError, match="active unexpired"):
        validate_consumption(value, START)
    value["operation"] = acknowledge()
    validate_consumption(value, START)


def test_pending_payment_prevents_replacing_its_liability_or_reusing_its_principal():
    current, _ = plan_treasury_transition(record(), request(initiation()))
    replacement = request()
    replacement["operation"]["treasury"]["liabilities"][0]["evidence_ref"] = "changed-creditor"
    with pytest.raises(ValueError, match="cannot be replaced"):
        plan_treasury_transition(record(current), replacement)
    value = request({**initiation(), "movement_id": "second-payment", "amount": "100"})
    with pytest.raises(ValueError, match="uncommitted"):
        plan_treasury_transition(record(current), value)
    bad_ack = copy.deepcopy(acknowledge())
    bad_ack["acknowledgement"]["amount"] = "100"
    with pytest.raises(ValueError, match="principal or chronology"):
        plan_treasury_transition(record(current), request(bad_ack))
