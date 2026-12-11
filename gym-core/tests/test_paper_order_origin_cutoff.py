"""Exercise the production order-origin query against an actual append-only SQLite journal."""

import json
import sqlite3
from contextlib import closing

import pytest

from gym.domain.persistent_paper import FAMILY
from gym.domain.strategy import digest
from gym.services.experiment_registry import RegistryEventView
from gym.services.experiment_registry_schema import SCHEMA
from gym.services.paper_order_records import order_origin


class Journal(RegistryEventView):
    """Minimal storage seam: native schema, SQL and canonical body identities."""

    store = "demo"

    def __init__(self, conn):
        self.conn = conn
        conn.executescript(SCHEMA)

    def append(self, body):
        body = {"kind": "EXPERIMENT", "store": self.store, **body}
        key = digest(body)
        self.conn.execute("INSERT INTO events(id,kind,parent,body) VALUES(?,?,?,?)",
                          (key, body["kind"], None, json.dumps(body)))
        return key


def admission(request_id, **changes):
    return {"family": FAMILY, "record_type": "ORDER_ACTION", "account_id": "case-1",
            "request_id": request_id, "request": {"operation": {"type": "ADMIT"}},
            "order_contract": {"order_id": "order-1"}, **changes}


@pytest.fixture
def journal():
    with closing(sqlite3.connect(":memory:")) as conn:
        yield Journal(conn)


def test_later_duplicate_origin_does_not_invalidate_historical_state(journal):
    origin = journal.append(admission("original"))
    state = journal.append({"family": FAMILY, "record_type": "ACCOUNT_STATE", "account_id": "case-1", "revision": 3})
    journal.append(admission("later-inconsistent"))
    assert order_origin(journal, "case-1", "order-1", through_state_id=state)["id"] == origin
    with pytest.raises(ValueError, match="one native explicit admission"):
        order_origin(journal, "case-1", "order-1")


def test_duplicate_within_historical_cutoff_is_rejected(journal):
    journal.append(admission("original"))
    journal.append(admission("earlier-inconsistent"))
    state = journal.append({"family": FAMILY, "record_type": "ACCOUNT_STATE", "account_id": "case-1", "revision": 3})
    with pytest.raises(ValueError, match="one native explicit admission"):
        order_origin(journal, "case-1", "order-1", through_state_id=state)


def test_future_origin_and_unknown_cutoff_are_rejected(journal):
    state = journal.append({"family": FAMILY, "record_type": "ACCOUNT_STATE", "account_id": "case-1", "revision": 3})
    journal.append(admission("future"))
    for cutoff in (state, "0" * 64):
        with pytest.raises(ValueError, match="one native explicit admission"):
            order_origin(journal, "case-1", "order-1", through_state_id=cutoff)


def test_other_account_or_store_does_not_create_origin_conflict(journal):
    origin = journal.append(admission("original"))
    journal.append(admission("other-account", account_id="foreign"))
    journal.append(admission("other-store", store="live"))
    state = journal.append({"family": FAMILY, "record_type": "ACCOUNT_STATE", "account_id": "case-1", "revision": 3})
    assert order_origin(journal, "case-1", "order-1", through_state_id=state)["id"] == origin
    assert order_origin(journal, "case-1", "order-1")["id"] == origin


def test_cutoff_must_be_state_of_same_account_and_store(journal):
    journal.append(admission("original"))
    for changes in ({"account_id": "foreign"}, {"store": "live"}, {"record_type": "ORDER_ACTION"}):
        state = journal.append({"family": FAMILY, "record_type": "ACCOUNT_STATE", "account_id": "case-1",
                                "revision": 3, **changes})
        with pytest.raises(ValueError, match="one native explicit admission"):
            order_origin(journal, "case-1", "order-1", through_state_id=state)


def test_cutoff_body_must_match_its_immutable_identity(journal):
    journal.append(admission("original"))
    body = {"kind": "PORTFOLIO_CHECKPOINT", "store": "demo", "family": FAMILY,
            "record_type": "ACCOUNT_STATE", "account_id": "case-1", "revision": 3}
    false_id = "f" * 64
    journal.conn.execute("INSERT INTO events(id,kind,parent,body) VALUES(?,?,?,?)",
                         (false_id, body["kind"], None, json.dumps(body)))
    with pytest.raises(ValueError, match="digest/store mismatch"):
        order_origin(journal, "case-1", "order-1", through_state_id=false_id)
