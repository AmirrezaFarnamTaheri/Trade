"""The producer that feeds the pilot's readiness contract from the real forecast, or refuses.

`commands.paper_pilot` polls `<cohort>/inputs/<slot>.json`; `scripts/produce_pilot_input.py` writes
it. These tests drive the real producer against a temporary market journal built from the shared
`tests.support` factories, then hand the frozen payload to the real `run_receipt`, so the assertion
that matters is arithmetic: the pilot reconciles what the producer sized.

The refusals are asserted the way a scheduler will see them — a named status, its own exit code and
one JSON object on stdout, with no input file left behind.
"""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from gym.commands.paper_pilot import run_receipt
from gym.domain.model import InstrumentId, parse_ts
from scripts.produce_pilot_input import STATUS_EXIT_CODES, input_path, main, produce
from tests.support import market_db, quote

SLOT = date(2026, 12, 3)
START = datetime(2026, 12, 3, tzinfo=UTC)
CUTOFF_MINUTES = 10
CUTOFF = START + timedelta(minutes=CUTOFF_MINUTES)
QUOTE_AT = CUTOFF - timedelta(seconds=30)
OPENING_CASH = Decimal("10000")
BARS = 160                       # enough closed daily bars for the sleeve warmup to price a target
BID = Decimal("102090")
ASK = Decimal("102100")
MARK = Decimal("102095")
SPEC = {"stepSize": 8, "minQty": "0.0001", "minNotional": "5"}


def _close(index):
    """One rising daily close, with enough wiggle for the sleeve signal to price a target."""
    return Decimal(70000) + Decimal(200 * index) + Decimal(100 * (index % 4))


def _market(tmp_path, *, quote_at=QUOTE_AT, bars=BARS, quotes=True, spec=SPEC):
    """Build the fixture journal and return its path: one instrument, daily closes, one top of book."""
    rows = [quote(quote_at, BID, ASK)] if quotes else []
    db = market_db(tmp_path, rows)
    try:
        db.upsert_instrument(
            InstrumentId.wallex("BTCUSDT"), {}, spec, "fixture", START - timedelta(days=bars + 1),
        )
        minute = quote_at.replace(second=0, microsecond=0)
        db.upsert_candles("BTCUSDT", "1min", [
            {"t": minute, "o": MARK, "h": MARK, "l": MARK, "c": MARK, "v": 1000},
        ], fetched_at=START)
        if bars:
            db.upsert_candles("BTCUSDT", "1d", [
                {"t": START - timedelta(days=bars - i), "o": _close(i), "h": _close(i) + 1,
                 "l": _close(i) - 1, "c": _close(i), "v": 100}
                for i in range(bars)
            ], fetched_at=START)
    finally:
        db.c.close()
    return tmp_path / "market.db"


def test_a_healthy_decision_produces_a_payload_the_pilot_reconciles(tmp_path):
    journal = _market(tmp_path)
    cohort = tmp_path / "paper-pilot"

    outcome = produce(market_db=journal, cohort=cohort, slot=SLOT,
                      cutoff_minutes=CUTOFF_MINUTES, opening_cash=OPENING_CASH)

    assert (outcome.status, outcome.exit_code) == ("PRODUCED", 0)
    frozen = input_path(cohort, SLOT)
    assert json.loads(frozen.read_text(encoding="utf-8")) == outcome.payload, \
        "the file holds exactly the payload that was reported"

    payload = outcome.payload
    assert payload["slot"] == SLOT.isoformat()
    assert payload["symbol"] == "BTCUSDT" and payload["venue"] == "wallex"
    assert payload["observed_at"] == QUOTE_AT.isoformat(timespec="microseconds").replace("+00:00", "Z")
    assert payload["observed_at"] < payload["cutoff"]
    assert Decimal(payload["mark"]) == MARK and Decimal(payload["bid"]) == BID
    order, = payload["orders"]
    assert order["side"] == "BUY"
    assert Decimal(order["ask"]) == ASK and Decimal(order["bid"]) == BID
    assert Decimal(order["quantity"]) > 0

    # The configuration identity is recorded, and both halves are digests of the real inputs.
    configuration = payload["configuration"]
    assert configuration["engine"] == "REFERENCE_SPOT_V1"
    assert len(configuration["engine_digest"]) == 64
    assert len(configuration["configuration_sha256"]) == 64
    assert configuration["configuration"]["policy"]["max_gross_weight"] == 0.95
    assert Decimal(payload["forecast"]["weights"]["BTCUSDT"]) > 0
    assert Decimal(payload["forecast"]["target_units"]["BTCUSDT"]) > 0

    # The pilot itself accepts it: one marketable buy that settles, and the receipt reconciles.
    result = run_receipt(tmp_path / "slots" / SLOT.isoformat(), payload,
                         parse_ts(payload["observed_at"]) + timedelta(seconds=5))

    assert result["status"] == "RECONCILED"
    assert result["slot"] == SLOT.isoformat()
    settled, = result["orders"]
    assert settled["status"] == "SETTLED"
    assert settled["filled_quanta"] > 0 and settled["unfilled_quanta"] == 0
    assert result["fees"]["valuation_mark_quote"] == payload["mark"]


