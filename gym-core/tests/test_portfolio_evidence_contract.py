"""Independent exact exposure arithmetic and strict documentary review inputs."""

import copy
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.model import iso
from gym.domain.portfolio_evidence_review import (
    SCHEMA,
    signed_number,
    validate_consumption,
    validate_request,
)
from gym.domain.portfolio_review_routing import (
    explicit_rule,
    holding_exposure,
    review_item,
    route_reviews,
)
from tests.support import START


def event():
    return {"event_id": "risk-note", "category": "FOOTNOTE",
            "reference": {"source_id": "filing", "series": "note", "subject": "paper:BTCUSDT",
                          "kind": "NEWS", "unit": "text", "context_id": "a" * 64},
            "affected_assets": ["BTC"], "association": {"kind": "DIRECT_SUBJECT", "basis": "Exact instrument subject"},
            "rule": {"operator": "CONTAINS_LITERAL", "threshold": "restricted"}, "severity": "URGENT",
            "horizon_seconds": 3600, "review_due_at": iso(START + timedelta(hours=1))}


def request():
    return {"schema": SCHEMA, "request_id": "review-1", "owner_id": "declared-owner",
        "mandate_id": "research-mandate", "account_id": "case-1", "expected_account_revision": 1,
        "as_of": iso(START), "expires_at": iso(START + timedelta(minutes=5)),
        "max_evidence_age_seconds": 3600, "max_mark_age_seconds": 60,
        "marks": [{"asset": "BTC", "bid_quote": "100", "observed_at": iso(START),
                   "available_at": iso(START), "source_ref": "declared:book"}],
        "events": [event()], "minimum_exposure_share": "0.01",
        "routes": [{"route_id": "intraday-review", "min_horizon_seconds": 60,
                    "max_horizon_seconds": 86400, "capacity": 1}]}


def source(*, value="Funds are restricted."):
    return {"status": "AVAILABLE_DECLARED", "reason": None,
            "observation": {"value": value, "evidence": {"measure": {"kind": "TEXT", "scale": 0}}}}


