"""Recoverable evidence-to-paper decisions over existing research and financial journals.

Each operation is an isolated cash-only scenario, never a funded account update.
Registration freezes native source snapshots before execution. An interrupted
simulation restarts from those snapshots; its temporary financial effects cannot
escape. Successful publication atomically retains the verified SQLite snapshot.
"""

import base64
import hashlib
import json
from datetime import timedelta
from pathlib import Path

from ..domain.decision_workflow import validate_request, validate_simulation_instruments
from ..domain.market_models import instant
from ..domain.model import now_utc
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .decision_workflow_simulation import simulate_paper_decision
from .decision_workflow_sources import capture_sources
from .experiment_registry import ExperimentRegistry
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PAPER_DECISION_WORKFLOW_V1"


def _source_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.decision_workflow",),
                                            lockfile=package.parents[1] / "uv.lock")


def _registration(registry, request, evidence_root):
    source_path = str(Path(evidence_root).resolve())
    request_hash = digest({"request": request, "evidence_root": source_path, "store": registry.store})
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        rows = registry.conn.execute("""SELECT id,body FROM events WHERE json_extract(body,'$.family')=?
            AND json_extract(body,'$.record_type')='REGISTRATION' AND json_extract(body,'$.store')=?
            AND json_extract(body,'$.request_id')=? LIMIT 2""", (FAMILY, registry.store, request["request_id"])).fetchall()
        if len(rows) > 1:
            raise ValueError("paper workflow has duplicate operation registrations")
        if rows:
            record = registry.read_record(*rows[0])
            if record["request_sha256"] != request_hash:
                raise ValueError("paper request identity is already bound to different inputs or evidence source")
        else:
            record = _register_new(registry, request, source_path, request_hash)
        registry.conn.commit()
        return record
    except BaseException:
        registry.conn.rollback()
        raise


