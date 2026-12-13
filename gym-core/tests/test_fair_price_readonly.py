"""Public fair-price inspection does not initialize or change journal mode."""

import hashlib
import sqlite3
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services.fair_price import FairPriceJournal, fairprice_action
from tests.support import START


def inspect(root):
    at = START + timedelta(seconds=1)
    return fairprice_action(root, "fairprice-read", {"symbol": "BTCUSDT", "as_of": iso(at)}, received_at=at)


@pytest.mark.parametrize("kind", ["missing", "empty", "unsupported"])
def test_public_inspection_refuses_uninitialized_or_unsupported_without_writing(tmp_path, kind):
    path = tmp_path / "fair_price.sqlite3"
    if kind == "empty":
        path.touch()
    elif kind == "unsupported":
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE foreign_data(value TEXT)")
            conn.execute("PRAGMA user_version=1")
    before = {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in tmp_path.iterdir()}
    with pytest.raises(ValueError):
        inspect(tmp_path)
    after = {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in tmp_path.iterdir()}
    assert after == before


def test_public_inspection_preserves_valid_delete_mode_and_read_connection_blocks_writes(tmp_path):
    path = tmp_path / "fair_price.sqlite3"
    with FairPriceJournal(path) as journal:
        journal.record({"ts": iso(START), "prices": {"BTCUSDT": "123.456"}}, received_at=START)
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
    before = path.read_bytes()
    value = inspect(tmp_path)
    assert value["status"] == "FRESH_NON_EXECUTABLE" and value["observed_rate"] == "123.456"
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert path.read_bytes() == before
    with FairPriceJournal(path, readonly=True) as journal:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            journal.conn.execute("CREATE TABLE should_not_exist(value)")
    assert path.read_bytes() == before
