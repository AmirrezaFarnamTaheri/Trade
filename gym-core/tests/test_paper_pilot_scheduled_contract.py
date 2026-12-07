"""C2: the *ordinary scheduled invocation* honours the paper-pilot slot contract end to end.

The scheduled task starts ``python -m gym.commands.paper_pilot --data <root> --cutoff-minutes N``, so
every test here drives ``commands.paper_pilot.main([...])`` with exactly those arguments and lets the
command itself poll ``<cohort>/inputs/<slot>.json``, apply the cutoff, store the slot result and
publish it. Nothing of that flow is re-implemented in this file.

The only thing injected is the clock: ``main`` reads ``datetime.now(UTC)`` and sleeps through
``time.sleep``, so the module's ``datetime``/``time`` bindings are monkeypatched (no source edit, no
real sleeping) and the sleeper advances the fake clock by the requested interval.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.api.desk import _paper_operations
from gym.commands import paper_pilot
from gym.commands.paper_pilot import SCOPE, _demo
from gym.services.scheduled_job_gate import INPUT_UNAVAILABLE

SLOT_DATE = datetime(2026, 3, 2, tzinfo=UTC)
SLOT = SLOT_DATE.date().isoformat()
COHORT = "paper-pilot"
CUTOFF_MINUTES = 10
CUTOFF = SLOT_DATE + timedelta(minutes=CUTOFF_MINUTES)


def _frozen_clock(monkeypatch, now):
    """Inject the job's own clock and its sleeper; return the mutable ``{"now": ...}`` state."""
    state = {"now": now}
    real_datetime = paper_pilot.datetime

    class FrozenDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return state["now"] if tz is None else state["now"].astimezone(tz)

    class FrozenTime:
        @staticmethod
        def sleep(seconds):
            state["now"] = state["now"] + timedelta(seconds=seconds)

    monkeypatch.setattr(paper_pilot, "datetime", FrozenDatetime)
    monkeypatch.setattr(paper_pilot, "time", FrozenTime)
    return state


def _write_input(tmp_path, payload):
    """Deliver the required receipt where the scheduled poll looks for it."""
    path = tmp_path / COHORT / "inputs" / f"{SLOT}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _slot_root(data):
    return data / COHORT / "slots" / SLOT


def _stored(data):
    return json.loads((_slot_root(data) / "result.json").read_text(encoding="utf-8"))


def _latest(data):
    return json.loads((data / COHORT / "latest.json").read_text(encoding="utf-8"))


def _scheduled_argv(data):
    return ["--data", str(data), "--slot", SLOT, "--cutoff-minutes", str(CUTOFF_MINUTES)]


def test_an_on_time_input_decides_the_slot_and_reaches_the_desk(tmp_path, monkeypatch, capsys):
    """Scenario 1: a receipt inside the window is decided on, stored under the slot and published."""
    state = _frozen_clock(monkeypatch, SLOT_DATE)
    _write_input(tmp_path, _demo(SLOT, SLOT_DATE))
    # The receipt is picked up one minute after its observation, well inside the ten-minute cutoff.
    state["now"] = SLOT_DATE + timedelta(minutes=1)

    assert paper_pilot.main(_scheduled_argv(tmp_path)) == 0
    result = json.loads(capsys.readouterr().out)

    assert result["status"] == "RECONCILED"
    assert result["slot"] == SLOT
    assert result["quote_age_seconds"] == 60.0
    # Both demo orders settle, each in the two halves the fill policy declares; the BUY fee is taken
    # in base (Wallex `fee_mode="received"`) and the SELL fee in quote.
    assert [(row["status"], row["fills"]) for row in result["orders"]] == [("SETTLED", 2), ("SETTLED", 2)]
    assert [row["fee_asset"] for row in result["orders"]] == ["BTC", "USDT"]
    assert Decimal(result["statement"]["nav_marked"]) == Decimal("1019.67")
    assert result["statement"]["reconciliation_state"] == "RECONCILED"

    # Stored under the slot, and the same record is the one published for the desk.
    assert _stored(tmp_path)[SLOT] == result
    assert _latest(tmp_path) == {**result, "slot": SLOT}

    # Desk-visible projection: the published slot, its job status and the statement it carries.
    projection = _paper_operations(tmp_path / "live" / "runs")
    assert projection["slot"] == SLOT
    assert projection["job_status"] == "RECONCILED"
    assert projection["statement"]["nav_marked"] == result["statement"]["nav_marked"]
    assert projection["statement"]["reconciliation_state"] == "RECONCILED"
    assert Decimal(projection["statement"]["posted_fees_total_quote"]) == Decimal("0.33")

    # The decision has a real ledger behind it.
    assert (_slot_root(tmp_path) / "ledger.sqlite3").is_file()
    assert (_slot_root(tmp_path) / "accepted.json").is_file()


