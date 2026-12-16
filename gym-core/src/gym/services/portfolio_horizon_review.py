"""Immutable account-bound horizon scenarios; no financial mutation or grant."""

import json
from datetime import timedelta
from pathlib import Path

from ..domain.decision_contracts import aware, identifier
from ..domain.market_models import instant
from ..domain.model import now_utc
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.persistent_paper import account_predecessor_cutoff
from ..domain.portfolio_horizon_arbitration import arbitrate_horizons
from ..domain.portfolio_horizon_review import (
    MAX_REVIEWS,
    MULTI_QUOTE_SCHEMA,
    review_quote,
    validate_consumption,
    validate_request,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import outstanding_income_claims
from .paper_account_transfer_records import pending_transfers
from .paper_account_verification import verify_account_state
from .paper_clearing_records import clearing_checkpoint, pending_clearings
from .persistent_paper import read_paper_account
from .readonly_experiment_registry import ReadOnlyExperimentRegistry
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PORTFOLIO_HORIZON_REVIEW_V1"


def _records(registry, account_id, request_id):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.store')=? ORDER BY seq LIMIT ?",
        (FAMILY, account_id, registry.store, MAX_REVIEWS + 1))
    count, previous, found = 0, None, None
    for row in rows:
        count += 1
        if count > MAX_REVIEWS:
            raise ValueError("horizon review history exceeds its bounded scope")
        previous = registry.read_record(*row)
        if previous["request_id"] == request_id:
            if found is not None:
                raise ValueError("duplicate horizon review identity")
            found = previous
    return count, previous, found


def _pending_at(registry, account_id, through_seq, *, multi=False, include_clearing=True):
    kinds = ("'DECISION','TREASURY_ACTION','ORDER_ACTION','ACCOUNT_TRANSFER_LEG'"
             + (",'FINANCIAL_ACTION'" if multi else "")
             + (",'PAPER_CLEARING_LEG'" if include_clearing else ""))
    rows = registry.conn.execute("SELECT a.id FROM events a WHERE a.seq<=? "
        "AND json_extract(a.body,'$.family')=? AND json_extract(a.body,'$.account_id')=? "
        "AND json_extract(a.body,'$.store')=? "
        f"AND json_extract(a.body,'$.record_type') IN ({kinds}) "
        "AND NOT EXISTS (SELECT 1 FROM events r WHERE r.seq<=? AND r.parent=a.id "
        "AND json_extract(r.body,'$.family')=? AND json_extract(r.body,'$.record_type')='ACCOUNT_STATE') ORDER BY a.seq",
        (through_seq, ACCOUNT_FAMILY, account_id, registry.store, through_seq, ACCOUNT_FAMILY))
    clearing = pending_clearings(registry, account_id, through_seq=through_seq) if include_clearing else []
    income = outstanding_income_claims(registry, account_id, through_seq=through_seq) if include_clearing else []
    return sorted({row[0] for row in rows} | set(pending_transfers(registry, account_id, through_seq)) | set(clearing) | set(income))


