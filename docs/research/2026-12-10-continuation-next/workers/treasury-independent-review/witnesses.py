"""Independent multi-leg financial and replay witnesses; no author test helpers."""

import copy
from datetime import UTC, datetime, timedelta
from fractions import Fraction

import pytest
from gym.domain.strategy import digest
from gym.services import experiment_registry, paper_treasury_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry

AT = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
HOLD = "paper-treasury-reserve"


def opening():
    return {"schema": "tradinggym-persistent-paper-account/1", "initialization_id": "independent-opening",
        "owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
        "venue_id": "paper", "quote_asset": "USDT", "opened_at": AT.isoformat(), "opening_cash": "1000",
        "opening_positions": [], "treasury": {"minimum_buffer": "100", "liabilities": [
            {"liability_id": "invoice-a", "amount": "200", "due_at": (AT + timedelta(days=1)).isoformat(),
             "priority": 1, "evidence_ref": "review:invoice-a"}]}}


def initialize(tmp_path, monkeypatch):
    clock = [AT]
    for module in (experiment_registry, paper_treasury_actions, persistent_paper):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "canonical"
    initial = persistent_paper.initialize_paper_account(root, opening())
    return root, clock, initial


def request(clock, sequence, operation, *, revision=None, advance=1):
    clock[0] += timedelta(seconds=advance)
    at = clock[0].isoformat()
    return {"schema": "tradinggym-paper-treasury-action/1", "request_id": "review-request-" + str(sequence),
        "owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
        "expected_account_revision": sequence if revision is None else revision, "as_of": at,
        "expires_at": (clock[0] + timedelta(seconds=30)).isoformat(), "max_fact_age_seconds": 10,
        "facts": {"status": "ACTIVE", "access_expires_at": None, "observed_at": at, "known_at": at,
                  "evidence_ref": "review:access"}, "operation": copy.deepcopy(operation)}


def initiate(identity, amount, fee, *, kind="PAYMENT"):
    value = {"type": kind + "_INITIATE", "movement_id": identity, "amount": amount,
             "fee": fee, "destination_ref": "review:destination"}
    if kind == "PAYMENT":
        value["liability_id"] = "invoice-a"
    return value


def acknowledge(identity, amount, at, outcome, *, kind="PAYMENT"):
    return {"type": kind + "_ACKNOWLEDGE", "movement_id": identity, "outcome": outcome,
            "acknowledgement": {"amount": amount, "observed_at": at.isoformat(), "known_at": at.isoformat(),
                                "evidence_ref": "review:ack"}}


def balances(response):
    return {(row["asset"], row["class"], row["sub_key"]): int(row["quanta"])
            for row in response["report"]["account"]["balances"]}


def cash(response, kind, sub_key=""):
    return balances(response).get(("USDT", kind, sub_key), 0)


def stored(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return [registry.read_record(*row) for row in registry.conn.execute("SELECT id,body FROM events ORDER BY seq")]


def test_two_partial_obligation_legs_settle_and_return_without_double_reserve(tmp_path, monkeypatch):
    root, clock, initial = initialize(tmp_path, monkeypatch)
    first_request = request(clock, 1, initiate("partial-a", "120", "1"))
    first = paper_treasury_actions.apply_paper_treasury_action(root, first_request)
    assert cash(first, "ASSET_AVAILABLE") == 699_000_000
    assert cash(first, "RESERVATION_HOLD", HOLD) == 180_000_000
    assert cash(first, "ASSET_IN_TRANSIT", "paper-treasury:partial-a") == 120_000_000
    second = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 2, initiate("partial-b", "80", "2")))
    assert cash(second, "ASSET_AVAILABLE") == 697_000_000 and cash(second, "RESERVATION_HOLD", HOLD) == 100_000_000
    assert second["treasury"]["contract"] == initial["treasury"]["contract"]
    third = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 3,
        acknowledge("partial-a", "120", clock[0], "SETTLED")))
    assert third["treasury"]["contract"]["liabilities"][0]["amount"] == "80.000000"
    assert cash(third, "RESERVATION_HOLD", HOLD) == 100_000_000
    fourth_request = request(clock, 4, acknowledge("partial-b", "80", clock[0], "RETURNED"))
    fourth_request["facts"]["status"] = "FROZEN"
    fourth = paper_treasury_actions.apply_paper_treasury_action(root, fourth_request)
    assert cash(fourth, "RESERVATION_HOLD", HOLD) == 180_000_000 and cash(fourth, "ASSET_AVAILABLE") == 697_000_000
    assert cash(fourth, "EXPENSE_TRANSFER") == 3_000_000 and cash(fourth, "EQUITY_EXTERNAL_FLOW") == 120_000_000
    assert not fourth["pending_treasury_movements"]
    # Independent conservation equation: original cash - settled principal -
    # initiation fees; returned principal is still owned and reserved.
    assert Fraction(cash(fourth, "ASSET_AVAILABLE") + cash(fourth, "RESERVATION_HOLD", HOLD), 10**6) == 1000 - 120 - 3
    assert paper_treasury_actions.apply_paper_treasury_action(root, first_request) == first
    assert persistent_paper.read_paper_account(root, "review-account") == fourth


