"""B1: one decision-time snapshot for the replay and forward adapters.

The plan asks for five captured inputs — a late first receipt, a correction only a later decision can
see, a bar that cannot yet be observed competing in the same window, a missing quote and an observed
zero-volume bar — plus digest equality when both callers receive the same inputs.
"""

from datetime import timedelta
from decimal import Decimal

from gym.adapters.candle_reader import load_candle_observations
from gym.adapters.decision_snapshot import resolve_decision_snapshot
from gym.adapters.store import MarketDB
from gym.domain.forecasts.market_snapshot import (
    GAP_BAR_NOT_CLOSED,
    GAP_INSTRUMENT_UNKNOWN,
    GAP_INSUFFICIENT_FEATURES,
    GAP_LATE_FIRST_RECEIPT,
    GAP_MISSING_BAR,
    GAP_MISSING_QUOTE,
    GAP_REVISED_AFTER_CUTOFF,
    GAP_STALE_QUOTE,
    GAP_UNKNOWN_VOLUME,
    InputPolicy,
)
from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services.data_portal import DataPortal
from tests.support import START

HOUR = timedelta(hours=1)


def _db(tmp_path, name):
    db = MarketDB(tmp_path / name)
    db.c.execute(
        "insert or replace into instruments(instrument_id,venue,symbol,base,quote,kind,names)"
        " values(?,?,?,?,?,?,?)",
        ("wallex:BTCUSDT", "wallex", "BTCUSDT", "BTC", "USDT", "SPOT", "{}"),
    )
    db.c.commit()
    return db


def _bar(close="100", *, t=None, volume="2"):
    return {"t": START if t is None else t, **{k: Decimal(close) for k in "ohlc"},
            "v": None if volume is None else Decimal(volume)}


def _quote(db, at, *, bid="100", ask="101", flags=""):
    db.c.execute(
        "insert into book_top(instrument_id,ts_event,ts_avail,bid,ask,bid_qty,ask_qty,depth_ref,flags)"
        " values(?,?,?,?,?,?,?,?,?)",
        ("wallex:BTCUSDT", None, iso(at), bid, ask, "1", "1", None, flags),
    )
    db.c.commit()


def _snapshot(db, cutoff, *, policy=None, since=None):
    return resolve_decision_snapshot(
        db.c, slot_key=iso(cutoff), venue="wallex", symbol="BTCUSDT", resolution="1h",
        cutoff=cutoff, policy=policy, since=START - timedelta(days=1) if since is None else since,
        until=cutoff,
    )


def test_the_decision_cutoff_is_inclusive_in_both_adapters(tmp_path):
    """A revision archived exactly at the cutoff is knowledge the decision had."""
    db = _db(tmp_path, "inclusive.db")
    try:
        at = START + timedelta(minutes=2)
        db.upsert_candles("BTCUSDT", "1h", [_bar("100")], at)
        portal = DataPortal(db)
        assert [bar.close for bar in load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=at)] == [Decimal(100)]
        forward = portal.venue_candles("BTCUSDT", "1h", START, at, as_of=at)
        assert [row["c"] for row in forward] == [Decimal(100)], "the forward adapter uses the same inclusive rule"
        assert load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=at - timedelta(microseconds=1)) == []
    finally:
        db.c.close()


