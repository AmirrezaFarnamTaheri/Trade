import sqlite3
from pathlib import Path

import numpy as np
from market_tape import QUERY, iso
from replay import PRIMARY, Tape, available_entries, marketable


def test_extractor_never_uses_a_quote_from_after_the_requested_clock():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE book_top(instrument_id, ts_avail, flags, depth)")
        db.executemany(
            "INSERT INTO book_top VALUES ('wallex:BTCUSDT', ?, '', '[]')",
            [(iso(timestamp),) for timestamp in (89, 99, 101, 103, 116)],
        )
        observed = db.execute(
            QUERY,
            {"start": 100, "end": 116, "step": 15, "instrument": "wallex:BTCUSDT"},
        ).fetchall()
    assert {(t, o): row for t, o, row, *_ in observed} == {
        (100, 0): 2,
        (100, 1): 3,
        (100, 2): 3,
        (115, 0): 4,
        (115, 1): 5,
        (115, 2): 5,
    }


def test_marketable_fill_respects_size_cash_and_price_priority():
    book = np.array([[[100.0, 1.0], [101.0, 2.0]]])
    rules = np.array([[0.01, 0.01, 1.0]])
    quantity, gross = marketable(book, np.array([2.0]), rules, 0.5, cash=100)
    np.testing.assert_allclose(quantity, [0.99])
    np.testing.assert_allclose(gross, [99.49])


def sample_tape(path: Path):
    times = np.arange(600) * 15
    levels = np.zeros((3, len(times), 3, 2, 5, 2))
    levels[..., 0, 0, :] = [99, 20]
    levels[..., 1, 0, :] = [101, 20]
    rules = np.broadcast_to(np.array([0.01, 0.01, 1.0]), (3, len(times), 3))
    ids = np.ones((3, len(times), 3))
    np.savez(
        path, ticks=times, levels=levels, rules=rules, ids=ids, age=np.zeros_like(ids)
    )
    return Tape(path)


def test_future_prices_can_change_returns_but_cannot_change_existing_features(tmp_path):
    tape = sample_tape(tmp_path / "input.npz")
    markets, inds, before = tape.examples(1800)
    k = (markets == 0) & (inds == 240)
    old_return = tape.trade(markets[k], inds[k], 80)["pnl"]
    tape.levels[0, 241:, :, 0, 0, 0] = 100
    _, _, after = tape.examples(1800)
    new_return = tape.trade(markets[k], inds[k], 80)["pnl"]
    np.testing.assert_array_equal(before[k], after[k])
    assert new_return[0] > old_return[0]


def test_base_fee_reduces_sale_quantity_and_quote_fee_reduces_proceeds(tmp_path):
    tape = sample_tape(tmp_path / "input.npz")
    realized = tape.trade(np.array([0]), np.array([240]), 80)
    # 0.79 units bought, and the received-asset fee leaves 0.78 sellable at this lot.
    expected = 0.78 * 99 * (1 - PRIMARY.fee) - 0.79 * 101
    np.testing.assert_allclose(realized["pnl"], [expected])
    assert realized["closed"][0]
    assert not realized["unresolved"][0]


def test_missing_exit_keeps_the_inventory_and_blocks_new_entries(tmp_path):
    tape = sample_tape(tmp_path / "input.npz")
    tape.levels[0, 241:] = 0
    result = tape.trade(np.array([0]), np.array([240]), 80)
    assert result["unresolved"][0]
    assert result["cash_pnl"][0] < -70
    assert -5 < result["pnl"][0] < 0
    assert result["mark_age_seconds"][0] == 3600
    choices = available_entries(
        np.array([0, 0, 1, 1, 1, 1]),
        np.array([240, 500, 300, 400, 450, 451]),
        np.ones(6, dtype=bool),
        {
            "unresolved": np.array([True, False, False, False, False, False]),
            "release": np.array([480, 560, 450, 499, 467, 468]),
        },
    )
    np.testing.assert_array_equal(choices, [True, False, True, False, False, True])
