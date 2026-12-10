"""Independent cash, chronology and immutability witnesses for treasury reassessment.

Expected financial quantities use integer arithmetic written here. No projection
helper or author-owned reassessment fixture supplies the expected result.
"""

import base64
import copy
import json
import sqlite3
from datetime import timedelta
from decimal import ROUND_UP, Inexact, localcontext

import pytest

from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services import experiment_registry
from gym.services import paper_treasury_reassessment as treasury
from gym.services import persistent_paper as accounts
from tests.support import START
from tests.test_decision_workflow import source_fixture


def money(quanta):
    whole, fractional = divmod(quanta, 1000000)
    return f"{whole}.{fractional:06d}"


def liability(quanta, *, name="declared-debt", due=None):
    return {"liability_id": name, "amount": money(quanta), "due_at": iso(due or START + timedelta(minutes=10)),
            "priority": 0, "evidence_ref": "declared:" + name}


def clock(monkeypatch, instant):
    for module in (accounts, experiment_registry, treasury):
        monkeypatch.setattr(module, "now_utc", lambda: instant)


def opening(cash, buffer, debt, *, positions=()):
    return {"schema": "tradinggym-persistent-paper-account/1", "initialization_id": "independent-opening",
        "owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
        "venue_id": "paper", "quote_asset": "USDT", "opened_at": iso(START), "opening_cash": money(cash),
        "opening_positions": list(positions),
        "treasury": {"minimum_buffer": money(buffer), "liabilities": [liability(debt)] if debt else []}}


def request(buffer, debt, *, at=None, revision=1, key="independent-assessment"):
    at = at or START + timedelta(minutes=1)
    return {"schema": "tradinggym-paper-treasury-reassessment/1", "request_id": key,
        "owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
        "expected_account_revision": revision, "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=5)),
        "max_fact_age_seconds": 120,
        "facts": {"minimum_buffer": money(buffer), "liabilities": [liability(debt)] if debt else [],
            "status": "ACTIVE", "access_expires_at": None, "observed_at": iso(at - timedelta(seconds=20)),
            "known_at": iso(at - timedelta(seconds=10)), "evidence_ref": "declared:independent-facts"}}


def events(root):
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        return connection.execute("SELECT id,body FROM events ORDER BY seq").fetchall()


def canonical_rows(root):
    return [row for row in events(root) if json.loads(row[1]).get("family") == accounts.FAMILY]


def assessments(root):
    return [json.loads(row[1]) for row in events(root) if json.loads(row[1]).get("family") == treasury.FAMILY]


@pytest.mark.parametrize("cash,old_buffer,old_debt,new_buffer,new_debt", [
    (300000000, 100000000, 200000000, 100000000, 200000000),
    (1000000000, 100000000, 200000000, 150000000, 900000001),
    (17000003, 5000001, 6000001, 7000003, 16000006),
    (300000000, 100000000, 200000000, 25000000, 0),
    (0, 0, 0, 100000000, 200000000),
])
def test_integer_backing_oracle_preserves_financial_bytes_and_excludes_inventory(
        tmp_path, monkeypatch, cash, old_buffer, old_debt, new_buffer, new_debt):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    position = {"symbol": "BTCUSDT", "quantity": "987.65432109", "cost_basis_quote": "123456.000001"}
    initial = accounts.initialize_paper_account(root, opening(cash, old_buffer, old_debt, positions=(position,)))
    before = canonical_rows(root)
    at = START + timedelta(minutes=1)
    clock(monkeypatch, at)
    with localcontext() as hostile:
        hostile.prec, hostile.rounding, hostile.Emax, hostile.Emin = 2, ROUND_UP, 2, -2
        hostile.traps[Inexact] = True
        result = treasury.reassess_paper_treasury(root, request(new_buffer, new_debt))
        assert (hostile.prec, hostile.rounding, hostile.Emax, hostile.Emin) == (2, ROUND_UP, 2, -2)
    report = result["report"]
    held, needed = old_buffer + old_debt, new_buffer + new_debt
    assert report["canonical_available_quote_quanta"] == cash - held
    assert report["protected_treasury_quote_quanta"] == held
    assert report["physical_cash_backing_quanta"] == cash
    assert report["required_reserve_quanta"] == needed
    assert report["physical_cash_backing_shortfall_quanta"] == max(0, needed - cash)
    assert report["additional_reserve_needed_quanta"] == max(0, needed - held)
    assert report["reserve_surplus_review_only_quanta"] == max(0, held - needed)
    assert report["additional_reservation_accessible_cash_gap_quanta"] == max(0, needed - cash)
    assert report["inventory_used_as_cash"] is False
    assert report["treasury_payments_executed"] is report["reservation_changed"] is report["financial_account_updated"] is False
    assert report["financial_journal_sha256"] == initial["report"]["financial_journal"]["sha256"]
    assert report["financial_head"] == initial["report"]["financial_head"]
    assert canonical_rows(root) == before
    assert accounts.read_paper_account(root, "review-account") == initial
    assert treasury.reassess_paper_treasury(root, request(new_buffer, new_debt)) == result
    assert len(assessments(root)) == 1
    if cash == held == needed == 300000000:
        ladder = report["available_cash_ladder"]["baseline"]
        assert ladder["liabilities"][0]["remaining_quanta"] == 200000000
        assert not ladder["feasible_on_declared_deadlines"]
        assert "PHYSICAL_CASH_BACKING_SHORTFALL" not in report["findings"]


