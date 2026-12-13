"""Correction boundaries: fresh path safety and canonical writer lock order."""

import sqlite3
import threading

import pytest
from gym.services import paper_market_producer as producer
from gym.services._journal_lock import journal_lock
from integration_witnesses import produce, setup


def test_fresh_source_cannot_acquire_a_linked_market_directory(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    source, moved = tmp_path / "market", tmp_path / "real-market"
    source.rename(moved)
    source.symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError, match="link"):
        produce(root, value, tmp_path)
    assert producer.read_paper_market_producer(root, value["producer_id"])["records"] == []


def test_producer_publication_does_not_invert_the_canonical_writer_lock_order(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    holding_file, start_database = threading.Event(), threading.Event()
    writer_result, writers, timers = [], [], []
    verify, current = producer._verify_report, producer._require_current_record

    def writer():
        # This is the canonical file-lock -> SQLite transaction order. The
        # witness acquires and rolls back a local write transaction only; it
        # does not append any financial record or call an external account.
        try:
            with journal_lock(root / "persistent-paper"):
                holding_file.set()
                assert start_database.wait(2)
                connection = sqlite3.connect(root / "experiments.sqlite3", timeout=0.25)
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.rollback()
                    writer_result.append("ACQUIRED")
                finally:
                    connection.close()
        except (sqlite3.Error, OSError, AssertionError) as error:
            writer_result.append(type(error).__name__ + ": " + str(error))

    def after_report(record, report):
        verify(record, report)
        if not writers:
            thread = threading.Thread(target=writer, daemon=True)
            writers.append(thread)
            thread.start()
            assert holding_file.wait(2)
            # A correction can avoid calling the public account reader inside
            # the SQLite transaction, or acquire the canonical file lock
            # first. Either correction allows this delayed writer to finish.
            timer = threading.Timer(0.1, start_database.set)
            timers.append(timer)
            timer.start()

    def current_record(registry, record):
        if registry.conn.in_transaction and writers:
            start_database.set()
        return current(registry, record)

    monkeypatch.setattr(producer, "_verify_report", after_report)
    monkeypatch.setattr(producer, "_require_current_record", current_record)
    try:
        produce(root, value, tmp_path)
    finally:
        start_database.set()
        for timer in timers:
            timer.cancel()
        for thread in writers:
            thread.join(2)
    assert writer_result == ["ACQUIRED"], writer_result