def test_a_late_first_receipt_does_not_become_earlier_knowledge(tmp_path):
    db = _db(tmp_path, "late.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_bar("100")], START + 3 * HOUR)
        _quote(db, START + 3 * HOUR - timedelta(seconds=30))
        early = _snapshot(db, START + HOUR + timedelta(minutes=30))
        assert early.bars == ()
        assert GAP_MISSING_BAR in early.gap_reasons
        assert early.historical_eligible is False

        late = _snapshot(db, START + 3 * HOUR)
        assert [bar.close for bar in late.bars] == [Decimal(100)]
        assert late.bars[0].ts_avail == START + HOUR, "availability stays the scheduled bar close"
        assert late.bars[0].late_first_receipt is True
        assert GAP_LATE_FIRST_RECEIPT in late.gap_reasons
        assert late.historical_eligible is True, "a late receipt is reported, not fatal"
    finally:
        db.c.close()


def test_a_later_correction_is_invisible_to_an_earlier_decision(tmp_path):
    db = _db(tmp_path, "correction.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_bar("101")], START + 2 * HOUR)
        db.upsert_candles("BTCUSDT", "1h", [_bar("111")], START + 4 * HOUR)
        _quote(db, START + 2 * HOUR + timedelta(seconds=10))

        earlier = _snapshot(db, START + 2 * HOUR)
        assert [bar.close for bar in earlier.bars] == [Decimal(101)]
        assert earlier.bars[0].revision_count == 1
        assert GAP_REVISED_AFTER_CUTOFF not in earlier.gap_reasons

        repeat = _snapshot(db, START + 2 * HOUR)
        assert earlier.snapshot_id == repeat.snapshot_id, "the same cut resolves identically on repeat"

        _quote(db, START + 4 * HOUR - timedelta(seconds=10))
        later = _snapshot(db, START + 4 * HOUR)
        assert [bar.close for bar in later.bars] == [Decimal(111)], "a later correction may serve a later decision"
        assert later.bars[0].revision_count == 2
        assert GAP_REVISED_AFTER_CUTOFF in later.gap_reasons
        assert earlier.snapshot_id != later.snapshot_id
    finally:
        db.c.close()


def test_a_still_forming_bar_is_excluded_and_reported(tmp_path):
    """A bar the venue served before its close must not compete for the current slot."""
    db = _db(tmp_path, "forming.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_bar("100")], START + timedelta(minutes=30))
        _quote(db, START + timedelta(minutes=45) - timedelta(seconds=10))
        snapshot = _snapshot(db, START + timedelta(minutes=45))
        assert snapshot.bars == (), "a forming bar is never a decision input"
        assert GAP_BAR_NOT_CLOSED in snapshot.gap_reasons
        assert GAP_MISSING_BAR in snapshot.gap_reasons
        assert snapshot.abstention() == GAP_MISSING_BAR
    finally:
        db.c.close()


def test_a_missing_quote_abstains_instead_of_borrowing_one(tmp_path):
    db = _db(tmp_path, "noquote.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_bar("100")], START + HOUR)
        snapshot = _snapshot(db, START + 2 * HOUR)
        assert snapshot.quote is None
        assert GAP_MISSING_QUOTE in snapshot.gap_reasons
        assert snapshot.historical_eligible is False
        assert snapshot.abstention() == GAP_MISSING_QUOTE
    finally:
        db.c.close()


def test_a_stale_quote_blocks_the_decision(tmp_path):
    db = _db(tmp_path, "stale.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_bar("100")], START + HOUR)
        _quote(db, START + timedelta(minutes=5))
        policy = InputPolicy(max_quote_age_s=120)
        snapshot = _snapshot(db, START + 2 * HOUR, policy=policy)
        assert snapshot.quote is not None, "a stale quote is reported, not discarded"
        assert GAP_STALE_QUOTE in snapshot.gap_reasons
        assert snapshot.historical_eligible is False
        assert snapshot.abstention() == GAP_STALE_QUOTE
    finally:
        db.c.close()


def test_observed_zero_volume_differs_from_unknown_volume(tmp_path):
    zero = _db(tmp_path, "zero.db")
    try:
        zero.upsert_candles("BTCUSDT", "1h", [_bar("100", volume="0")], START + HOUR)
        _quote(zero, START + 2 * HOUR - timedelta(seconds=10))
        snapshot = _snapshot(zero, START + 2 * HOUR)
        assert snapshot.bars[0].volume == Decimal(0)
        assert snapshot.bars[0].volume_known is True, "an observed zero is knowledge"
        assert GAP_UNKNOWN_VOLUME not in snapshot.gap_reasons
        assert snapshot.feature_availability["volume"] is True

        # `upsert_candles` stringifies every field, so an unknown volume has to be archived as a real
        # SQL NULL: `str(None)` would become the text "None" and would not mean "never observed".
        unknown = _db(tmp_path, "unknown.db")
        unknown.c.execute(
            "insert into candle_vintages(instrument_id,resolution,t,o,h,l,c,v,fetched_at)"
            " values(?,?,?,?,?,?,?,?,?)",
            ("wallex:BTCUSDT", "1h", iso(START), "100", "100", "100", "100", None,
             iso(START + HOUR)),
        )
        unknown.c.commit()
        _quote(unknown, START + 2 * HOUR - timedelta(seconds=10))
        blind = _snapshot(unknown, START + 2 * HOUR)
        assert blind.bars[0].volume is None
        assert blind.bars[0].volume_known is False
        assert GAP_UNKNOWN_VOLUME in blind.gap_reasons, "unknown activity is never reported as zero"
        assert blind.feature_availability["volume"] is False
        assert GAP_INSUFFICIENT_FEATURES in blind.gap_reasons, "the volume feature is unavailable, so the gap is blocking"
        assert blind.historical_eligible is False
        assert _snapshot(unknown, START + 2 * HOUR, policy=InputPolicy(require_volume_known=True)).abstention() \
            == GAP_UNKNOWN_VOLUME
    finally:
        zero.c.close()
        unknown.c.close()


def test_an_unverified_instrument_is_named_in_the_report(tmp_path):
    db = _db(tmp_path, "unknownmirror.db")
    try:
        snapshot = resolve_decision_snapshot(
            db.c, slot_key=iso(START), venue="wallex", symbol="NOPEUSDT", resolution="1h", cutoff=START + HOUR,
        )
        assert snapshot.bars == ()
        assert snapshot.quote is None
        assert snapshot.gap_reasons == (GAP_INSTRUMENT_UNKNOWN,)
        assert snapshot.historical_eligible is False
    finally:
        db.c.close()


def test_both_adapters_resolve_the_same_bars_for_the_same_cutoff(tmp_path):
    db = _db(tmp_path, "parity.db")
    try:
        for index, close in enumerate(("100", "101", "102")):
            db.upsert_candles("BTCUSDT", "1h", [_bar(close, t=START + index * HOUR)], START + 4 * HOUR)
        db.upsert_candles("BTCUSDT", "1h", [_bar("999", t=START + HOUR)], START + 6 * HOUR)
        cutoff = START + 5 * HOUR

        replay = [(bar.ts_start, bar.open, bar.high, bar.low, bar.close, bar.volume, bar.revision_received_at)
                  for bar in load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=cutoff)
                  if bar.ts_start < cutoff]
        forward = [(row["t"], row["o"], row["h"], row["l"], row["c"], row["v"], row["fetched_at"])
                   for row in DataPortal(db).venue_candles("BTCUSDT", "1h", START - HOUR, cutoff, as_of=cutoff)]

        assert replay == forward, "both adapters must resolve the same captured inputs identically"
        assert digest(replay) == digest(forward)
        assert [row[4] for row in forward] == [Decimal(100), Decimal(101), Decimal(102)], \
            "at this cutoff the correction to the second slot is not yet visible"

        later = START + 6 * HOUR
        replay_later = [(bar.ts_start, bar.close) for bar in
                        load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=later)
                        if bar.ts_start < later]
        forward_later = [(row["t"], row["c"]) for row in
                         DataPortal(db).venue_candles("BTCUSDT", "1h", START - HOUR, later, as_of=later)]
        assert replay_later == forward_later, "both adapters agree at the later cutoff too"
        assert forward_later[1] == (START + HOUR, Decimal(999)), \
            "a later decision sees the correction, and both adapters agree on it"
    finally:
        db.c.close()