def _account_guard(request, account, previous, consumed_at):
    if any(request[key] != account[key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("horizon review cannot cross the canonical account mandate")
    review_quote(request, account)
    if request["expected_account_revision"] != account["revision"]:
        raise ValueError("stale expected account revision")
    bound = account_predecessor_cutoff(account)
    if previous:
        bound = max(bound, instant(previous["recorded_at"]), instant(previous["report"]["consumed_at"]),
                    instant(previous["request"]["as_of"]))
    if min(instant(request["as_of"]), consumed_at) < bound:
        raise ValueError("horizon cutoff precedes authoritative account or review history")
    validate_consumption(request, consumed_at)


def _canonical_parent(registry, record):
    row = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (record["parent"],)).fetchone()
    if row is None:
        raise ValueError("horizon review canonical source is missing")
    parent = registry.read_record(*row)
    if parent.get("family") != ACCOUNT_FAMILY or parent.get("record_type") != "ACCOUNT_STATE":
        raise ValueError("horizon review has no canonical account source")
    return verify_account_state(parent, registry=registry)


def _previous_review(registry, record, seq):
    row = registry.conn.execute("SELECT id,body FROM events WHERE seq<? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT 1",
        (seq, FAMILY, record["account_id"], registry.store)).fetchone()
    previous = registry.read_record(*row) if row is not None else None
    if record["previous_review_id"] != (previous["id"] if previous else None):
        raise ValueError("horizon review predecessor identity is inconsistent")
    return previous


def _response(registry, record):
    request, report = record["request"], record["report"]
    validate_request(request)
    if (record.get("family") != FAMILY or record.get("record_type") != "REVIEW"
            or digest(report) != record["report_sha256"]
            or record["request_sha256"] != digest({"request": request, "store": registry.store})
            or record["request_id"] != request["request_id"] or record["account_id"] != request["account_id"]):
        raise ValueError("horizon review request or report identity mismatch")
    account = _canonical_parent(registry, record)
    consumed = instant(report["consumed_at"])
    seq = registry.conn.execute("SELECT seq FROM events WHERE id=?", (record["id"],)).fetchone()[0]
    _account_guard(request, account, _previous_review(registry, record, seq), consumed)
    if not consumed <= instant(record["recorded_at"]) < instant(request["expires_at"]):
        raise ValueError("horizon review publication chronology is inconsistent")
    through = record["observed_registry_seq"]
    if type(through) is not int or not 0 < through < seq:
        raise ValueError("horizon review registry snapshot is invalid")
    source = registry.conn.execute("SELECT id FROM events WHERE seq<=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.account_id')=? "
        "AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT 1",
        (through, ACCOUNT_FAMILY, request["account_id"], registry.store)).fetchone()
    if source != (record["parent"],):
        raise ValueError("horizon review registry snapshot does not select its canonical parent")
    pending = _pending_at(registry, request["account_id"], through, multi=request["schema"] == MULTI_QUOTE_SCHEMA,
                          include_clearing=record.get("pending_clearing_aware") is True)
    expected = arbitrate_horizons(request, account, consumed, pending)
    expected["source_manifest_sha256"] = record["source_identity"]["manifest_sha256"]
    if report != expected:
        raise ValueError("horizon review differs from its native account and declared scenario")
    return {"schema": request["schema"], "record_id": record["id"], "request_id": record["request_id"],
            "account_id": record["account_id"], "request_sha256": record["request_sha256"],
            "report_sha256": record["report_sha256"], "report": report}


def _append(registry, request, account, previous):
    package = Path(__file__).resolve().parents[1]
    manifest = compute_reproducibility_manifest(package, ("gym.services.portfolio_horizon_review",),
                                               lockfile=package.parents[1] / "uv.lock")
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        latest = registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.account_id')=? "
            "AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT 1",
            (ACCOUNT_FAMILY, request["account_id"], registry.store)).fetchone()
        if latest != (account["state_id"],):
            raise ValueError("account changed before horizon publication; use a fresh request")
        consumed = now_utc()
        _account_guard(request, account, previous, consumed)
        through = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
        pending = _pending_at(registry, request["account_id"], through, multi=request["schema"] == MULTI_QUOTE_SCHEMA)
        report = arbitrate_horizons(request, account, consumed, pending)
        report["source_manifest_sha256"] = manifest["manifest_sha256"]
        if len(json.dumps(report, allow_nan=False).encode()) > 1024 * 1024:
            raise ValueError("horizon review report exceeds one MiB")
        record = registry.append("RESEARCH_NOTES", account["state_id"], {"family": FAMILY, "record_type": "REVIEW",
            "account_id": request["account_id"], "request_id": request["request_id"], "request": request,
            "request_sha256": digest({"request": request, "store": registry.store}),
            "previous_review_id": previous["id"] if previous else None,
            "observed_registry_seq": through, "pending_clearing_aware": True,
            "source_identity": manifest, "report": report, "report_sha256": digest(report)})
        result = _response(registry, record)
        registry.conn.commit()
        return result
    except BaseException:
        registry.conn.rollback()
        raise


