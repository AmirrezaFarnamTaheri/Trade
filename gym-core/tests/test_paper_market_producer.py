"""Current native data -> actual native strategy -> exact canonical controller."""

import asyncio
import copy
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB
from gym.domain.bars import BarSpec
from gym.domain.model import BookTop, InstrumentId, iso, now_utc
from gym.services import experiment_registry, persistent_paper
from gym.services import paper_controller as controller
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as records
from gym.services import paper_market_producer as producer
from gym.services.paper_controller_inputs import publish_controller_input
from tests.support import START, market_db
from tests.test_paper_controller_contracts import plan
from tests.test_paper_market_producer_source import request, source
from tests.test_persistent_paper import decision, opening


def setup(tmp_path, monkeypatch):
    clock = [START]
    for module in (persistent_paper, experiment_registry, records, cycles, producer):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = persistent_paper.initialize_paper_account(root, opening())
    _, clock[0] = source(tmp_path)
    value = request(initial["state_id"])
    controls = plan()
    controls.update(max_cycles=2, max_new_cycles=1, wall_seconds=60, execution_policy="DECLARED_ENTRY_EXIT_V1")
    controls["rolling"]["max_notional_quote"] = "3000"

    async def inline(root, _action, value, **_kwargs):
        return cycles.execute_controller_cycle(root, value["cycle_id"])

    monkeypatch.setattr(controller, "calculate", inline)
    return root, initial, value, controls, clock


def produce(root, value, tmp_path):
    return producer.produce_paper_controller_input(root, value, market_root=tmp_path / "market",
        evidence_root=tmp_path / "evidence", inbox_root=tmp_path / "inbox")


def run(root, value, tmp_path):
    return asyncio.run(controller.run_paper_controller(root, value, inbox_root=tmp_path / "inbox",
        evidence_root=tmp_path / "evidence", delivery_root=tmp_path / "delivery"))


def test_native_buy_then_new_closed_bar_exit_preserves_account_and_original_receipts(tmp_path, monkeypatch):
    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    first = produce(root, value, tmp_path)
    assert first["native_actions"] == ["BUY_REQUEST"]
    assert first["envelope"]["source_context"]["account_state_id"] == initial["state_id"]
    assert first["envelope"]["decision"]["markets"][0]["available_at"] == iso(clock[0])
    assert run(root, controls, tmp_path)["state"] == "PAUSED_CYCLE_BUDGET"
    bought = persistent_paper.read_paper_account(root, "case-1")
    assert bought["revision"] == 2 and bought["report"]["orders"][0]["side"] == "BUY"
    market = MarketDB(tmp_path / "market" / "market.db")
    try:
        for i in range(31, 61):
            price = Decimal(160 - i)
            market.add_book_top(BookTop("BTCUSDT", START + timedelta(seconds=i * 10), price, price + 1,
                Decimal(100), Decimal(100), frozenset()), "synthetic-new-data")
        clock[0] = START + timedelta(minutes=10)
        market.c.execute("UPDATE collector_publication SET through=?", (iso(clock[0]),))
    finally:
        market.c.close()
    next_value = {**value, "request_id": "producer-2", "sequence": 2,
                  "expected_account_state_id": bought["state_id"], "expected_account_revision": 2}
    second = produce(root, next_value, tmp_path)
    assert second["native_actions"] == ["SELL_REQUEST"]
    assert second["source_snapshot_sha256"] != first["source_snapshot_sha256"]
    assert run(root, controls, tmp_path)["state"] == "COMPLETED"
    sold = persistent_paper.read_paper_account(root, "case-1")
    assert sold["revision"] == 3 and sold["report"]["orders"][0]["side"] == "SELL"
    assert all(lot["open_quanta"] == 0 for lot in sold["report"]["account"]["lots"])
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("historical retry reread changed market"))
    assert produce(root, value, tmp_path) == first
    assert persistent_paper.read_paper_account(root, "case-1") == sold


