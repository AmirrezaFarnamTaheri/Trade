"""C2 step 1: the ordinary paper job binds the receipt's configuration identity and refuses a foreign one.

The job already waits for `inputs/<slot>.json` until a cutoff and either decides or records a missed
slot. What it did not do was (a) carry the producer's own identity and cutoff into the published slot
result and (b) refuse an input that was produced against a different configuration. These tests pin
both, and pin that a refusal leaves the ledger untouched and is *recorded* as the slot's result
instead of raising a bare traceback. The identity is only ever reported as found: an input that
carries none is accepted (when nothing is expected) and reported as absent, never defaulted.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.commands.paper_pilot import (
    _demo,
    identity_refusal,
    input_identity,
    main,
    run_receipt,
    store_slot_result,
)

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = AT.date().isoformat()
CONFIGURATION = "c0ffee" * 6
ENGINE = "beefcafe" * 8
CUTOFF = "2026-12-04T00:10:00+00:00"
IDENTIFIED = {"configuration_hash": CONFIGURATION, "engine_digest": ENGINE, "cutoff": CUTOFF}


def tomorrow():
    day = datetime.now(UTC).date() + timedelta(days=1)
    return day.isoformat(), datetime.combine(day, datetime.min.time(), tzinfo=UTC)


def seeded_slot(tmp_path, slot, start):
    """A slot whose ledger already holds one reconciled run, so a refusal can be shown to touch nothing."""
    root = tmp_path / "paper-pilot" / "slots" / slot
    assert run_receipt(root, _demo(slot, start), start)["status"] == "RECONCILED"
    return root, FinancialStore(root / "ledger.sqlite3")


def refused_through_the_cli(tmp_path, capsys, *, identity, args):
    """Write a receipt for the next slot, run the CLI at it, and return the recorded slot result."""
    slot, start = tomorrow()
    receipt = tmp_path / "paper-pilot" / "inputs" / f"{slot}.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps({**_demo(slot, start), **identity}), encoding="utf-8")
    root, ledger = seeded_slot(tmp_path, slot, start)
    before = ledger.verify()
    assert main(["--data", str(tmp_path), "--slot", slot, *args]) == 1
    printed = json.loads(capsys.readouterr().out)
    stored = json.loads((root / "result.json").read_text(encoding="utf-8"))[slot]
    assert stored == printed, "the refusal must be the slot's durable result and what the CLI printed"
    assert ledger.verify() == before, "a refused input posts no ledger effect"
    assert not (root / "accepted.json").exists(), "a refused input must not be frozen as this slot's input"
    return stored


def test_an_identified_input_is_accepted_and_its_identity_is_stored(tmp_path):
    root = tmp_path / "slots" / SLOT
    payload = {**_demo(SLOT, AT), **IDENTIFIED}
    result = run_receipt(root, payload, AT, expected_identity={"configuration_hash": CONFIGURATION})
    assert result["status"] == "RECONCILED"
    assert result["statement"]["reconciliation_state"] == "RECONCILED"
    identity = result["input_identity"]
    assert identity["state"] == "IDENTIFIED"
    assert identity["configuration_hash"] == CONFIGURATION
    assert identity["configuration_hash_key"] == "configuration_hash"
    assert identity["engine_digest"] == ENGINE
    assert identity["engine_digest_key"] == "engine_digest"
    assert identity["observed_at"] == AT.isoformat()
    assert identity["cutoff"] == CUTOFF
    assert identity["cutoff_key"] == "cutoff"
    assert identity["received_at"] == AT.isoformat()
    store_slot_result(root, SLOT, result)
    on_disk = json.loads((root / "result.json").read_text(encoding="utf-8"))
    assert on_disk[SLOT]["input_identity"] == identity


def test_a_payload_without_identity_is_accepted_and_reported_as_absent(tmp_path):
    assert input_identity(_demo(SLOT, AT), AT)["state"] == "ABSENT", "the fixture carries no identity"
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT)
    assert result["status"] == "RECONCILED"
    identity = result["input_identity"]
    assert identity["state"] == "ABSENT"
    assert identity["configuration_hash"] is None and identity["configuration_hash_key"] is None
    assert identity["engine_digest"] is None and identity["engine_digest_key"] is None
    assert identity["cutoff"] is None and identity["cutoff_key"] is None
    assert identity["observed_at"] == AT.isoformat()


def test_the_other_supported_spellings_and_nested_producer_blocks_are_read():
    top = input_identity({**_demo(SLOT, AT), "config_sha256": "s1", "engine_sha256": "e1"}, AT)
    assert (top["configuration_hash"], top["configuration_hash_key"]) == ("s1", "config_sha256")
    assert (top["engine_digest"], top["engine_digest_key"]) == ("e1", "engine_sha256")
    nested = input_identity({**_demo(SLOT, AT), "provenance": {"config_hash": "s2", "engine_digest": "e2"}}, AT)
    assert nested["configuration_hash_key"] == "provenance.config_hash"
    assert nested["engine_digest_key"] == "provenance.engine_digest"
    assert nested["configuration_hash"] == "s2"


@pytest.mark.parametrize("declared", [None, "", "  "])
def test_a_blank_identity_is_absent_rather_than_a_plausible_default(declared):
    payload = {**_demo(SLOT, AT), "configuration_hash": declared, "engine_digest": None}
    identity = input_identity(payload, AT)
    assert identity["state"] == "ABSENT"
    assert identity["configuration_hash"] is None
    assert identity_refusal(payload, AT, {"configuration_hash": CONFIGURATION})["reason"] == "INPUT_IDENTITY_ABSENT"


def test_a_mismatched_configuration_is_refused_without_a_ledger_effect(tmp_path, capsys):
    stored = refused_through_the_cli(
        tmp_path, capsys, identity={"configuration_hash": "produced-against-other"},
        args=["--expect-configuration-hash", "declared-now"])
    assert stored["status"] == "REFUSED"
    assert stored["reason"] == "INPUT_IDENTITY_MISMATCH"
    assert stored["identity_field"] == "configuration_hash"
    assert stored["expected_identity"] == {"configuration_hash": "declared-now"}
    assert stored["input_identity"]["configuration_hash"] == "produced-against-other"
    assert stored["ledger_effect"] == "NONE"


def test_an_input_carrying_no_identity_is_refused_when_one_is_expected(tmp_path, capsys):
    stored = refused_through_the_cli(tmp_path, capsys, identity={},
                                     args=["--expect-engine-digest", "engine-built-now"])
    assert stored["status"] == "REFUSED"
    assert stored["reason"] == "INPUT_IDENTITY_ABSENT"
    assert stored["identity_field"] == "engine_digest"
    assert stored["expected_identity"] == {"engine_digest": "engine-built-now"}
    assert stored["input_identity"]["state"] == "ABSENT"
    assert stored["input_identity"]["engine_digest"] is None
    assert stored["ledger_effect"] == "NONE"


def test_run_receipt_refuses_before_the_store_is_opened(tmp_path):
    root = tmp_path / "slots" / SLOT
    assert run_receipt(root, {**_demo(SLOT, AT), "configuration_hash": "one"}, AT)["status"] == "RECONCILED"
    ledger = FinancialStore(root / "ledger.sqlite3")
    before = ledger.verify()
    refusal = run_receipt(root, {**_demo(SLOT, AT), "configuration_hash": "two"}, AT,
                          expected_identity={"configuration_hash": "one"})
    assert refusal["status"] == "REFUSED" and refusal["reason"] == "INPUT_IDENTITY_MISMATCH"
    assert ledger.verify() == before
    assert identity_refusal({**_demo(SLOT, AT), "config_hash": "one"}, AT,
                            {"configuration_hash": "one"}) is None


def test_a_refused_engine_digest_is_refused_even_when_the_configuration_matches(tmp_path):
    root = tmp_path / "slots" / SLOT
    assert run_receipt(root, {**_demo(SLOT, AT), **IDENTIFIED}, AT)["status"] == "RECONCILED"
    ledger = FinancialStore(root / "ledger.sqlite3")
    before = ledger.verify()
    refusal = run_receipt(root, {**_demo(SLOT, AT), **IDENTIFIED}, AT, expected_identity={
        "configuration_hash": CONFIGURATION, "engine_digest": "another-engine"})
    assert refusal["status"] == "REFUSED"
    assert refusal["reason"] == "INPUT_IDENTITY_MISMATCH"
    assert refusal["identity_field"] == "engine_digest"
    assert ledger.verify() == before


def test_an_undeclared_expectation_refuses_nothing(tmp_path):
    assert identity_refusal(_demo(SLOT, AT), AT, None) is None
    assert identity_refusal(_demo(SLOT, AT), AT, {}) is None
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT, expected_identity=None)
    assert result["status"] == "RECONCILED"
