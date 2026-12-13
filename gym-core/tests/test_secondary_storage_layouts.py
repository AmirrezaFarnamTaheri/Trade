"""Reject substituted journal guards before changing the underlying database."""
import sqlite3
from contextlib import closing

import pytest

from gym.services.external_journal import ExternalJournal
from gym.services.fair_price import FairPriceJournal
from gym.services.holdout_ledger import HoldoutLedger
from gym.services.offline_review_journal import OfflineReviewJournal
from gym.services.probe_budget import ProbeBudgetBook
from gym.services.trial_ledger import TrialLedger
from gym.services.venue_facts import VenueFactsJournal


@pytest.mark.parametrize("owner,trigger,table", [
    (ExternalJournal, "external_orders_no_update", "external_order_events"),
    (VenueFactsJournal, "venue_facts_no_update", "venue_facts"),
    (lambda path: ProbeBudgetBook(path, total_loss_limit="100", quote_asset="USDT"),
     "probe_limits_no_update", "probe_limits"),
    (OfflineReviewJournal, "ticket_previews_no_update", "ticket_previews"),
    (lambda path: TrialLedger(path.parent), "trial_no_update", "trial_attempts"),
    (FairPriceJournal, "fairprice_immutable", "observations"),
    (HoldoutLedger, "looks_no_update", "looks"),
])
def test_replaced_guard_is_rejected_without_journal_mode_change(tmp_path, owner, trigger, table):
    path = tmp_path / ("trial_ledger.sqlite3" if table == "trial_attempts" else "journal.db")
    owner(path).conn.close()
    replace_guard(path, trigger, table)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        owner(path).conn.close()
    assert path.read_bytes() == before


def replace_guard(path, trigger, table):
    with closing(sqlite3.connect(path)) as db:
        db.execute(f"DROP TRIGGER {trigger}")
        db.execute(f"CREATE TRIGGER {trigger} BEFORE UPDATE ON {table} BEGIN SELECT 1; END")
        db.commit()
        assert db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"


@pytest.mark.parametrize("owner,reader,trigger,table", [
    (OfflineReviewJournal, lambda path: OfflineReviewJournal(path, read_only=True),
     "ticket_previews_no_update", "ticket_previews"),
    (FairPriceJournal, lambda path: FairPriceJournal(path, readonly=True),
     "fairprice_immutable", "observations"),
    (HoldoutLedger, lambda path: HoldoutLedger(path, read_only=True),
     "looks_no_update", "looks"),
])
def test_read_only_inspection_rejects_replaced_guard(tmp_path, owner, reader, trigger, table):
    path = tmp_path / "journal.db"
    owner(path).conn.close()
    replace_guard(path, trigger, table)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        reader(path).conn.close()
    assert path.read_bytes() == before