def test_transit_does_not_fund_reserve_resize_or_another_outbound_leg(tmp_path, monkeypatch):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 1, initiate("outbound", "600", "0", kind="TRANSFER")))
    assert cash(pending, "ASSET_AVAILABLE") == 100_000_000
    replacement = copy.deepcopy(opening()["treasury"])
    replacement["minimum_buffer"] = "200.000001"
    operations = [{"type": "SET_RESERVE", "treasury": replacement, "reason_ref": "review:more-buffer"},
                  initiate("second", "100.000001", "0", kind="TRANSFER")]
    for ordinal, operation in enumerate(operations, 2):
        with pytest.raises(ValueError, match="cannot fund"):
            paper_treasury_actions.apply_paper_treasury_action(root, request(clock, ordinal, operation, revision=2))
    assert persistent_paper.read_paper_account(root, "review-account") == pending


@pytest.mark.parametrize("amount", ["119.999999", "120.000001"])
def test_partial_or_excess_acknowledgement_does_not_erase_a_cash_leg(tmp_path, monkeypatch, amount):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 1, initiate("leg", "120", "0")))
    with pytest.raises(ValueError, match="principal.*differs"):
        paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 2, acknowledge("leg", amount, clock[0], "SETTLED")))
    assert persistent_paper.read_paper_account(root, "review-account") == pending
    assert len(stored(root)) == 3


def test_pending_invoice_identity_cannot_be_changed_by_equal_total_reserve(tmp_path, monkeypatch):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 1, initiate("leg", "120", "0")))
    for key, value in (("amount", "201"), ("due_at", (AT + timedelta(days=2)).isoformat()),
                       ("evidence_ref", "review:replacement"), ("liability_id", "renamed")):
        replacement = copy.deepcopy(opening()["treasury"])
        replacement["liabilities"][0][key] = value
        op = {"type": "SET_RESERVE", "treasury": replacement, "reason_ref": "review:replace"}
        with pytest.raises(ValueError, match="cannot be replaced"):
            paper_treasury_actions.apply_paper_treasury_action(root, request(clock, "change-" + key, op, revision=2))
    assert persistent_paper.read_paper_account(root, "review-account") == pending


