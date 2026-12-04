"""The market store must bound its WAL file even though publisher autocheckpoint is off."""

from pathlib import Path

from gym.adapters.store import MarketDB

LIMIT_BYTES = 268_435_456


def _journal_size_limit(db: MarketDB) -> int:
    return int(db.c.execute("PRAGMA journal_size_limit").fetchone()[0])


def test_publisher_connection_bounds_the_journal(tmp_path: Path) -> None:
    path = tmp_path / "market.db"
    MarketDB(path).c.close()  # a publication writer attaches to a current writable store
    db = MarketDB(path, publication_writer=True)
    try:
        assert int(db.c.execute("PRAGMA wal_autocheckpoint").fetchone()[0]) == 0
        assert _journal_size_limit(db) == LIMIT_BYTES
    finally:
        db.c.close()


def test_general_writable_connection_bounds_the_journal(tmp_path: Path) -> None:
    db = MarketDB(tmp_path / "market.db")
    try:
        assert _journal_size_limit(db) == LIMIT_BYTES
    finally:
        db.c.close()
