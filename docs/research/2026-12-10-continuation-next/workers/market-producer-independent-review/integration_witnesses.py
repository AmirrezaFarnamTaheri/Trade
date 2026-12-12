"""Independent producer/account/controller publication and receipt witnesses."""

import copy
from datetime import timedelta

import pytest
from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, InstrumentId, iso
from gym.domain.paper_controller import SCHEMA as CONTROLLER_SCHEMA
from gym.domain.persistent_paper import ACCOUNT_SCHEMA
from gym.services import experiment_registry
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as controllers
from gym.services import paper_market_producer as producer
from gym.services import persistent_paper as accounts
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_inputs import acquire_controller_input
from gym.services.research_protocol import ResearchProtocol
from source_witnesses import START, THROUGH, archive, request


def setup(tmp_path, monkeypatch):
    clock = [START]
    for module in (experiment_registry, accounts, cycles, controllers, producer):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = accounts.initialize_paper_account(root, {"schema": ACCOUNT_SCHEMA,
        "initialization_id": "independent-opening", "owner_id": "owner", "mandate_id": "mandate",
        "account_id": "account", "venue_id": "paper", "quote_asset": "USDT", "opened_at": iso(START),
        "opening_cash": "200", "opening_positions": []})
    archive(tmp_path)
    clock[0] = THROUGH
    value = request()
    value["expected_account_state_id"] = initial["state_id"]
    return root, initial, value, clock


def produce(root, value, tmp_path):
    return producer.produce_paper_controller_input(root, value, market_root=tmp_path / "market",
        evidence_root=tmp_path / "evidence", inbox_root=tmp_path / "inbox")


def execute(root, tmp_path):
    value = {"schema": CONTROLLER_SCHEMA, "controller_id": "independent-controller",
        "producer_id": "review-producer", "owner_id": "owner", "mandate_id": "mandate", "account_id": "account",
        "execution_policy": "DECLARED_ENTRY_EXIT_V1", "max_cycles": 2, "max_new_cycles": 1,
        "wall_seconds": 1, "worker_seconds": 20, "poll_seconds": 1, "source_max_age_seconds": 60,
        "rolling": {"window_seconds": 3600, "max_notional_quote": "100", "max_decisions": 2}}
    plan = controllers.register_plan(root, value, {"inbox_root": str(tmp_path / "inbox"),
        "evidence_root": str(tmp_path / "evidence"), "delivery_root": str(tmp_path / "delivery")}, "demo")
    acquired = acquire_controller_input(tmp_path / "inbox", 1)
    cycle = controllers.acquire_cycle(root, plan, acquired, "demo")
    cycles.execute_controller_cycle(root, cycle["id"])
    return cycles.saved_controller_cycle(root, cycle["id"])


def advance(root, envelope, tmp_path):
    decision = copy.deepcopy(envelope["decision"])
    decision.update(request_id="independent-manual-revision", expected_account_revision=1, proposals=[])
    return accounts.persistent_paper_decision(root, decision, evidence_root=tmp_path / "evidence")


def evidence_rows(tmp_path, at):
    with ResearchProtocol(tmp_path / "evidence", clock=lambda: at) as protocol:
        return protocol.conn.execute("SELECT id,known_at,received_at FROM observations ORDER BY id").fetchall()


def test_native_production_has_no_financial_effect_then_single_consumption_conserves_capital(tmp_path, monkeypatch):
    root, initial, value, clock = setup(tmp_path, monkeypatch)
    output = produce(root, value, tmp_path)
    assert accounts.read_paper_account(root, "account") == initial
    assert output["native_actions"] == ["BUY_REQUEST"]
    assert output["original_bar_clocks"] == {"BTCUSDT": iso(THROUGH)}
    assert output["envelope"]["source_context"]["account_state_id"] == initial["state_id"]
    assert output["financial_account_updated"] is output["funded_authority"] is False
    receipts = evidence_rows(tmp_path, clock[0])
    assert receipts == [(output["observation_ids"][0], iso(THROUGH), iso(THROUGH))]
    completed = execute(root, tmp_path)
    native = accounts.read_paper_account(root, "account")
    assert native["revision"] == 2 and native["report"]["orders"][0]["side"] == "BUY"
    fills = [fill["fill"] for order in native["report"]["orders"] for fill in order["fills"]]
    quote_spent = sum(int(fill["quote_quanta"]) for fill in fills)
    quote_fees = sum(int(fill["fee_quanta"]) for fill in fills)
    available = {row["asset"]: int(row["quanta"]) for row in native["report"]["account"]["balances"]
        if row["class"] == "ASSET_AVAILABLE"}
    assert available["USDT"] + quote_spent + quote_fees == 200000000
    assert available["BTC"] == sum(int(fill["base_quanta"]) for fill in fills)
    clock[0] += timedelta(days=2)
    (root / "autonomous-inputs" / (output["source_snapshot_sha256"] + ".sqlite3")).unlink()
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *_args, **_kw: pytest.fail("repeated effect"))
    cycles.execute_controller_cycle(root, completed["cycle_id"])
    assert accounts.read_paper_account(root, "account") == native
    assert evidence_rows(tmp_path, clock[0]) == receipts


