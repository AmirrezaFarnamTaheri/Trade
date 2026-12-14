"""Adjudicated arithmetic/time cases; source authenticity is deliberately not assumed."""
import copy
import json
import sqlite3
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services.research_observations import EvidenceUnavailable, reconcile_evidence
from gym.services.research_protocol import ResearchProtocol
from tests.support import START


def fact(value="100", source="issuer", **changes):
    return {
        "source_id": source, "series": "holder-cashflow", "subject": "synthetic-equity",
        "kind": "FUNDAMENTAL", "unit": "USD", "value": value,
        "published_at": START.isoformat(), "revision_at": None, "measured_at": START.isoformat(),
        "evidence": {
            "reporting_context": {"taxonomy": "synthetic-example", "concept": "HolderDistributableCashFlow",
                                  "period_start": (START - timedelta(days=365)).isoformat(),
                                  "period_end": START.isoformat(), "basis": "DURATION", "dimensions": {"scope": "equity-holders"}},
            "measure": {"kind": "MONEY", "currency": "USD", "scale": 0},
            "document": {"uri": "urn:tradinggym:synthetic:cashflow", "sha256": "a" * 64,
                         "locator": "fixture:cash-flow-1", "authority": "ISSUER"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE"],
                       "basis": "Synthetic test fixture; no real source entitlement asserted", "expires_at": None},
            "revision": 0, "supersedes": [], "status": "ACTIVE",
            "expires_at": (START + timedelta(days=30)).isoformat(),
        }, **changes,
    }


def reference(row):
    return {key: row[key] for key in ("source_id", "series", "subject", "kind", "unit")}


def add(ledger, row):
    return ledger.ingest_observations({"observations": [row]})["imported_ids"][0]


def revision(row, parent, at, **changes):
    result = copy.deepcopy(row)
    result["revision_at"] = at.isoformat()
    result["evidence"].update(revision=1, supersedes=[parent])
    result.update(changes)
    return result


def test_source_chain_restatement_beats_late_old_receipt_and_keeps_history(tmp_path):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(hours=1)
        restatement = add(ledger, revision(row, original, clock["at"], value="70"))
        clock["at"] += timedelta(hours=1)
        assert add(ledger, row) == original  # importing the old file late does not rewrite it
        selected = ledger.resolve_observation(reference(row), clock["at"])
        assert selected["observation"]["value"] == "70"
        assert selected["observation"]["observation_id"] == restatement
        assert ledger.observation(reference(row), START)["value"] == "100"
        history = ledger.observation_history(reference(row), clock["at"])["rows"]
        assert len(history) == 2 and history[0]["received_at"].startswith(START.date().isoformat())
        with pytest.raises(sqlite3.IntegrityError):
            ledger.conn.execute("DELETE FROM observations")


@pytest.mark.parametrize("value", ["100", "100.000"])
def test_equal_material_corroboration_does_not_invent_supersession(tmp_path, value):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(seconds=1)
        corroboration = copy.deepcopy(row)
        corroboration["value"] = value
        corroboration["evidence"]["document"]["locator"] = "fixture:alternate-copy"
        copy_id = add(ledger, corroboration)
        historical = ledger.resolve_observation(reference(row), START)
        assert historical["status"] == "AVAILABLE_DECLARED"
        assert historical["observation"]["observation_id"] == original
        current = ledger.resolve_observation(reference(row), clock["at"])
        assert set(current["observation"]["corroborating_ids"]) == {original, copy_id}
        assert len(ledger.observation_history(reference(row), START)["rows"]) == 1
        assert not historical["funded_authority"] and not historical["rights_verified"]


@pytest.mark.parametrize("value", ["100", "70"])
def test_explicit_restatement_still_blocks_the_original_at_consumption(tmp_path, value):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(seconds=1)
        restatement = add(ledger, revision(row, original, clock["at"], value=value))
        result = ledger.resolve_observation(reference(row), START)
        assert result["reason"] == "SUPERSEDED_AT_CONSUMPTION"
        assert set(result["related_ids"]) == {original, restatement}
        assert result["observation"] is None


def test_foreign_revision_cannot_override_trusted_chain_and_sources_must_reconcile(tmp_path):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(hours=1)
        add(ledger, revision(row, original, clock["at"], value="70"))
        foreign = fact("999", source="unrelated-feed")
        forged = revision(foreign, original, clock["at"])
        forged["evidence"]["revision"] = 99
        with pytest.raises(ValueError, match="cannot cross"):
            add(ledger, forged)
        assert ledger.conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 2
        add(ledger, foreign)
        result = reconcile_evidence(ledger, [reference(row), reference(foreign)], clock["at"])
        assert result["reason"] == "CROSS_SOURCE_CONFLICT" and result["value"] is None
        assert ledger.observation(reference(row), clock["at"])["value"] == "70"
        assert not result["rights_verified"] and not result["source_authenticity_verified"]