def test_producer_signal_cannot_silently_adopt_a_new_account_revision(tmp_path, monkeypatch):
    root, _, value, controls, clock = setup(tmp_path, monkeypatch)
    produce(root, value, tmp_path)
    manual = decision()
    manual.update(as_of=iso(clock[0]), expires_at=iso(clock[0] + timedelta(minutes=5)))
    manual["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    changed = persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence")
    controls["max_cycles"] = 1
    outcome = run(root, controls, tmp_path)
    assert outcome["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    detail = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    assert "changed canonical capital" in detail["report"]["reason"]
    assert persistent_paper.read_paper_account(root, "case-1") == changed


def test_new_computation_receipt_does_not_refresh_an_old_closed_bar(tmp_path, monkeypatch):
    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    value["max_bar_age_seconds"] = 1
    produced = produce(root, value, tmp_path)
    clock[0] += timedelta(seconds=2)
    controls["max_cycles"] = 1
    outcome = run(root, controls, tmp_path)
    assert outcome["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert produced["original_bar_clocks"]["BTCUSDT"] == iso(START + timedelta(minutes=5))


def test_native_producer_bytes_are_verified_before_admission(tmp_path, monkeypatch):
    root, initial, value, controls, _ = setup(tmp_path, monkeypatch)
    output = produce(root, value, tmp_path)
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    envelope = copy.deepcopy(output["envelope"])
    envelope["decision"]["proposals"][0]["target_weight"] = "0.1"
    publish_controller_input(tmp_path / "inbox", envelope)
    controls["max_cycles"] = 1
    result = run(root, controls, tmp_path)
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_frozen_source_damage_is_not_ignored_by_new_admission(tmp_path, monkeypatch):
    root, initial, value, controls, _ = setup(tmp_path, monkeypatch)
    result = produce(root, value, tmp_path)
    (root / "autonomous-inputs" / (result["source_snapshot_sha256"] + ".sqlite3")).write_bytes(b"corrupt")
    controls["max_cycles"] = 1
    outcome = run(root, controls, tmp_path)
    assert outcome["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_producer_requires_new_bar_and_exact_request_identity(tmp_path, monkeypatch):
    root, initial, value, _, _ = setup(tmp_path, monkeypatch)
    first = produce(root, value, tmp_path)
    assert produce(root, value, tmp_path) == first
    with pytest.raises(ValueError, match="different inputs"):
        produce(root, {**value, "fee_rate": "0.01"}, tmp_path)
    with pytest.raises(ValueError, match="new closed bar"):
        produce(root, {**value, "request_id": "unearned-next", "sequence": 2}, tmp_path)
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def current_inputs(tmp_path):
    root = tmp_path / "account"
    declaration = {**opening(), "opened_at": iso(now_utc())}
    initial = persistent_paper.initialize_paper_account(root, declaration)
    observed = now_utc()
    end = BarSpec("1min").bucket(observed)
    start = end - timedelta(minutes=5)
    # This operation creates a new, explicitly synthetic archive. Existing
    # provider data and evidence receipts are never edited to appear current.
    rows = [BookTop("BTCUSDT", start + timedelta(seconds=i * 10), Decimal(100 + i),
                    Decimal(101 + i), Decimal(100), Decimal(100), frozenset()) for i in range(31)]
    rows.append(BookTop("BTCUSDT", observed, Decimal(131), Decimal(132), Decimal(100), Decimal(100), frozenset()))
    market = market_db(tmp_path / "market", rows, preset_at=start - timedelta(hours=1))
    market.upsert_instrument(InstrumentId.wallex("BTCUSDT"), {},
        {"stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"}, "SYNTHETIC_PRODUCER_TERMS", start)
    market.c.execute("INSERT INTO collector_publication VALUES(1,?)", (iso(observed),))
    market.c.close()
    value = request(initial["state_id"])
    value["rights"]["expires_at"] = iso(observed + timedelta(days=1))
    value["max_bar_age_seconds"] = value["publication_max_age_seconds"] = 180
    value["mandate"]["max_quote_age_seconds"] = 180
    return root, value, observed, end


def test_actual_clock_producer_input_is_consumed_by_the_real_isolated_worker(tmp_path):
    root, value, observed, end = current_inputs(tmp_path)
    produced = produce(root, value, tmp_path)
    controls = plan()
    controls.update(max_cycles=1, wall_seconds=60, worker_seconds=30, execution_policy="DECLARED_ENTRY_EXIT_V1")
    outcome = run(root, controls, tmp_path)
    assert outcome["state"] == "COMPLETED", outcome
    final = persistent_paper.read_paper_account(root, "case-1")
    assert final["revision"] == 2 and final["report"]["orders"][0]["side"] == "BUY"
    assert produced["original_bar_clocks"] == {"BTCUSDT": iso(end)}
    assert produced["envelope"]["decision"]["markets"][0]["available_at"] == iso(observed)
