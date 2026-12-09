"""A complete isolated paper workflow, including failed boundaries and recovery."""

import copy
from datetime import timedelta

import pytest

from gym.domain.decision_workflow import SCHEMA, arbitrate, validate_request
from tests.support import START


def request():
    return {"schema": SCHEMA, "request_id": "paper-case-1", "environment": "paper",
            "simulation": "FULL_FILL_AT_SUPPLIED_BOOK", "as_of": START.isoformat(),
            "expires_at": (START + timedelta(minutes=5)).isoformat(),
            "mandate": {"owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
                        "venue_id": "paper", "quote_asset": "USDT", "opening_cash": "1000", "max_gross_weight": "0.5",
                        "max_order_quote": "500", "max_total_notional": "700", "max_evidence_age_seconds": 3600,
                        "max_quote_age_seconds": 60},
            "markets": [{"symbol": "BTCUSDT", "bid": "99", "ask": "100", "bid_size": "100", "ask_size": "100",
                         "observed_at": START.isoformat(), "available_at": START.isoformat(), "fee_rate": "0.001"}],
            "proposals": []}


def test_strict_scope_and_causal_quote_contract():
    base = request()
    assert validate_request(base)[2] == {"BTCUSDT"}
    mutations = [lambda x: x.update(environment="live"),
                 lambda x: x["mandate"].update(venue_id="wallex"),
                 lambda x: x["mandate"].update(opening_cash="0.0000001"),
                 lambda x: x["markets"][0].update(available_at=(START + timedelta(seconds=1)).isoformat()),
                 lambda x: x["markets"][0].update(observed_at=(START - timedelta(minutes=2)).isoformat()),
                 lambda x: x.update(financial_state_seq=999)]
    for mutate in mutations:
        changed = copy.deepcopy(base)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_request(changed)


def proposal():
    return {"proposal_id": "target-1", "owner_id": "declared-owner", "mandate_id": "research-mandate",
            "account_id": "case-1", "venue_id": "paper", "instrument_id": "paper:BTCUSDT", "purpose": "STRATEGIC",
            "available_at": START.isoformat(), "horizon_seconds": 3600, "target_weight": "0.4", "priority": 1,
            "evidence": [{"source_id": "fixture", "series": "declared-target-support", "subject": "paper:BTCUSDT",
                          "kind": "FUNDAMENTAL", "unit": "dimensionless"}]}


def test_proposals_cannot_borrow_scope_or_unrelated_evidence():
    base = request()
    base["proposals"] = [proposal()]
    validate_request(base)
    for change in ({"owner_id": "someone-else"}, {"mandate_id": "unrelated"}, {"account_id": "other"},
                   {"instrument_id": "paper:ETHUSDT"}, {"priority": True}, {"horizon_seconds": 0},
                   {"available_at": (START + timedelta(seconds=1)).isoformat()}):
        changed = copy.deepcopy(base)
        changed["proposals"][0].update(change)
        with pytest.raises(ValueError):
            validate_request(changed)
    changed = copy.deepcopy(base)
    changed["proposals"][0]["evidence"][0]["subject"] = "unrelated-company"
    with pytest.raises(ValueError, match="subject"):
        validate_request(changed)


def test_tied_conflict_abstains_and_order_does_not_change_arbitration():
    a = proposal()
    b = {**copy.deepcopy(a), "proposal_id": "target-2", "target_weight": "0.3"}
    assert arbitrate([a, b]) == arbitrate([b, a])
    targets, decisions = arbitrate([a, b])
    assert targets == {} and {row["status"] for row in decisions} == {"ABSTAIN_CONFLICT"}
    b["priority"] = 2
    targets, decisions = arbitrate([a, b])
    assert str(targets["BTCUSDT"]) == "0.4"
    assert [row["status"] for row in decisions] == ["SELECTED", "LOWER_PRIORITY"]