def _register_new(registry, request, source_path, request_hash):
    now = now_utc()
    if not instant(request["as_of"]) <= now < instant(request["expires_at"]):
        raise ValueError("a new paper decision cannot be future or expired")
    if any(now - instant(row["observed_at"]) > timedelta(seconds=request["mandate"]["max_quote_age_seconds"])
           for row in request["markets"]):
        raise ValueError("declared quotes are stale at native consumption time")
    validate_simulation_instruments(request)
    pinned = capture_sources(request, source_path, registry.store, now)
    if len(json.dumps(pinned, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("resolved paper evidence exceeds the 512-KiB snapshot bound")
    identity = _source_identity()
    return registry.append("EXPERIMENT", None, {"family": FAMILY, "record_type": "REGISTRATION",
        "request_id": request["request_id"], "request_sha256": request_hash, "request": request,
        "evidence_root": source_path, "pinned_sources": pinned, "inputs_sha256": digest(pinned),
        "source_identity": identity, "authority": "ISOLATED_PAPER_SCENARIO", "owner_authenticated": False,
        "funded_authority": False, "promotion_authority": False})


def _saved_result(registry, registration):
    rows = registry.conn.execute("""SELECT id,body FROM events WHERE parent=?
        AND json_extract(body,'$.family')=? AND json_extract(body,'$.record_type')='RESULT'
        AND json_extract(body,'$.store')=? LIMIT 2""", (registration["id"], FAMILY, registry.store)).fetchall()
    if len(rows) > 1:
        raise ValueError("paper workflow has duplicate terminal results")
    return registry.read_record(*rows[0]) if rows else None


def _failure(registry, registration, error):
    try:
        registry.conn.execute("BEGIN IMMEDIATE")
        # A commit can succeed before its acknowledgement is lost. Read back the
        # terminal publication before describing any private effects as discarded.
        if _saved_result(registry, registration) is None:
            registry.append("RESEARCH_NOTES", registration["id"], {"family": FAMILY, "record_type": "FAILED_ATTEMPT",
                "request_id": registration["request_id"], "request_sha256": registration["request_sha256"],
                "failure_class": type(error).__name__, "financial_effects": "DISCARDED_ISOLATED_SCENARIO"})
        registry.conn.commit()
    except BaseException:
        registry.conn.rollback()


def _compute(registration):
    if digest(registration["pinned_sources"]) != registration["inputs_sha256"]:
        raise ValueError("frozen paper evidence digest mismatch")
    if registration["source_identity"] != _source_identity():
        raise ValueError("resume requires the exact registered source and runtime identity")
    unavailable = [row for row in registration["pinned_sources"]["sources"] if row["status"] != "AVAILABLE_DECLARED"]
    if unavailable:
        report, artifact = {"status": "ABSTAIN", "reason": "REQUIRED_EVIDENCE_UNAVAILABLE",
                            "source_failures": unavailable, "financial_journal": None}, None
    else:
        report, artifact = simulate_paper_decision(registration["request"], registration["pinned_sources"])
    report.update(schema=registration["request"]["schema"], effect_scope="ISOLATED_PAPER_REPLAY", financial_account_updated=False,
                  funded_authority=False, order_submitted=False, promotion_authority=False,
                  owner_authenticated=False, rights_verified=False, source_authenticity_verified=False,
                  prospective_efficacy="NOT_ESTABLISHED", proposal_basis="DECLARED_TARGETS_NO_RETURN_INFERENCE",
                  freshness_scope="AT_REGISTRATION_ONLY_RETRIES_ARE_HISTORICAL",
                  simulation=registration["request"]["simulation"], inputs_sha256=registration["inputs_sha256"],
                  source_manifest_sha256=registration["source_identity"]["manifest_sha256"],
                  evidence_as_of=registration["request"]["as_of"], consumed_at=registration["pinned_sources"]["consumed_at"],
                  source_observation_ids=sorted({row["observation"]["observation_id"]
                      for row in registration["pinned_sources"]["sources"] if row["observation"] is not None}))
    return report, artifact


def _publish(registry, registration):
    report, artifact = _compute(registration)
    return registry.append("RESEARCH_NOTES", registration["id"], {"family": FAMILY, "record_type": "RESULT",
        "request_id": registration["request_id"], "request_sha256": registration["request_sha256"],
        "inputs_sha256": registration["inputs_sha256"], "report": report, "report_sha256": digest(report),
        "financial_journal_snapshot": artifact})


def _response(record, registration):
    if (record["request_sha256"] != registration["request_sha256"]
            or record["inputs_sha256"] != registration["inputs_sha256"] or digest(record["report"]) != record["report_sha256"]):
        raise ValueError("saved paper result does not match its registration")
    artifact = record["financial_journal_snapshot"]
    if (artifact is None) != (record["report"]["financial_journal"] is None):
        raise ValueError("saved paper result lacks its claimed financial artifact")
    if artifact is not None:
        raw = base64.b64decode(artifact["base64"], validate=True)
        metadata = {key: value for key, value in artifact.items() if key != "base64"}
        if (len(raw) != artifact["bytes"] or hashlib.sha256(raw).hexdigest() != artifact["sha256"]
                or metadata != record["report"]["financial_journal"] or artifact["head"] != record["report"]["financial_head"]):
            raise ValueError("saved paper financial artifact identity mismatch")
    return {"schema": registration["request"]["schema"], "record_id": record["id"], "registration_id": registration["id"],
            "request_id": registration["request_id"], "request_sha256": registration["request_sha256"],
            "recorded_at": record["recorded_at"], "report_sha256": record["report_sha256"], "report": record["report"]}


def paper_decision_workflow(root, request, *, evidence_root, store="demo"):
    """Publish or recover one immutable simulated decision; exact retry returns its saved result."""
    request = json.loads(json.dumps(request, allow_nan=False))
    validate_request(request)
    with journal_lock(Path(root) / "paper-decision-workflow"), ExperimentRegistry(root, store=store) as registry:
        registration = _registration(registry, request, evidence_root)
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            record = _saved_result(registry, registration)
            if record is None:
                record = _publish(registry, registration)
            result = _response(record, registration)
            registry.conn.commit()
            return result
        except BaseException as error:
            registry.conn.rollback()
            _failure(registry, registration, error)
            raise