def test_saved_input_delivery_after_expiry_does_not_read_deleted_market_or_refresh_clocks(tmp_path, monkeypatch):
    root, initial, value, clock = setup(tmp_path, monkeypatch)
    with monkeypatch.context() as failure:
        failure.setattr(producer, "publish_controller_input", lambda *_args: (_ for _ in ()).throw(OSError("delivery unavailable")))
        with pytest.raises(OSError, match="delivery unavailable"):
            produce(root, value, tmp_path)
    recorded = producer.read_paper_market_producer(root, value["producer_id"])["records"][0]["result"]
    receipts = evidence_rows(tmp_path, clock[0])
    (tmp_path / "market" / "market.db").unlink()
    clock[0] += timedelta(days=2)
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("historical delivery froze source"))
    replay = produce(root, value, tmp_path)
    assert {key: replay[key] for key in recorded} == recorded
    assert replay["envelope"]["produced_at"] == iso(THROUGH)
    assert accounts.read_paper_account(root, "account") == initial
    assert evidence_rows(tmp_path, clock[0]) == receipts


def test_older_of_two_native_bar_clocks_is_rechecked_at_controller_admission(tmp_path, monkeypatch):
    from decimal import Decimal

    root, initial, value, clock = setup(tmp_path, monkeypatch)
    db = MarketDB(tmp_path / "market" / "market.db")
    db.upsert_instrument(InstrumentId.wallex("ETHUSDT"), {}, {
        "stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"}, "SYNTHETIC_ETH", START)
    for number in [*range(24), 30]:
        at = START + timedelta(seconds=number * 10)
        db.add_book_top(BookTop("ETHUSDT", at, Decimal(20 + number), Decimal(21 + number),
            Decimal(2), Decimal(3), frozenset(), ts_event=at - timedelta(seconds=2),
            ts_recv=at, clock_status="EVENT_CLOCK_PROVEN"), None)
    db.c.close()
    value.update(symbols=["BTCUSDT", "ETHUSDT"], max_bar_age_seconds=61)
    output = produce(root, value, tmp_path)
    assert output["envelope"]["source_context"]["bar_available_at"] == iso(THROUGH - timedelta(minutes=1))
    clock[0] += timedelta(seconds=2)
    result = execute(root, tmp_path)
    assert result["report"]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert "original native closed bar" in result["report"]["reason"]
    assert accounts.read_paper_account(root, "account") == initial


@pytest.mark.parametrize("field", ["producer_id", "account_id"])
def test_producer_result_scope_cannot_differ_from_its_native_registration(tmp_path, monkeypatch, field):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    append = ExperimentRegistry.append

    def altered(self, kind, parent, body):
        if body.get("record_type") == "PRODUCER_RESULT":
            body = {**body, field: "foreign-identity"}
        return append(self, kind, parent, body)

    monkeypatch.setattr(ExperimentRegistry, "append", altered)
    with pytest.raises(ValueError):
        produce(root, value, tmp_path)


@pytest.mark.parametrize("field,new_value", [
    ("market_snapshot_sha256", "e" * 64), ("max_bar_age_seconds", 86400),
    ("bar_available_at", iso(THROUGH + timedelta(seconds=1)))])
def test_published_source_context_is_exactly_bound_to_original_derivation(tmp_path, monkeypatch, field, new_value):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    original = producer._envelope
    calls = []

    def altered(record, observations, published):
        envelope = original(record, observations, published)
        if not calls:
            envelope["source_context"][field] = new_value
            calls.append(True)
        return envelope

    monkeypatch.setattr(producer, "_envelope", altered)
    with pytest.raises(ValueError):
        produce(root, value, tmp_path)


def test_signal_cannot_rebind_to_account_advanced_during_producer_publication(tmp_path, monkeypatch):
    root, initial, value, _ = setup(tmp_path, monkeypatch)
    original = producer._envelope
    advanced = []

    def altered(record, observations, published):
        envelope = original(record, observations, published)
        if not advanced:
            native = advance(root, envelope, tmp_path)
            advanced.append(native)
            envelope["source_context"].update(account_state_id=native["state_id"], account_revision=native["revision"])
        return envelope

    with monkeypatch.context() as fault:
        fault.setattr(producer, "_envelope", altered)
        try:
            produce(root, value, tmp_path)
        except ValueError:
            assert advanced and accounts.read_paper_account(root, "account") == advanced[0]
            return
    assert advanced[0]["revision"] == initial["revision"] + 1
    result = execute(root, tmp_path)
    assert result["report"]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert accounts.read_paper_account(root, "account") == advanced[0]