def account():
    return {"balances": [
        {"asset": "USDT", "atomic_exponent": 6, "class": "ASSET_AVAILABLE", "quanta": "100000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "RESERVATION_HOLD", "quanta": "100000000"},
        {"asset": "BTC", "atomic_exponent": 8, "class": "ASSET_AVAILABLE", "quanta": "100000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "EQUITY_OPENING", "quanta": "-200000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "LIABILITY_PRINCIPAL", "quanta": "-50000000"}]}


def test_fully_valid_exact_exposure_counts_reserve_once_without_netting_liabilities():
    value = request()
    assert validate_request(value) == (START, START + timedelta(minutes=5))
    validate_consumption(value, START)
    exposure = holding_exposure(account(), value["marks"])
    assert exposure["total"] == 300 and exposure["quantities"]["USDT"] == 200
    item = review_item(event(), source(), exposure, Fraction(1, 100))
    assert item["affected_gross_quote"] == "100" and item["gross_exposure_share"] == "1/3"
    assert item["triggered"] is True and item["status"] == "REVIEW_TRIGGERED"
    result = route_reviews([item], value["routes"])
    assert result["routes"][0]["selected_event_ids"] == ["risk-note"]


@pytest.mark.parametrize("change", [
    {"schema": "unknown"}, {"expected_account_revision": True}, {"minimum_exposure_share": "1.01"},
    {"max_mark_age_seconds": 0}, {"as_of": "2026-01-01"}, {"expires_at": iso(START)},
    {"expires_at": iso(START + timedelta(days=2))}, {"events": {}}, {"request_id": ""},
])
def test_invalid_top_level_contract(change):
    with pytest.raises(ValueError):
        validate_request({**request(), **change})


@pytest.mark.parametrize("change", [
    {"category": "SENTIMENT"}, {"severity": "CALIBRATED"}, {"affected_assets": ["BTC", "BTC"]},
    {"affected_assets": ["btc"]}, {"affected_assets": []}, {"horizon_seconds": 59},
    {"horizon_seconds": 366 * 86400 + 1}, {"review_due_at": iso(START - timedelta(seconds=1))},
    {"association": {"kind": "CAUSAL", "basis": "unknown"}},
    {"association": {"kind": "DIRECT_SUBJECT", "basis": ""}},
    {"rule": {"operator": "OBSERVED", "threshold": "x"}},
    {"rule": {"operator": "GT", "threshold": "0"}},
    {"rule": {"operator": "AUTOMATIC_SENTIMENT", "threshold": "x"}},
])
def test_invalid_event_contract(change):
    value = request()
    value["events"][0].update(change)
    with pytest.raises(ValueError):
        validate_request(value)


def test_missing_marks_and_missing_sources_stay_reviewable_and_never_become_zero_risk():
    exposure = holding_exposure(account(), [])
    assert exposure["total"] is None and exposure["missing_assets"] == ["BTC"]
    missing = {"status": "UNAVAILABLE", "reason": "MISSING_EVIDENCE", "observation": None}
    item = review_item(event(), missing, exposure, Fraction(1))
    assert item["status"] == "REVIEW_EVIDENCE_GAP" and item["gross_exposure_share"] is None
    assert item["triggered"] is None and item["affected_gross_quote"] is None
    assert route_reviews([item], request()["routes"])["routes"][0]["selected_event_ids"] == ["risk-note"]


def test_clear_unheld_below_threshold_and_nonmatching_horizon_are_explicit():
    exposure = holding_exposure(account(), request()["marks"])
    clear = review_item(event(), source(value="No relevant phrase."), exposure, Fraction(0))
    assert clear["status"] == "RULE_CLEAR"
    low = review_item(event(), source(), exposure, Fraction(1, 2))
    assert low["status"] == "BELOW_DECLARED_EXPOSURE_THRESHOLD"
    other = {**event(), "affected_assets": ["ETH"]}
    assert review_item(other, source(), exposure, Fraction(0))["status"] == "NO_CURRENT_HOLDING"
    long = review_item({**event(), "horizon_seconds": 30 * 86400}, source(), exposure, Fraction(0))
    assert route_reviews([long], request()["routes"])["unrouted_event_ids"] == ["risk-note"]


def test_capacity_order_is_input_independent_and_ties_are_explicit_ids():
    exposure = holding_exposure(account(), request()["marks"])
    a = review_item(event(), source(), exposure, Fraction(0))
    b = {**copy.deepcopy(a), "event_id": "another"}
    result = route_reviews([a, b], request()["routes"])
    assert result == route_reviews([b, a], request()["routes"])
    assert result["routes"][0]["selected_event_ids"] == ["another"]
    assert result["routes"][0]["waiting_event_ids"] == ["risk-note"]


@pytest.mark.parametrize(("operator", "expected"), [("LT", True), ("LE", True), ("GT", False),
                        ("GE", False), ("EQ", False), ("NE", True), ("OBSERVED", True)])
def test_numeric_rules_use_exact_scaled_signed_values(operator, expected):
    observed = {"value": "-2", "evidence": {"measure": {"kind": "RATIO", "scale": -1}}}
    assert explicit_rule({"operator": operator, "threshold": "-0.1"}, observed) is expected


def test_consumption_rejects_expired_future_and_newly_stale_mark():
    value = request()
    for at in (START - timedelta(seconds=1), START + timedelta(minutes=5), START + timedelta(seconds=61)):
        with pytest.raises(ValueError):
            validate_consumption(value, at)


@pytest.mark.parametrize("change", [
    {"asset": "USDT"}, {"asset": "usd/btc"}, {"bid_quote": "0"}, {"bid_quote": "1000000001"},
    {"source_ref": "\n"}, {"observed_at": iso(START - timedelta(seconds=61))},
    {"available_at": iso(START + timedelta(seconds=1))},
])
def test_marks_require_bounded_independent_scenario_provenance(change):
    value = request()
    value["marks"][0].update(change)
    with pytest.raises(ValueError):
        validate_request(value)


@pytest.mark.parametrize("key", ["events", "marks", "routes"])
def test_duplicate_entities_are_rejected(key):
    value = request()
    value[key].append(copy.deepcopy(value[key][0]))
    with pytest.raises(ValueError, match="duplicate"):
        validate_request(value)


def test_horizon_routes_are_disjoint_and_zero_capacity_keeps_waiting_work():
    value = request()
    value["routes"].append({"route_id": "overlap", "min_horizon_seconds": 3600,
                            "max_horizon_seconds": 366 * 86400, "capacity": 0})
    with pytest.raises(ValueError, match="overlap"):
        validate_request(value)
    value["routes"][1]["min_horizon_seconds"] = 86401
    validate_request(value)
    exposure = holding_exposure(account(), value["marks"])
    item = review_item({**event(), "horizon_seconds": 90 * 86400}, source(), exposure, Fraction(0))
    lanes = route_reviews([item], value["routes"])["routes"]
    assert lanes[1]["selected_event_ids"] == [] and lanes[1]["waiting_event_ids"] == ["risk-note"]


@pytest.mark.parametrize("number", [0, "NaN", "Inf", "1e1000", ".1", "1" * 65])
def test_numeric_rules_do_not_coerce_nondecimal_or_unbounded_values(number):
    with pytest.raises(ValueError):
        signed_number(number)


def test_explicit_macro_link_and_scaled_threshold_are_declared_without_causal_inference():
    value = request()
    row = value["events"][0]
    row.update(category="MACRO", affected_assets=["BTC", "USDT"], horizon_seconds=90 * 86400,
               association={"kind": "DECLARED_EXPOSURE_LINK", "basis": "Declared holdings review association"},
               rule={"operator": "GT", "threshold": "-0.1"})
    row["reference"].update(kind="MACRO", subject="inflation", unit="dimensionless")
    validate_request(value)
    row["rule"]["operator"] = "CONTAINS_LITERAL"
    with pytest.raises(ValueError, match="text"):
        validate_request(value)


def test_direct_association_cannot_silently_expand_to_another_asset():
    value = request()
    value["events"][0]["affected_assets"].append("ETH")
    with pytest.raises(ValueError, match="exactly name"):
        validate_request(value)
    value["events"][0] = {**event(), "severity": {}}
    with pytest.raises(ValueError, match="severity"):
        validate_request(value)
    value["events"][0] = {**event(), "reference": {**event()["reference"], "kind": "WHALE"}}
    with pytest.raises(ValueError, match="observation required"):
        validate_request(value)


def test_literal_matching_is_case_sensitive_and_not_sentiment_or_semantic_reasoning():
    rule = {"operator": "CONTAINS_LITERAL", "threshold": "restricted"}
    assert explicit_rule(rule, source(value="RESTRICTED")["observation"]) is False
    assert explicit_rule(rule, source(value="unrestricted")["observation"]) is True
    # This intentionally demonstrates why a lexical trigger cannot assert the
    # meaning of the whole statement. It creates review work, not a conclusion.
    with pytest.raises(ValueError, match="text measure"):
        explicit_rule({"operator": "GT", "threshold": "0"}, source()["observation"])


def test_zero_balance_and_extreme_atomic_units_preserve_exact_gross_exposure():
    rows = {"balances": [
        {"asset": "BTC", "atomic_exponent": 8, "class": "RESERVATION_HOLD", "quanta": "1"},
        {"asset": "BTC", "atomic_exponent": 8, "class": "ASSET_IN_TRANSIT", "quanta": "2"},
        {"asset": "BTC", "atomic_exponent": 8, "class": "CLEARING_UNSETTLED", "quanta": "3"},
        {"asset": "ETH", "atomic_exponent": 8, "class": "ASSET_AVAILABLE", "quanta": "0"}]}
    exposure = holding_exposure(rows, request()["marks"])
    assert exposure["total"] == Fraction(6, 1000000) and exposure["missing_assets"] == []
    rows["balances"][0]["quanta"] = "-1"
    with pytest.raises(ValueError, match="negative gross"):
        holding_exposure(rows, request()["marks"])
