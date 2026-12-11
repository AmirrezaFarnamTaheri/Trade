import copy
import json
import sqlite3
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.services.claims.io import (
    MAX_REQUEST_BYTES,
    _holding,
    _registry,
    evaluate_claim_exposure_body,
    evaluate_claim_journals_body,
    load_claim_request,
)
from gym.services.claims.sources import (
    EvidenceJournalReader,
    JournalClaimBinding,
    holdings_from_journal,
)
from gym.services.research_protocol import ResearchProtocol
from tests.claim_support import AT, add_document, document, request


def prepare_journals(path, body):
    evidence_root = path / "evidence"
    evidence_root.mkdir()
    with ResearchProtocol(evidence_root, clock=lambda: AT) as protocol:
        add_document(protocol, body)
    registry = _registry(body["registry"])
    raw = tuple(_holding(row) for row in body["holdings"])
    store = FinancialStore(path / "financial.sqlite3")
    postings = tuple(posting for row in raw for posting in transfer(
        row.quantity_scale, row.quantity_quanta, C.EQUITY_OPENING, C.ASSET_AVAILABLE,
    ))
    opening = store.commit_transaction(AccountingTransaction(registry.scope, "fixture-opening", "OPENING", postings), committed_at=AT)
    reserve = AccountingTransaction(registry.scope, "fixture-reserve", "RESERVE_CREATE",
                                    transfer(raw[0].quantity_scale, 40, C.ASSET_AVAILABLE, C.RESERVATION_HOLD,
                                             destination_key="fixture-order"),
                                    decision_id="fixture-decision", origin_frame_id="fixture-frame")
    store.commit_transaction(ProposalAdmissionCommand(reserve, opening.seq), committed_at=AT)
    bindings = tuple(JournalClaimBinding(row.quantity_scale, row.claim, row.valuation, row.ownership_evidence_id) for row in raw)
    return store, bindings, evidence_root / "research_protocol.sqlite3"


def test_existing_journals_are_readonly_and_reserved_assets_count_once(tmp_path):
    body = request()
    store, bindings, evidence_path = prepare_journals(tmp_path, body)
    registry = _registry(body["registry"])
    receipt = store.verify()
    evidence_before = sha256(evidence_path.read_bytes()).hexdigest()
    rows = holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings)
    assert {row.quantity_scale.asset: row.quantity_quanta for row in rows} == {"WRAPA": 100, "WRAPB": 200, "CASHC": 5}
    assert len({row.economic_id for row in rows}) == 3
    assert all(receipt.tx_sha256 in row.snapshot_ref for row in rows)
    assert store.verify() == receipt
    body["holdings"] = []
    with EvidenceJournalReader(evidence_path, clock=lambda: AT) as reader:
        result = evaluate_claim_exposure_body(body, projected_holdings=rows, evidence_resolver=reader.resolve_observation)
        with pytest.raises(sqlite3.OperationalError):
            reader.conn.execute("CREATE TABLE forbidden(value)")
    assert result["status"] == "DOCUMENTED_INPUTS_ONLY"
    assert result["new_exposure_blocked"] and not result["funded_authority"]
    assert result["legal_approval"] is None and result["ownership_adjudication"] is None
    assert all(row["status"] == "AVAILABLE_DECLARED" for row in result["evidence_resolution"])
    assert all(not row["issues"] for row in result["holdings"])
    assert sha256(evidence_path.read_bytes()).hexdigest() == evidence_before
    assert store.verify() == receipt


def test_convenience_adapter_reads_existing_journals_and_exact_json_bindings(tmp_path):
    body = request()
    store, _, evidence_path = prepare_journals(tmp_path, body)
    bindings = [{name: row[name] for name in ("quantity_scale", "claim", "valuation", "ownership_evidence_id")}
                for row in body["holdings"]]
    body["holdings"] = []
    before = store.verify()
    result = evaluate_claim_journals_body(body, financial_path=store.path, evidence_path=evidence_path,
                                         bindings=bindings, clock=lambda: AT)
    assert result["status"] == "DOCUMENTED_INPUTS_ONLY" and result["new_exposure_blocked"]
    assert store.verify() == before
    with pytest.raises(ValueError, match="strict schema"):
        evaluate_claim_journals_body(body, financial_path=store.path, evidence_path=evidence_path,
                                    bindings=[{**bindings[0], "quantity_quanta": 999}], clock=lambda: AT)
    body["holdings"] = request()["holdings"]
    with pytest.raises(ValueError, match="empty holdings array"):
        evaluate_claim_journals_body(body, financial_path=store.path, evidence_path=evidence_path,
                                    bindings=bindings, clock=lambda: AT)