def assess_portfolio_horizons(root, request, *, store="demo"):
    """Retain a native-account-bound resource scenario; exact retries are historical retrieval."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    # Validate through the existing read-only reader before opening a writer.
    # An empty journal or unknown account must not be initialized by a failed review.
    with ReadOnlyExperimentRegistry(root, store=store):
        pass
    account = read_paper_account(root, request["account_id"], store=store)
    with (research_decimal_context(160), journal_lock(Path(root) / "portfolio-horizon-review"),
          ExperimentRegistry(root, store=store) as registry):
        count, previous, found = _records(registry, request["account_id"], request["request_id"])
        if found:
            if found["request"] != request or found["request_sha256"] != digest({"request": request, "store": store}):
                raise ValueError("horizon review identity is bound to different inputs")
            return _response(registry, found)
        if count >= MAX_REVIEWS:
            raise ValueError("horizon review budget exhausted")
        _account_guard(request, account, previous, now_utc())
        return _append(registry, request, account, previous)


def read_portfolio_horizon_review(root, record_id, *, store="demo"):
    """Read a verified historical scenario without opening a journal writer."""
    identifier(record_id, "horizon review record")
    with research_decimal_context(160), ReadOnlyExperimentRegistry(root, store=store) as registry:
        row = registry.conn.execute("SELECT id,body FROM events WHERE id=? AND json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.store')=?", (record_id, FAMILY, store)).fetchone()
        if row is None:
            raise ValueError("horizon review record is missing from this store")
        return _response(registry, registry.read_record(*row))


def horizon_activity(registry, history, at):
    """Summarize a saved scenario inside an existing read transaction, without locks or writes."""
    if not history:
        return None
    _, latest, _ = _records(registry, history[-1]["account_id"], None)
    if latest is None:
        return None
    result = _response(registry, latest)
    source = next((row for row in history if row["id"] == latest["parent"]), None)
    if source is None:
        raise ValueError("workspace horizon review refers to an unknown account revision")
    report, request = result["report"], latest["request"]
    matches = source["id"] == history[-1]["id"]
    at = instant(at) if isinstance(at, str) else aware(at)
    freshness = _freshness(request, latest, at, matches)
    if freshness == "WITHIN_DECLARED_VALIDITY":
        key = request["account_id"]
        if pending_clearings(registry, key):
            freshness = "BLOCKED_PENDING_CLEARING"
        elif clearing_checkpoint(registry, key) != clearing_checkpoint(registry, key, through_seq=latest["observed_registry_seq"]):
            freshness = "STALE_CLEARING_CONTEXT"
    return {"record_id": result["record_id"], "report_sha256": result["report_sha256"],
            "request_id": result["request_id"], "account_revision": source["revision"],
            "matches_current_revision": matches, "freshness": freshness,
            "fresh_at_inspection": freshness == "WITHIN_DECLARED_VALIDITY", "observational_only": True,
            "status": report["status"], "as_of": report["as_of"], "expires_at": report["expires_at"],
            "consumed_at": report["consumed_at"], "recorded_at": latest["recorded_at"],
            "selected_proposal_ids": report["selected_proposal_ids"], "items": report["items"],
            "resources": report["resources"], "account_blockers": report["account_blockers"],
            "source_rechecked_at_workspace_read": False, "strategy_qualification_granted": False,
            "scope": "RECORDED_DECLARED_SCENARIO_NOT_EXECUTION_OR_CURRENT_SOURCE_AUTHENTICATION"}


def _freshness(request, latest, at, matches):
    if not matches:
        return "HISTORICAL_ACCOUNT_REVISION"
    if at < instant(latest["recorded_at"]):
        return "NOT_YET_AVAILABLE"
    try:
        validate_consumption(request, at)
    except ValueError:
        return "EXPIRED_OR_STALE_INPUTS"
    if any(at - instant(row["observed_at"]) > timedelta(seconds=request["max_proposal_age_seconds"])
           for row in request["proposals"]):
        return "EXPIRED_OR_STALE_INPUTS"
    return "WITHIN_DECLARED_VALIDITY"