def test_a_stale_quote_is_refused_with_its_named_reason(tmp_path):
    journal = _market(tmp_path, quote_at=START)  # 600s old at the 10 minute cutoff

    outcome = produce(market_db=journal, cohort=tmp_path / "paper-pilot", slot=SLOT,
                      cutoff_minutes=CUTOFF_MINUTES, max_quote_age_s=120)

    assert outcome.status == "STALE_QUOTE"
    assert outcome.exit_code == STATUS_EXIT_CODES["STALE_QUOTE"] != 0
    assert "120s budget" in outcome.reason
    assert outcome.payload is None
    assert not input_path(tmp_path / "paper-pilot", SLOT).exists(), "a refusal writes no payload"


def test_a_stale_quote_exits_non_zero_with_one_json_object_on_stdout(tmp_path, capsys):
    journal = _market(tmp_path, quote_at=START)

    code = main(["--db", str(journal), "--data", str(tmp_path), "--slot", SLOT.isoformat(),
                 "--cutoff-minutes", str(CUTOFF_MINUTES), "--max-quote-age-s", "120"])

    printed = json.loads(capsys.readouterr().out)
    assert code == STATUS_EXIT_CODES["STALE_QUOTE"] != 0
    assert printed["status"] == "STALE_QUOTE"
    assert printed["exit_code"] == code and printed["reason"]
    assert not input_path(tmp_path / "paper-pilot", SLOT).exists()


def test_a_second_run_for_the_same_slot_does_not_overwrite_and_reports_that(tmp_path):
    journal = _market(tmp_path)
    cohort = tmp_path / "paper-pilot"

    first = produce(market_db=journal, cohort=cohort, slot=SLOT)
    assert first.status == "PRODUCED"
    frozen = input_path(cohort, SLOT)
    before = frozen.read_bytes()

    second = produce(market_db=journal, cohort=cohort, slot=SLOT)

    assert second.status == "INPUT_ALREADY_EXISTS"
    assert second.exit_code == STATUS_EXIT_CODES["INPUT_ALREADY_EXISTS"] != 0
    assert str(frozen) in second.reason
    assert second.payload is None
    assert frozen.read_bytes() == before, "the slot's frozen input is never rewritten"
    assert json.loads(frozen.read_text(encoding="utf-8")) == first.payload


def test_missing_quotes_are_refused(tmp_path):
    journal = _market(tmp_path, quotes=False)

    outcome = produce(market_db=journal, cohort=tmp_path / "paper-pilot", slot=SLOT)

    assert outcome.status == "MISSING_QUOTE"
    assert outcome.exit_code == STATUS_EXIT_CODES["MISSING_QUOTE"] != 0
    assert "no uncrossed two-sided quote" in outcome.reason
    assert not input_path(tmp_path / "paper-pilot", SLOT).exists()


def test_a_slot_the_reference_forecast_cannot_price_is_refused_as_empty(tmp_path):
    journal = _market(tmp_path, bars=0)  # a live book and a mark, but no closed daily bar

    outcome = produce(market_db=journal, cohort=tmp_path / "paper-pilot", slot=SLOT)

    assert outcome.status == "EMPTY_FORECAST"
    assert outcome.exit_code == STATUS_EXIT_CODES["EMPTY_FORECAST"] != 0
    assert outcome.payload is None
    assert not input_path(tmp_path / "paper-pilot", SLOT).exists()


def test_a_journal_without_venue_rules_cannot_be_sized(tmp_path):
    journal = _market(tmp_path, spec={})  # an instrument row without stepSize/minQty/minNotional

    outcome = produce(market_db=journal, cohort=tmp_path / "paper-pilot", slot=SLOT)

    assert outcome.status == "MISSING_VENUE_RULES"
    assert outcome.exit_code == STATUS_EXIT_CODES["MISSING_VENUE_RULES"] != 0
    assert not input_path(tmp_path / "paper-pilot", SLOT).exists()


def test_every_named_status_has_its_own_exit_code():
    refusals = [code for status, code in STATUS_EXIT_CODES.items() if status != "PRODUCED"]

    assert 0 not in refusals, "a refusal is never a success exit"
    assert len(set(refusals)) == len(refusals) == len(STATUS_EXIT_CODES) - 1, \
        "two statuses that shared a code could not be told apart by the scheduler"