def test_projection_refuses_missing_and_duplicate_binding_or_mixing_balance_truth(tmp_path):
    body = request()
    store, bindings, _ = prepare_journals(tmp_path, body)
    registry = _registry(body["registry"])
    with pytest.raises(ValueError, match="exactly every positive"):
        holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings[:-1])
    with pytest.raises(ValueError, match="duplicate journal"):
        holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings + bindings[:1])
    rows = holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings)
    with pytest.raises(ValueError, match="do not mix"):
        evaluate_claim_exposure_body(body, projected_holdings=rows)


def test_projected_balance_changes_are_part_of_request_fingerprint(tmp_path):
    body = request()
    store, bindings, _ = prepare_journals(tmp_path, body)
    registry = _registry(body["registry"])
    rows = holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings)
    body["holdings"] = []
    first = evaluate_claim_exposure_body(body, projected_holdings=rows)
    amended = (replace(rows[0], quantity_quanta=rows[0].quantity_quanta + 1), *rows[1:])
    second = evaluate_claim_exposure_body(body, projected_holdings=amended)
    assert first["input_sha256"] != second["input_sha256"]


def test_projection_propagates_reconciliation_breaks_without_dropping_assets(tmp_path, monkeypatch):
    body = request()
    store, bindings, _ = prepare_journals(tmp_path, body)
    registry = _registry(body["registry"])
    snapshot = FinancialStore.scope_snapshot(store.path, registry.scope)
    monkeypatch.setattr(FinancialStore, "scope_snapshot", lambda *_: replace(snapshot, reconciliation_breaks=1))
    rows = holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings)
    assert sum(row.quantity_quanta for row in rows) == 305
    assert all(not row.reconciliation_clear for row in rows)
    body["holdings"] = []
    result = evaluate_claim_exposure_body(body, projected_holdings=rows)
    assert all("RECONCILIATION_NOT_CLEAR" in row["issues"] for row in result["holdings"])


def test_unresolved_clearing_is_not_silently_left_out_of_projection(tmp_path, monkeypatch):
    body = request()
    store, bindings, _ = prepare_journals(tmp_path, body)
    registry = _registry(body["registry"])
    snapshot = FinancialStore.scope_snapshot(store.path, registry.scope)
    suspense = LedgerAccount(bindings[0].quantity_scale, C.SUSPENSE_UNRECONCILED, "unresolved")
    changed = replace(snapshot, balances=(*snapshot.balances, (suspense, 10)))
    monkeypatch.setattr(FinancialStore, "scope_snapshot", lambda *_: changed)
    with pytest.raises(ValueError, match="unresolved suspense"):
        holdings_from_journal(store.path, registry.scope, registry.owner_id, bindings)


def test_missing_evidence_reader_does_not_create_database(tmp_path):
    path = tmp_path / "absent.sqlite3"
    with pytest.raises(ValueError, match="existing regular"):
        EvidenceJournalReader(path)
    assert not path.exists()


def test_receipt_timing_and_pinned_document_identity_are_enforced(tmp_path):
    body = request()
    with ResearchProtocol(tmp_path, clock=lambda: AT) as protocol:
        add_document(protocol, body)
    path = tmp_path / "research_protocol.sqlite3"
    with EvidenceJournalReader(path, clock=lambda: AT) as reader:
        original = evaluate_claim_exposure_body(body, evidence_resolver=reader.resolve_observation)
        assert original["evidence_resolution"][0]["status"] == "AVAILABLE_DECLARED"
        body["registry"]["evidence"][0]["document_sha256"] = "f" * 64
        mismatch = evaluate_claim_exposure_body(body, evidence_resolver=reader.resolve_observation)
        assert mismatch["evidence_resolution"][0]["reason"] == "EVIDENCE_DOCUMENT_MISMATCH"
        body["registry"]["evidence"][0]["observation_id"] = "f" * 64
        mismatch = evaluate_claim_exposure_body(body, evidence_resolver=reader.resolve_observation)
        assert mismatch["evidence_resolution"][0]["reason"] == "EVIDENCE_VERSION_CHANGED"