def test_private_return_failure_leaves_transit_and_retries_after_expiry_once(tmp_path, monkeypatch):
    from gym.adapters.persistence.financial_store import FinancialStore

    root, clock, _ = initialize(tmp_path, monkeypatch)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, request(clock, 1, initiate("leg", "120", "1")))
    value = request(clock, 2, acknowledge("leg", "120", clock[0], "RETURNED"))
    original = FinancialStore.commit_transaction

    def interrupt(self, command, **kwargs):
        transaction = command.transaction if hasattr(command, "transaction") else command
        if transaction.event_kind == "RETURNED_PAYMENT_RESERVE_RESTORED":
            raise OSError("independent failure between return cash and reserve")
        return original(self, command, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(FinancialStore, "commit_transaction", interrupt)
        with pytest.raises(OSError, match="between return"):
            paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert persistent_paper.read_paper_account(root, "review-account") == pending
    clock[0] += timedelta(days=2)
    recovered = paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert cash(recovered, "ASSET_AVAILABLE") == 699_000_000 and cash(recovered, "RESERVATION_HOLD", HOLD) == 300_000_000
    assert cash(recovered, "EXPENSE_TRANSFER") == 1_000_000 and not recovered["pending_treasury_movements"]
    assert paper_treasury_actions.apply_paper_treasury_action(root, value) == recovered


def test_success_without_financial_postings_still_binds_receipt_clock_and_revision(tmp_path, monkeypatch):
    root, clock, initial = initialize(tmp_path, monkeypatch)
    first = request(clock, 1, {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:reaffirm"})
    clock[0] += timedelta(seconds=5)
    saved = paper_treasury_actions.apply_paper_treasury_action(root, first)
    assert saved["revision"] == 2 and saved["report"]["financial_head"] == initial["report"]["financial_head"]
    old = copy.deepcopy(first)
    old.update(request_id="rewind", expected_account_revision=2)
    with pytest.raises(ValueError, match="precedes authoritative"):
        paper_treasury_actions.apply_paper_treasury_action(root, old)


@pytest.mark.parametrize("field", ["owner_id", "mandate_id", "account_id"])
def test_verified_lineage_rejects_treasury_registration_from_foreign_scope(tmp_path, monkeypatch, field):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    source = stored(root)[0]
    changed = copy.deepcopy(source["treasury_state"])
    changed["contract"]["minimum_buffer"] = "50"
    changed["contract"]["liabilities"][0]["amount"] = "250"
    value = request(clock, 1, {"type": "SET_RESERVE", "treasury": changed["contract"], "reason_ref": "review:foreign"})
    value[field] = "foreign-" + field
    # A coherently hash-bound but scope-invalid staged record must not become a
    # verified account state merely because its reserve total is unchanged.
    with ExperimentRegistry(root, store="demo") as registry:
        registration = registry.append("EXPERIMENT", source["id"], {"family": persistent_paper.FAMILY,
            "record_type": "TREASURY_ACTION", "account_id": value["account_id"], "request_id": value["request_id"],
            "request": value, "request_sha256": digest({"request": value, "store": "demo"}),
            "previous_state_id": source["id"], "previous_revision": 1, "consumed_at": clock[0].isoformat(),
            "planned_treasury_sha256": digest(changed)})
        record = {key: copy.deepcopy(item) for key, item in source.items() if key not in ("id", "kind", "parent", "store", "recorded_at")}
        record.update(revision=2, previous_state_id=source["id"], request_id=value["request_id"],
                      decision_as_of=clock[0].isoformat(), treasury_state=changed, treasury_state_sha256=digest(changed))
        registry.append("PORTFOLIO_CHECKPOINT", registration["id"], record)
    with pytest.raises(ValueError, match="scope|mandate|account|treasury"):
        persistent_paper.read_paper_account(root, "review-account")


def decision(at, revision):
    return {"schema": "tradinggym-persistent-paper-decision/1", "request_id": "independent-decision",
        "expected_account_revision": revision, "environment": "paper", "simulation": "FULL_FILL_AT_SUPPLIED_BOOK",
        "as_of": at.isoformat(), "expires_at": (at + timedelta(seconds=30)).isoformat(),
        "mandate": {"owner_id": "review-owner", "mandate_id": "review-mandate", "account_id": "review-account",
            "venue_id": "paper", "quote_asset": "USDT", "max_gross_weight": "1", "max_order_quote": "100",
            "max_total_notional": "100", "max_evidence_age_seconds": 60, "max_quote_age_seconds": 10,
            "allowed_purposes": ["TACTICAL"], "min_horizon_seconds": 60, "max_horizon_seconds": 3600},
        "markets": [{"symbol": "BTCUSDT", "bid": "99", "ask": "100", "bid_size": "100", "ask_size": "100",
            "observed_at": at.isoformat(), "available_at": at.isoformat(), "fee_rate": "0.001"}], "proposals": []}


@pytest.mark.parametrize("status", ["FROZEN", "UNCONFIRMED_DEPOSIT"])
def test_persisted_restriction_stops_decision_before_evidence_or_registration(tmp_path, monkeypatch, status):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    value = request(clock, 1, {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:access"})
    value["facts"]["status"] = status
    restricted = paper_treasury_actions.apply_paper_treasury_action(root, value)
    with pytest.raises(ValueError, match="access unavailable"):
        persistent_paper.persistent_paper_decision(root, decision(clock[0], 2), evidence_root=tmp_path / "absent-evidence")
    assert persistent_paper.read_paper_account(root, "review-account") == restricted and len(stored(root)) == 3


def test_active_access_expiry_is_exact_and_cannot_be_extended_by_historical_retry(tmp_path, monkeypatch):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    value = request(clock, 1, {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:active"})
    value["facts"]["access_expires_at"] = (clock[0] + timedelta(seconds=2)).isoformat()
    active = paper_treasury_actions.apply_paper_treasury_action(root, value)
    clock[0] += timedelta(seconds=2)
    assert paper_treasury_actions.apply_paper_treasury_action(root, value) == active
    with pytest.raises(ValueError, match="access declaration expired"):
        persistent_paper.persistent_paper_decision(root, decision(clock[0], 2), evidence_root=tmp_path / "absent-evidence")
    assert len(stored(root)) == 3


def test_older_active_facts_cannot_supersede_a_newer_known_freeze(tmp_path, monkeypatch):
    root, clock, _ = initialize(tmp_path, monkeypatch)
    operation = {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:access"}
    value = request(clock, 1, operation)
    value["facts"]["status"] = "FROZEN"
    frozen = paper_treasury_actions.apply_paper_treasury_action(root, value)
    stale = request(clock, 2, operation)
    stale["facts"].update(observed_at=AT.isoformat(), known_at=AT.isoformat(), evidence_ref="review:older-active")
    with pytest.raises(ValueError, match="access|facts|chronology|rewind|older"):
        paper_treasury_actions.apply_paper_treasury_action(root, stale)
    assert persistent_paper.read_paper_account(root, "review-account") == frozen


def test_new_decision_cannot_predate_noop_treasury_consumption(tmp_path, monkeypatch):
    from gym.services.research_protocol import ResearchProtocol

    root, clock, _ = initialize(tmp_path, monkeypatch)
    value = request(clock, 1, {"type": "SET_RESERVE", "treasury": opening()["treasury"], "reason_ref": "review:active"})
    clock[0] += timedelta(seconds=5)
    saved = paper_treasury_actions.apply_paper_treasury_action(root, value)
    evidence = tmp_path / "empty-evidence"
    evidence.mkdir()
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock[0]):
        pass
    # The request cutoff is later than the prior intended decision, but earlier
    # than its actual native consumption/publication. No source was known at
    # this replay cutoff that could supply the newly authoritative account.
    with pytest.raises(ValueError, match="precedes|cutoff|history"):
        persistent_paper.persistent_paper_decision(root, decision(AT + timedelta(seconds=2), 2), evidence_root=evidence)
    assert persistent_paper.read_paper_account(root, "review-account") == saved