def test_equal_vintage_conflict_is_never_decided_by_receipt_time_or_hash(tmp_path):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        del row["evidence"]  # legacy observations retain safe syntax, not the unsafe tie-break
        first = add(ledger, row)
        clock["at"] += timedelta(minutes=1)
        other = add(ledger, {**row, "value": "120"})
        with pytest.raises(EvidenceUnavailable, match="CONFLICTING_EVIDENCE"):
            ledger.observation(reference(row), clock["at"])
        assert ledger.observation(reference(row), START)["value"] == "100"
        screen = ledger.screen({"source_id": row["source_id"], "series": row["series"], "kind": row["kind"],
                                "unit": row["unit"], "as_of": clock["at"].isoformat(), "descending": True,
                                "limit": 10, "max_age_seconds": 86400})
        assert screen["rows"] == []
        assert set(screen["quarantined_subjects"][0]["observation_ids"]) == {first, other}


def test_public_reconstruction_does_not_backdate_installation_receipt(tmp_path):
    clock = {"at": START + timedelta(days=1)}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        add(ledger, row)
        assert ledger.observation_history(reference(row), START)["rows"] == []
        public = ledger.resolve_observation(reference(row), START, availability="PUBLIC_INFORMATION")
        assert public["status"] == "AVAILABLE_DECLARED"
        assert public["observation"]["received_at"] > public["as_of"]
        assert not public["source_authenticity_verified"]


@pytest.mark.parametrize("field,reason", [("evidence", "EXPIRED_EVIDENCE"), ("rights", "EXPIRED_USAGE_RIGHTS")])
def test_expiry_is_checked_at_consumption_not_just_historical_cutoff(tmp_path, field, reason):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        target = row["evidence"] if field == "evidence" else row["evidence"]["rights"]
        target["expires_at"] = (START + timedelta(hours=1)).isoformat()
        add(ledger, row)
        clock["at"] += timedelta(hours=1)
        result = ledger.resolve_observation(reference(row), START)
        assert result["reason"] == reason and result["observation"] is None
        # Audit reconstruction at the old time remains separately available.
        assert len(ledger.observation_history(reference(row), START)["rows"]) == 1


def test_withdrawal_invalidates_consumption_but_preserves_original_history(tmp_path):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(hours=1)
        withdrawn = revision(row, original, clock["at"])
        withdrawn["evidence"]["status"] = "WITHDRAWN"
        add(ledger, withdrawn)
        assert ledger.resolve_observation(reference(row), START)["reason"] == "WITHDRAWN_EVIDENCE"
        assert ledger.resolve_observation(reference(row), clock["at"])["reason"] == "WITHDRAWN_EVIDENCE"
        assert ledger.observation(reference(row), START)["value"] == "100"


def test_conflicting_branches_require_explicit_reconciliation_not_highest_revision(tmp_path):
    clock = {"at": START}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        row = fact()
        original = add(ledger, row)
        clock["at"] += timedelta(hours=1)
        left = add(ledger, revision(row, original, clock["at"], value="70"))
        right_row = revision(row, original, clock["at"], value="80")
        right_row["evidence"]["revision"] = 99
        right = add(ledger, right_row)
        assert ledger.resolve_observation(reference(row), clock["at"])["reason"] == "CONFLICTING_EVIDENCE"
        clock["at"] += timedelta(hours=1)
        resolution = revision(row, left, clock["at"], value="75")
        resolution["evidence"].update(revision=100, supersedes=[left, right])
        add(ledger, resolution)
        assert ledger.resolve_observation(reference(row), clock["at"])["observation"]["value"] == "75"


@pytest.mark.parametrize("path,value", [
    (("value",), "NaN"), (("value",), True),
    (("evidence", "measure", "currency"), "EUR"),
    (("evidence", "measure", "scale"), True),
    (("evidence", "rights", "status"), "true"),
    (("evidence", "rights", "uses"), "RESEARCH_READ"),
    (("evidence", "document", "sha256"), "not-a-hash"),
    (("evidence", "document", "uri"), "file:///private/secret"),
    (("evidence", "reporting_context", "basis"), "INSTANT"),
    (("evidence", "revision"), True),
    (("evidence", "status"), "WITHDRAWN"),
])
def test_invalid_metadata_rejects_the_whole_batch_atomically(tmp_path, path, value):
    row = fact()
    target = row
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        with pytest.raises(ValueError):
            ledger.ingest_observations({"observations": [fact(source="other"), row]})
        assert ledger.conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 0