@pytest.mark.parametrize("change", ["withdrawal", "restatement", "usage-expiry"])
def test_historical_claim_cannot_bypass_current_evidence_revocation(tmp_path, change):
    body = request()
    clock = {"at": AT}
    original = document()
    if change == "usage-expiry":
        original["evidence"]["rights"]["expires_at"] = (AT + timedelta(hours=1)).isoformat()
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as protocol:
        key = add_document(protocol, body, original)
        clock["at"] = AT + timedelta(hours=2)
        if change != "usage-expiry":
            newer = copy.deepcopy(original)
            newer["revision_at"] = clock["at"].isoformat()
            newer["evidence"].update(revision=1, supersedes=[key])
            if change == "withdrawal":
                newer["evidence"]["status"] = "WITHDRAWN"
            else:
                newer["value"] = "Changed fictional claim terms."
            protocol.ingest_observations({"observations": [newer]})
    body["consumed_at"] = clock["at"].isoformat()
    with EvidenceJournalReader(tmp_path / "research_protocol.sqlite3", clock=lambda: clock["at"]) as reader:
        result = evaluate_claim_exposure_body(body, evidence_resolver=reader.resolve_observation)
    assert result["evidence_resolution"][0]["status"] == "UNAVAILABLE"
    assert result["status"] == "BLOCKED"
    assert all(row["dependency_coverage_unqualified"] for row in result["holdings"])


def test_receipt_cannot_be_backdated_by_document_publication(tmp_path):
    body = request()
    later = AT + timedelta(hours=1)
    with ResearchProtocol(tmp_path, clock=lambda: later) as protocol:
        add_document(protocol, body)
    body["consumed_at"] = later.isoformat()
    with EvidenceJournalReader(tmp_path / "research_protocol.sqlite3", clock=lambda: later) as reader:
        result = evaluate_claim_exposure_body(body, evidence_resolver=reader.resolve_observation)
    assert result["evidence_resolution"][0]["reason"] == "EVIDENCE_UNAVAILABLE"
    assert result["new_exposure_blocked"]


@pytest.mark.parametrize("text", ['{"schema": 1, "schema": 2}', '{"value": NaN}', '{"value": Infinity}'])
def test_json_loader_rejects_duplicate_fields_and_nonfinite_constants(tmp_path, text):
    path = tmp_path / "input.json"
    path.write_text(text)
    with pytest.raises(ValueError):
        load_claim_request(path)


def test_result_is_json_serializable_and_mutations_change_exact_input_fingerprint():
    body = request()
    first = evaluate_claim_exposure_body(body)
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    body["registry"]["revision"] = 2
    assert first["input_sha256"] != evaluate_claim_exposure_body(body)["input_sha256"]


def test_request_byte_limit_is_enforced_before_json_parsing(tmp_path):
    path = tmp_path / "oversize.json"
    path.write_bytes(b"{" * (MAX_REQUEST_BYTES + 1))
    with pytest.raises(ValueError, match="1 MiB byte limit"):
        load_claim_request(path)
    path.write_bytes(b"{}" + b" " * (MAX_REQUEST_BYTES - 2))
    assert load_claim_request(path) == {}


def test_request_requires_utf8_and_bounds_nested_malformed_input(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ValueError):
        load_claim_request(path)
    path.write_text("[" * 2000 + "]" * 2000)
    with pytest.raises(ValueError, match="nesting"):
        load_claim_request(path)


@pytest.mark.parametrize("value", ["1e999999999", "1e-999999999", "9" * 65, "0." + "0" * 64 + "1",
                                  "NaN", "Infinity", "-1", " 1", 1.0, True])
def test_instrument_minimum_uses_bounded_plain_decimal(value):
    body = request()
    body["registry"]["products"][0]["instrument"]["min_qty"] = value
    with pytest.raises(ValueError):
        evaluate_claim_exposure_body(body)


def test_bounded_plain_decimal_preserves_exact_nonnegative_amount():
    body = request()
    body["registry"]["products"][0]["instrument"]["min_qty"] = "0." + "0" * 61 + "1"
    assert evaluate_claim_exposure_body(body)["status"] == "BLOCKED"