def test_a_receipt_after_the_cutoff_and_a_missing_receipt_both_record_a_missed_slot(
    tmp_path, monkeypatch, capsys
):
    """Scenario 2: nothing is decided late; the slot is named MISSED with its reason and no effect."""
    late_data = tmp_path / "late-input"
    state = _frozen_clock(monkeypatch, CUTOFF + timedelta(minutes=1))
    _write_input(late_data, _demo(SLOT, SLOT_DATE))

    # A missed slot is still a delivered decision, so the command exits zero.
    assert paper_pilot.main(_scheduled_argv(late_data)) == 0
    late = json.loads(capsys.readouterr().out)

    assert late["state"] == "MISSED"
    assert late["reason"] == INPUT_UNAVAILABLE
    assert late["slot_key"] == SLOT
    # The late file was seen and digested, just not decided on.
    assert late["receipt_sha256"] is not None
    assert late["decided_at"] == (CUTOFF + timedelta(minutes=1)).isoformat()
    # No economic effect and nothing accepted for a later resume.
    assert not (_slot_root(late_data) / "ledger.sqlite3").exists()
    assert not (_slot_root(late_data) / "accepted.json").exists()
    assert "orders" not in late and "statement" not in late

    assert _stored(late_data)[SLOT] == late
    assert _latest(late_data) == {**late, "slot": SLOT}
    assert _paper_operations(late_data / "live" / "runs")["job_status"] == "MISSED"

    # The other late case: no receipt ever appears. The job waits to the cutoff, then misses.
    empty_data = tmp_path / "no-input"
    state = _frozen_clock(monkeypatch, SLOT_DATE)

    assert paper_pilot.main(_scheduled_argv(empty_data)) == 0
    empty = json.loads(capsys.readouterr().out)

    assert (empty["state"], empty["reason"], empty["receipt_sha256"]) == ("MISSED", INPUT_UNAVAILABLE, None)
    assert empty["decided_at"] == CUTOFF.isoformat()
    assert empty["waited_seconds"] == CUTOFF_MINUTES * 60.0
    assert state["now"] == CUTOFF
    assert not (_slot_root(empty_data) / "ledger.sqlite3").exists()
    assert not (_slot_root(empty_data) / "accepted.json").exists()
    assert _stored(empty_data)[SLOT] == empty


def test_a_restart_then_retry_of_the_same_slot_posts_exactly_one_economic_effect(tmp_path, monkeypatch, capsys):
    """Scenario 3: interruption after the ledger effect, before publication, then the same slot again."""
    state = _frozen_clock(monkeypatch, SLOT_DATE + timedelta(minutes=1))
    _write_input(tmp_path, _demo(SLOT, SLOT_DATE))

    executions = {"count": 0}
    real_run_receipt = paper_pilot.run_receipt
    real_publish_latest = paper_pilot.publish_latest

    def counting_run_receipt(*args, **kwargs):
        executions["count"] += 1
        return real_run_receipt(*args, **kwargs)

    def failing_publish_latest(*args, **kwargs):
        raise OSError("disk full: latest.json was not published")

    monkeypatch.setattr(paper_pilot, "run_receipt", counting_run_receipt)
    monkeypatch.setattr(paper_pilot, "publish_latest", failing_publish_latest)
    argv = _scheduled_argv(tmp_path)

    with pytest.raises(OSError, match="not published"):
        paper_pilot.main(argv)

    # The fills are posted and the slot result is durable; only the publication failed.
    ledger = FinancialStore(_slot_root(tmp_path) / "ledger.sqlite3")
    first = _stored(tmp_path)[SLOT]
    committed = ledger.verify()
    sequence = ledger.scope_sequence(SCOPE)
    assert first["status"] == "RECONCILED"
    assert [row["fills"] for row in first["orders"]] == [2, 2]
    assert executions["count"] == 1
    assert not (tmp_path / COHORT / "latest.json").exists()

    # Restart: the scheduled task runs the same slot again, now able to publish.
    monkeypatch.setattr(paper_pilot, "publish_latest", real_publish_latest)
    state["now"] = SLOT_DATE + timedelta(minutes=2)
    assert paper_pilot.main(argv) == 0
    retried = json.loads(capsys.readouterr().out)

    # No second fill set: the run resumed its stored result instead of re-executing the decision,
    # and the ledger's sequence did not advance at all.
    assert executions["count"] == 1
    assert ledger.scope_sequence(SCOPE) == sequence
    assert [row["fills"] for row in retried["orders"]] == [2, 2]
    # The stored result is the first one, and the ledger verifies to the same receipt.
    assert retried == first == _stored(tmp_path)[SLOT]
    assert ledger.verify() == committed
    assert _latest(tmp_path) == {**first, "slot": SLOT}


def test_the_entry_point_cannot_express_a_rule_revision(tmp_path):
    """Scenario 4: the stale-rule refusal is unreachable from the scheduled invocation.

    ``services.scheduled_job_gate.apply_rule_change`` refuses a change whose ``expected_version`` is
    not the current one (``STALE_RULE_VERSION``), but ``main`` has no flag, no receipt field and no
    stored revision to name one, so a stale revision cannot be expressed here -- and therefore
    cannot be refused here. The gap is recorded rather than faked.
    """
    with pytest.raises(SystemExit) as exit_info:
        paper_pilot.main(["--data", str(tmp_path), "--slot", SLOT, "--rule-version", "2"])

    # argparse rejects the option outright: the entry point carries no revision at all.
    assert exit_info.value.code == 2
    assert list(tmp_path.iterdir()) == []

    pytest.skip(
        "GAP: paper_pilot.main exposes only --data/--slot/--cutoff-minutes/--demo/--fill-policy/"
        "--max-quote-age-s/--expect-configuration-hash/--expect-engine-digest. The two identity "
        "flags name a producer configuration and an engine build (identity_refusal: "
        "INPUT_IDENTITY_MISMATCH/INPUT_IDENTITY_ABSENT), not a rule revision, so a scheduled run "
        "still names no revision and services.scheduled_job_gate.apply_rule_change "
        "(STALE_RULE_VERSION) is unreachable from it. Unknown options such as --rule-version are "
        "refused by argparse with exit code 2. Refusing a stale revision through this entry point "
        "needs a seam that does not exist yet."
    )
