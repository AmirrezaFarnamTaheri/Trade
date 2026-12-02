from contextlib import closing
from dataclasses import replace
from datetime import timedelta

import pytest

from gym.adapters.instrument_timeline import InstrumentRealityTimeline
from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.store import MarketDB
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import iso
from tests.support import START

_INSTRUMENT = "wallex:BTCUSDT"
_BASE = InstrumentRealityBundle(
    _INSTRUMENT, "DEFAULT", "ACTIVE", "epoch-1", AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6),
    START, None, START, "initial",
)


def test_replay_timeline_distinguishes_effective_and_known_clocks(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    later = START + timedelta(hours=2)
    future = replace(_BASE, market_status="HALTED", known_from=later, source_ref="revision")
    with closing(db.c):
        base_id = record_instrument_reality(db.c, _BASE)
        original = InstrumentRealityTimeline.capture(db.c, _INSTRUMENT, "DEFAULT")
        revision_id = record_instrument_reality(db.c, future)
        record_instrument_reality(db.c, replace(future, account_tier="VIP", source_ref="other-tier"))
        updated = InstrumentRealityTimeline.capture(db.c, _INSTRUMENT, "DEFAULT")

    early = updated.select(effective_at=START, known_at=later - timedelta(microseconds=1))
    revised = updated.select(effective_at=START, known_at=later)
    assert early.bundle == _BASE and early.digest == base_id
    assert revised.bundle == future and revised.digest == revision_id
    assert original.select(effective_at=START, known_at=later) == early
    assert not updated.select(effective_at=START, known_at=START - timedelta(seconds=1)).declared


def test_ambiguous_or_superseded_vintages_do_not_silently_fall_back(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    later = START + timedelta(hours=1)
    with closing(db.c):
        old = record_instrument_reality(db.c, _BASE)
        db.c.execute("UPDATE instrument_reality_vintages SET superseded_known_at=? WHERE vintage_id=?", (iso(later), old))
        expired = InstrumentRealityTimeline.capture(db.c, _INSTRUMENT, "DEFAULT")
        for status in ("CLOSED", "HALTED"):
            record_instrument_reality(db.c, replace(_BASE, market_status=status, known_from=later, source_ref=status))
        ambiguous = InstrumentRealityTimeline.capture(db.c, _INSTRUMENT, "DEFAULT")

    result = expired.select(effective_at=START, known_at=later)
    assert result.declared and result.bundle is None
    assert ambiguous.select(effective_at=START, known_at=START).bundle == _BASE
    with pytest.raises(ValueError, match="ambiguous bitemporal"):
        ambiguous.select(effective_at=START, known_at=later)