def test_rights_and_reporting_context_cannot_be_inferred(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        row = fact()
        row["evidence"]["rights"]["status"] = "UNKNOWN"
        add(ledger, row)
        assert ledger.resolve_observation(reference(row), START)["reason"] == "USAGE_RIGHTS_UNAVAILABLE"
        other = fact(source="other")
        other["evidence"]["reporting_context"]["dimensions"]["scope"] = "issuer-revenue"
        add(ledger, other)
        assert not ledger.resolve_observation(reference(other), START)["rights_verified"]


def test_contexts_are_explicit_and_scaled_values_reconcile_without_unit_guessing(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        row = fact("1000000")
        original = add(ledger, row)
        scaled = fact("1", source="regulator")
        scaled["evidence"]["measure"]["scale"] = 6
        add(ledger, scaled)
        agreed = reconcile_evidence(ledger, [reference(row), reference(scaled)], START)
        assert agreed["status"] == "AVAILABLE_DECLARED" and agreed["value"] == "1000000"
        alternate = fact("999")
        alternate["evidence"]["reporting_context"]["dimensions"]["scope"] = "issuer-revenue"
        add(ledger, alternate)
        assert ledger.resolve_observation(reference(row), START)["reason"] == "AMBIGUOUS_REPORTING_CONTEXT"
        context_id = next(x["context_id"] for x in ledger.observation_history(reference(row), START)["rows"] if x["observation_id"] == original)
        selected = ledger.resolve_observation({**reference(row), "context_id": context_id}, START)
        assert selected["observation"]["value"] == "1000000"


def test_schema_v1_upgrade_preserves_body_identity_and_marks_old_receipts_unknown(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        row = fact()
        key = add(ledger, row)
        before = ledger.conn.execute("SELECT body,known_at FROM observations WHERE id=?", (key,)).fetchone()
        ledger.conn.execute("ALTER TABLE observations DROP COLUMN received_at")
        ledger.conn.execute("PRAGMA user_version=1")
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        assert ledger.conn.execute("PRAGMA user_version").fetchone()[0] == 2
        after = ledger.conn.execute("SELECT body,known_at FROM observations WHERE id=?", (key,)).fetchone()
        assert before == after
        result = ledger.observation(reference(row), START)
        assert result["observation_id"] == key and result["received_at"] is None
        assert json.loads(before[0])["value"] == "100"


def test_reconciliation_freezes_one_consumption_time_for_all_sources(tmp_path):
    clock = [START]
    with ResearchProtocol(tmp_path, clock=lambda: clock[0]) as ledger:
        left, right = fact(source="issuer"), fact(source="regulator")
        expiry = START + timedelta(seconds=4)
        for row in (left, right):
            row["evidence"]["rights"]["expires_at"] = expiry.isoformat()
            add(ledger, row)
        clock[0] = START + timedelta(seconds=1)

        def ticking_clock():
            observed = clock[0]
            clock[0] += timedelta(seconds=1)
            return observed

        ledger.clock = ticking_clock
        result = reconcile_evidence(ledger, [reference(left), reference(right)], START)
        assert result["status"] == "AVAILABLE_DECLARED"
        assert {row["consumed_at"] for row in result["sources"]} == {
            iso(START + timedelta(seconds=1))}
        assert result["consumed_at"] == iso(START + timedelta(seconds=1))
        assert not ledger.conn.in_transaction
        expired = reconcile_evidence(ledger, [reference(left), reference(right)], START, consumed_at=expiry)
        assert expired["reason"] == "UNAVAILABLE_SOURCE_EVIDENCE"
        assert {row["reason"] for row in expired["sources"]} == {"EXPIRED_USAGE_RIGHTS"}


def test_reconciliation_refuses_repeated_declared_sources(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        row = fact()
        add(ledger, row)
        ref = reference(row)
        with pytest.raises(ValueError, match="distinct declared sources"):
            reconcile_evidence(ledger, [ref, dict(ref)], START)
        assert not ledger.conn.in_transaction


def test_reconciliation_reports_single_source_without_claiming_agreement(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        row = fact("100.00")
        add(ledger, row)
        result = reconcile_evidence(ledger, [reference(row)], START)
        assert result["status"] == "AVAILABLE_DECLARED"
        assert result["agreement"] == "SINGLE_DECLARED_SOURCE"
        assert result["source_count"] == result["document_count"] == 1
        assert not result["source_independence_verified"]
        assert result["value"] == "100"


def test_reconciliation_discloses_shared_documents_and_canonical_numeric_value(tmp_path):
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        left, right = fact("100.00"), fact("1", source="regulator")
        right["evidence"]["measure"]["scale"] = 2
        for row in (left, right):
            add(ledger, row)
        for refs in ([reference(left), reference(right)], [reference(right), reference(left)]):
            result = reconcile_evidence(ledger, refs, START)
            assert result["value"] == "100"
            assert result["source_count"] == 2 and result["document_count"] == 1
            assert result["shared_document_detected"]
            assert not result["source_independence_verified"]
            assert not result["source_authenticity_verified"]