@pytest.mark.parametrize("status,expiry", [("FROZEN", None), ("UNCONFIRMED_DEPOSIT", None), ("ACTIVE", "expired")])
def test_unavailable_access_does_not_invent_loss_or_enable_payment(tmp_path, monkeypatch, status, expiry):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    initial = accounts.initialize_paper_account(root, opening(500000007, 100000000, 200000000))
    clock(monkeypatch, START + timedelta(minutes=1))
    value = request(100000000, 400000008)
    value["facts"].update(status=status, access_expires_at=iso(START) if expiry else None)
    report = treasury.reassess_paper_treasury(root, value)["report"]
    assert report["physical_cash_backing_quanta"] == 500000007
    assert report["canonical_available_quote_quanta"] == 200000007
    assert report["physical_cash_backing_shortfall_quanta"] == 1
    assert report["currently_accessible_available_quanta"] == 0
    assert report["additional_reservation_accessible_cash_gap_quanta"] == 200000008
    assert report["access_available_at_cutoff"] is False
    assert report["available_cash_ladder"]["baseline"]["liabilities"][0]["remaining_quanta"] == 400000008
    assert accounts.read_paper_account(root, "review-account") == initial


def test_same_account_and_request_ids_are_isolated_by_store_namespace(tmp_path, monkeypatch):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    states = {store: accounts.initialize_paper_account(root, opening(cash, 0, 0), store=store)
              for store, cash in (("demo", 100000001), ("live", 900000009))}
    clock(monkeypatch, START + timedelta(minutes=1))
    receipts = {store: treasury.reassess_paper_treasury(root, request(200000000, 0), store=store) for store in states}
    assert receipts["demo"]["record_id"] != receipts["live"]["record_id"]
    for store, cash in (("demo", 100000001), ("live", 900000009)):
        report = receipts[store]["report"]
        assert report["account_state_id"] == states[store]["state_id"]
        assert report["physical_cash_backing_quanta"] == cash
        assert report["scope"]["environment"] == "paper" and report["funded_authority"] is False
        assert treasury.reassess_paper_treasury(root, request(200000000, 0), store=store) == receipts[store]
        assert accounts.read_paper_account(root, "review-account", store=store) == states[store]


