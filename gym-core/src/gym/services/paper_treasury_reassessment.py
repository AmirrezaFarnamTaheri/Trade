"""Immutable read-only treasury observations bound to canonical PAPER revisions."""

import json
from pathlib import Path

from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_treasury_reassessment import (
    MAX_ASSESSMENTS,
    validate_consumption,
    validate_request,
)
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.persistent_paper import account_publication_cutoff
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import read_account_history
from .paper_account_verification import verify_account_state
from .paper_treasury_projection import treasury_projection
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PAPER_TREASURY_REASSESSMENT_V1"


def _assessments(registry, account_id):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.store')=? ORDER BY seq LIMIT ?",
        (FAMILY, account_id, registry.store, MAX_ASSESSMENTS + 1)).fetchall()
    if len(rows) > MAX_ASSESSMENTS:
        raise ValueError("treasury assessment history exceeds its bounded scope")
    return [registry.read_record(*row) for row in rows]


def _response(record, state):
    report = record["report"]
    if (record["record_type"] != "ASSESSMENT" or digest(report) != record["report_sha256"]
            or record["parent"] != state["id"] or report["account_state_id"] != state["id"]
            or report["financial_journal_sha256"] != state["financial_journal_snapshot"]["sha256"]):
        raise ValueError("treasury assessment disagrees with its canonical source")
    return {"schema": record["request"]["schema"], "record_id": record["id"], "request_id": record["request_id"],
            "account_id": record["account_id"], "request_sha256": record["request_sha256"],
            "report_sha256": record["report_sha256"], "report": report}


def _account(registry, request):
    history = read_account_history(registry, request["account_id"])
    if not history:
        raise ValueError("paper account is not initialized")
    return history


def _verify_state(history, state):
    prior = [row["financial_journal_snapshot"]["head"] for row in history if row["revision"] < state["revision"]]
    return verify_account_state(state, ancestor_heads=prior)


def _validate_current(request, state, previous, consumed_at):
    if request["expected_account_revision"] != state["revision"]:
        raise ValueError("stale expected account revision")
    if any(request[key] != state["opening_declaration"][key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("treasury facts cannot cross the initialized account mandate")
    if state["opening_declaration"]["quote_asset"] != request.get("quote_asset", "USDT"):
        raise ValueError("treasury reassessment quote denomination differs from initialized account")
    cutoff = account_publication_cutoff(state)
    if previous:
        prior = previous[-1]
        cutoff = max(cutoff, instant(prior["request"]["as_of"]),
                     instant(prior["report"]["consumed_at"]), instant(prior["recorded_at"]))
    if instant(request["as_of"]) < cutoff:
        raise ValueError("treasury cutoff precedes authoritative account or assessment history")
    validate_consumption(request, consumed_at)


def _pending(registry, account_id):
    rows = registry.conn.execute("SELECT a.id FROM events a WHERE json_extract(a.body,'$.family')=? "
        "AND json_extract(a.body,'$.record_type')='DECISION' AND json_extract(a.body,'$.account_id')=? "
        "AND json_extract(a.body,'$.store')=? AND NOT EXISTS (SELECT 1 FROM events r WHERE r.parent=a.id "
        "AND json_extract(r.body,'$.family')=? AND json_extract(r.body,'$.record_type')='ACCOUNT_STATE')",
        (ACCOUNT_FAMILY, account_id, registry.store, ACCOUNT_FAMILY)).fetchall()
    return [row[0] for row in rows]


def _new_record(registry, request, identity, state, consumed_at):
    report = treasury_projection(state, request)
    package = Path(__file__).resolve().parents[1]
    source = compute_reproducibility_manifest(package, ("gym.services.paper_treasury_reassessment",),
                                             lockfile=package.parents[1] / "uv.lock")
    report.update(account_state_id=state["id"], account_revision=state["revision"],
        owner_id=request["owner_id"], mandate_id=request["mandate_id"],
        financial_head=state["financial_journal_snapshot"]["head"],
        financial_journal_sha256=state["financial_journal_snapshot"]["sha256"],
        as_of=request["as_of"], consumed_at=iso(consumed_at), facts=request["facts"],
        pending_decision_ids=_pending(registry, request["account_id"]),
        source_manifest_sha256=source["manifest_sha256"], financial_account_updated=False,
        funded_authority=False, order_submitted=False, owner_authenticated=False,
        facts_authenticity_verified=False, facts_basis="CALLER_SUPPLIED_UNVERIFIED_WITH_DECLARED_CLOCKS",
        scheduling="EXPLICIT_READ_ONLY_INVOCATION_NO_INSTALLED_SERVICE")
    report = json.loads(json.dumps(report, default=str, allow_nan=False))
    if len(json.dumps(report).encode()) > 256 * 1024:
        raise ValueError("treasury assessment report exceeds 256 KiB")
    return registry.append("RESEARCH_NOTES", state["id"], {"family": FAMILY, "record_type": "ASSESSMENT",
        "account_id": request["account_id"], "request_id": request["request_id"], "request": request,
        "request_sha256": identity, "source_identity": source, "report": report, "report_sha256": digest(report)})


def _assess(registry, request, consumed_at):
    identity = digest({"request": request, "store": registry.store})
    history, previous = _account(registry, request), _assessments(registry, request["account_id"])
    found = [row for row in previous if row["request_id"] == request["request_id"]]
    if len(found) > 1:
        raise ValueError("duplicate treasury reassessment identity")
    if found:
        record = found[0]
        if record["request_sha256"] != identity or record["request"] != request:
            raise ValueError("treasury request identity is bound to different facts")
        state = next((row for row in history if row["id"] == record["parent"]), None)
        if state is None:
            raise ValueError("treasury assessment canonical source is missing")
        _verify_state(history, state)
    else:
        if len(previous) >= MAX_ASSESSMENTS:
            raise ValueError("treasury assessment budget exhausted")
        state = history[-1]
        _validate_current(request, state, previous, consumed_at)
        _verify_state(history, state)
        record = _new_record(registry, request, identity, state, consumed_at)
    return _response(record, state)


def reassess_paper_treasury(root, request, *, store="demo"):
    """Record changed declared obligations/access against verified cash, with no financial effects."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "persistent-paper"),
          ExperimentRegistry(root, store=store) as registry):
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            result = _assess(registry, request, now_utc())
            registry.conn.commit()
            return result
        except BaseException:
            registry.conn.rollback()
            raise
