"""Declared spot precision survives native closed-bar production and control."""

import copy
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, InstrumentId, iso
from gym.domain.paper_controller import validate_input
from gym.services import experiment_registry, persistent_paper
from gym.services import paper_controller as controller
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as records
from gym.services import paper_market_producer as producer
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START, market_db
from tests.test_paper_controller_contracts import plan
from tests.test_paper_instruments import denominated_account, versioned_opening
from tests.test_paper_market_producer import produce, run
from tests.test_paper_market_producer_source import request


def setup(tmp_path, monkeypatch, asset="USDT", exponent=6):
    clock = [START]
    for module in (persistent_paper, experiment_registry, records, cycles, producer):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = persistent_paper.initialize_paper_account(root, versioned_opening() if asset == "USDT" else denominated_account(asset, exponent))
    symbol = "SOL" + asset
    rows = [BookTop(symbol, START + timedelta(seconds=i * 10), Decimal(100 + i), Decimal(101 + i),
                    Decimal(100), Decimal(100), frozenset()) for i in range(31)]
    db = market_db(tmp_path / "market", rows)
    db.upsert_instrument(InstrumentId.wallex(symbol, "SOL", asset), {},
        {"stepSize": 6, "minQty": "0.001", "minNotional": "5"}, "SYNTHETIC_SOL_TERMS", START - timedelta(hours=1))
    clock[0] = START + timedelta(minutes=5)
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)", (iso(clock[0]),))
    db.c.close()
    value = request(initial["state_id"])
    value.update(schema="tradinggym-paper-market-producer/2", symbols=[symbol], instruments=initial["instruments"])
    controls = plan()
    controls.update(max_cycles=2, max_new_cycles=1, wall_seconds=60, execution_policy="DECLARED_ENTRY_EXIT_V1")
    controls["rolling"]["max_notional_quote"] = "3000"
    if asset != "USDT":
        controls["quote_asset"] = value["mandate"]["quote_asset"] = asset

    async def inline(root, _action, value, **_kwargs):
        return cycles.execute_controller_cycle(root, value["cycle_id"])

    monkeypatch.setattr(controller, "calculate", inline)
    return root, initial, value, controls, clock


def test_native_six_decimal_buy_exit_and_historical_input_retrieval(tmp_path, monkeypatch):
    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    first = produce(root, value, tmp_path)
    assert first["envelope"]["schema"] == "tradinggym-paper-controller-input/3"
    assert first["envelope"]["decision"]["instruments"] == initial["instruments"]
    assert run(root, controls, tmp_path)["state"] == "PAUSED_CYCLE_BUDGET"
    bought = persistent_paper.read_paper_account(root, "case-1")
    asset, = [row for row in bought["report"]["account"]["balances"]
              if row["class"] == "ASSET_AVAILABLE" and row["asset"] == "SOL"]
    assert asset["atomic_exponent"] == 6 and int(asset["quanta"]) > 0
    db = MarketDB(tmp_path / "market" / "market.db")
    for i in range(31, 61):
        price = Decimal(160 - i)
        db.add_book_top(BookTop("SOLUSDT", START + timedelta(seconds=i * 10), price, price + 1,
                              Decimal(100), Decimal(100), frozenset()), "synthetic-new-data")
    clock[0] = START + timedelta(minutes=10)
    db.c.execute("UPDATE collector_publication SET through=?", (iso(clock[0]),))
    db.c.close()
    second_request = {**value, "request_id": "producer-2", "sequence": 2,
                      "expected_account_state_id": bought["state_id"], "expected_account_revision": 2}
    second = produce(root, second_request, tmp_path)
    assert second["native_actions"] == ["SELL_REQUEST"]
    assert run(root, controls, tmp_path)["state"] == "COMPLETED"
    sold = persistent_paper.read_paper_account(root, "case-1")
    assert sold["revision"] == 3
    assert all(lot["open_quanta"] == 0 for lot in sold["report"]["account"]["lots"])
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("historical retrieval acquired new source"))
    assert produce(root, value, tmp_path) == first


@pytest.mark.parametrize("mutation", ["different-fee", "different-contract", "legacy-request", "expired-contract"])
def test_producer_rejects_incompatible_contract_before_registration(tmp_path, monkeypatch, mutation):
    root, initial, value, _, clock = setup(tmp_path, monkeypatch)
    value = copy.deepcopy(value)
    if mutation == "different-fee":
        value["fee_rate"] = "0.002"
    elif mutation == "different-contract":
        value["instruments"][0]["source_ref"] = "different-provenance"
    elif mutation == "legacy-request":
        value.update(schema="tradinggym-paper-market-producer/1", symbols=["BTCUSDT"])
        value.pop("instruments")
    else:
        clock[0] = START + timedelta(days=1)
        value["rights"]["expires_at"] = iso(START + timedelta(days=2))
    with ExperimentRegistry(root, store="demo") as registry:
        before = registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall()
    with pytest.raises(ValueError, match="instrument|fee"):
        produce(root, value, tmp_path)
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall() == before
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_native_envelope_version_cannot_drop_the_pinned_contract(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    envelope = produce(root, value, tmp_path)["envelope"]
    envelope["schema"] = "tradinggym-paper-controller-input/2"
    with pytest.raises(ValueError, match="version"):
        validate_input(envelope)


@pytest.mark.parametrize(("asset", "exponent"), [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_native_quote_producer_and_controller_use_same_denomination(tmp_path, monkeypatch, asset, exponent):
    from tests.test_paper_native_controller import inline
    from tests.test_paper_native_controller import run as run_native
    from tests.test_paper_order_actions import balance

    root, initial, value, controls, clock = setup(tmp_path, monkeypatch, asset, exponent)
    controls["max_cycles"] = 1
    inline(monkeypatch)
    result = run_native(root, controls, value, tmp_path)
    assert result["state"] == "COMPLETED", result
    bought = persistent_paper.read_paper_account(root, "case-1")
    assert bought["report"]["orders"][0]["side"] == "BUY"
    assert bought["report"]["orders"][0]["fills"][0]["fill"]["fee_asset"]["asset"] == asset
    assert balance(bought, asset) < balance(initial, asset)
    assert balance(bought, "SOL") > 0
    assert run_native(root, controls, value, tmp_path)["state"] == "COMPLETED"
    assert persistent_paper.read_paper_account(root, "case-1") == bought