def test_cached_assessment_survives_real_sale_but_stale_new_revision_does_not_append(tmp_path, monkeypatch):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    position = {"symbol": "BTCUSDT", "quantity": "1.00000001", "cost_basis_quote": "75.000001"}
    initial = accounts.initialize_paper_account(root, opening(300000000, 100000000, 200000000, positions=(position,)))
    clock(monkeypatch, START + timedelta(minutes=1))
    value = request(100000000, 200000000)
    saved = treasury.reassess_paper_treasury(root, value)
    at = START + timedelta(minutes=2)
    clock(monkeypatch, at)
    source_fixture(tmp_path / "evidence")
    trade = {"schema": "tradinggym-persistent-paper-decision/1", "request_id": "independent-sell",
        "environment": "paper", "simulation": "FULL_FILL_AT_SUPPLIED_BOOK", "as_of": iso(at),
        "expires_at": iso(at + timedelta(minutes=5)), "expected_account_revision": 1,
        "mandate": {"owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
            "venue_id": "paper", "quote_asset": "USDT", "max_gross_weight": "1", "max_order_quote": "1000",
            "max_total_notional": "1000", "max_evidence_age_seconds": 3600, "max_quote_age_seconds": 60,
            "allowed_purposes": ["STRATEGIC"], "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
        "markets": [{"symbol": "BTCUSDT", "bid": "99", "ask": "100", "bid_size": "100", "ask_size": "100",
            "observed_at": iso(at), "available_at": iso(at), "fee_rate": "0.001"}],
        "proposals": [{"proposal_id": "independent-zero-target", "owner_id": "review-owner",
            "mandate_id": "review-mandate", "account_id": "review-account", "venue_id": "paper",
            "instrument_id": "paper:BTCUSDT", "purpose": "STRATEGIC", "available_at": iso(at),
            "horizon_seconds": 3600, "target_weight": "0", "priority": 1,
            "evidence": [{"source_id": "fixture", "series": "declared-target-support", "subject": "paper:BTCUSDT",
                "kind": "FUNDAMENTAL", "unit": "dimensionless"}]}]}
    latest = accounts.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert latest["revision"] == 2 and latest["report"]["financial_head"] != initial["report"]["financial_head"]
    at = START + timedelta(minutes=3)
    clock(monkeypatch, at)
    before_current = events(root)
    too_early = request(100000000, 200000000, at=START + timedelta(minutes=2, seconds=1), revision=2,
                        key="before-private-settlement-time")
    with pytest.raises(ValueError, match="precedes authoritative"):
        treasury.reassess_paper_treasury(root, too_early)
    assert events(root) == before_current
    current = request(100000000, 200000000, at=at, revision=2, key="after-sale")
    assessed = treasury.reassess_paper_treasury(root, current)
    assert assessed["report"]["physical_cash_backing_quanta"] == 300000000 + 99000000 - 99001
    assert assessed["report"]["account_state_id"] == latest["state_id"]
    before = events(root)
    stale = {**current, "request_id": "new-stale", "expected_account_revision": 1}
    with pytest.raises(ValueError, match="stale expected"):
        treasury.reassess_paper_treasury(root, stale)
    assert events(root) == before
    clock(monkeypatch, START + timedelta(days=2))
    assert treasury.reassess_paper_treasury(root, value) == saved
    assert accounts.read_paper_account(root, "review-account") == latest
    assert events(root) == before


def test_future_state_receipt_blocks_backdating_even_when_financial_postings_are_older(tmp_path, monkeypatch):
    root = tmp_path / "account"
    clock(monkeypatch, START + timedelta(minutes=2))
    accounts.initialize_paper_account(root, opening(300000000, 100000000, 200000000))
    value = request(100000000, 200000000)
    with pytest.raises(ValueError, match="precedes authoritative"):
        treasury.reassess_paper_treasury(root, value)
    assert assessments(root) == []


def test_valid_outer_record_digest_cannot_hide_corrupted_snapshot_bytes(tmp_path, monkeypatch):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    accounts.initialize_paper_account(root, opening(300000000, 100000000, 200000000))
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        key, encoded = connection.execute("SELECT id,body FROM events").fetchone()
        body = json.loads(encoded)
        artifact = body["financial_journal_snapshot"]
        damaged = bytearray(base64.b64decode(artifact["base64"]))
        damaged[0] ^= 1
        artifact["base64"] = base64.b64encode(damaged).decode()
        restore_trigger = connection.execute("SELECT sql FROM sqlite_master WHERE name='frozen_event'").fetchone()[0]
        connection.execute("DROP TRIGGER frozen_event")
        connection.execute("UPDATE events SET id=?,body=? WHERE id=?", (digest(body), json.dumps(body), key))
        connection.execute(restore_trigger)
    before = events(root)
    clock(monkeypatch, START + timedelta(minutes=1))
    with pytest.raises(ValueError, match="identity"):
        treasury.reassess_paper_treasury(root, request(100000000, 200000000))
    assert assessments(root) == [] and events(root) == before


def test_equal_instant_offsets_work_but_a_later_known_time_cannot_be_substituted(tmp_path, monkeypatch):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    initial = accounts.initialize_paper_account(root, opening(300000000, 100000000, 200000000))
    at = START + timedelta(minutes=1)
    clock(monkeypatch, at)
    value = request(100000000, 200000000)
    from datetime import timezone

    value["as_of"] = at.astimezone(timezone(timedelta(hours=3, minutes=30))).isoformat()
    value["facts"].update(observed_at=iso(at), known_at=iso(at))
    saved = treasury.reassess_paper_treasury(root, value)
    before = events(root)
    changed = copy.deepcopy(value)
    changed["request_id"] = "future-knowledge"
    changed["facts"]["known_at"] = iso(at + timedelta(microseconds=1))
    with pytest.raises(ValueError, match="future, inverted"):
        treasury.reassess_paper_treasury(root, changed)
    assert events(root) == before
    assert treasury.reassess_paper_treasury(root, value) == saved
    assert accounts.read_paper_account(root, "review-account") == initial


@pytest.mark.parametrize("published,second_cutoff,second_consumption", [(90, 75, 80), (95, 92, 96)])
def test_new_assessment_cannot_precede_prior_receipt_or_publication(
        tmp_path, monkeypatch, published, second_cutoff, second_consumption):
    root = tmp_path / "account"
    clock(monkeypatch, START)
    initial = accounts.initialize_paper_account(root, opening(300000000, 100000000, 200000000))
    clock(monkeypatch, START + timedelta(seconds=90))
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START + timedelta(seconds=published))
    original = request(100000000, 200000000)
    saved = treasury.reassess_paper_treasury(root, original)
    before = events(root)
    clock(monkeypatch, START + timedelta(seconds=second_consumption))
    backdated = request(100000000, 200000000, at=START + timedelta(seconds=second_cutoff), key="after-future-receipt")
    with pytest.raises(ValueError, match="precedes authoritative"):
        treasury.reassess_paper_treasury(root, backdated)
    assert events(root) == before
    assert treasury.reassess_paper_treasury(root, original) == saved
    assert accounts.read_paper_account(root, "review-account") == initial
