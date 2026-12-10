"""Frozen autonomous native strategy/portfolio research with treasury-first cash."""

import json
from pathlib import Path

from ..domain.autonomous_paper import validate_request
from ..domain.decision_contracts import digest_ref
from ..domain.model import now_utc, parse_ts
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .autonomous_paper_replay import run_autonomous_replay
from .autonomous_paper_sources import (
    freeze_source,
    frozen_market,
    market_preflight,
    source_location,
)
from .experiment_registry import ExperimentRegistry
from .research_ledger import ResearchLedger
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "AUTONOMOUS_PAPER_RESEARCH_V1"


def _engine_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.autonomous_paper",),
                                            lockfile=package.parents[1] / "uv.lock")


def _registered(registry, request, location, strategy):
    request_hash = digest({"request": request, "location": location, "store": registry.store})
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')='REGISTRATION' AND json_extract(body,'$.request_id')=? "
            "AND json_extract(body,'$.store')=? LIMIT 2", (FAMILY, request["request_id"], registry.store)).fetchall()
        if len(rows) > 1:
            raise ValueError("duplicate autonomous request registrations")
        if rows:
            registration = registry.read_record(*rows[0])
            if registration["request_sha256"] != request_hash:
                raise ValueError("autonomous request identity is bound to different inputs")
        else:
            registration = _register_new(registry, request, location, strategy, request_hash)
        registry.conn.commit()
        return registration
    except BaseException:
        registry.conn.rollback()
        raise


def _register_new(registry, request, location, strategy, request_hash):
    source = freeze_source(registry.root, location)
    if source["location"]["kind"] == "ADAPTED_LOCAL_DATA":
        from .autonomous_paper_adaptation import validate_adapted_costs

        validate_adapted_costs(source, request)
    with frozen_market(registry.root, source) as database:
        preflight = market_preflight(database, request)
    hypotheses = []
    with ResearchLedger(registry.root / "research.sqlite3") as ledger:
        for account in request["accounts"]:
            for symbol in sorted(account["symbols"]):
                native = ledger.register({"symbol": symbol, "strategy": request["strategy"]["id"],
                                          "params": request["strategy"]["params"]})
                hypotheses.append({"account_id": account["account_id"], "venue": account["venue"],
                                   "quote_asset": account["quote_asset"], **native})
    return registry.append("EXPERIMENT", None, {"family": FAMILY, "record_type": "REGISTRATION",
        "request_id": request["request_id"], "request_sha256": request_hash, "request": request,
        "source": source, "source_sha256": digest(source), "source_preflight": preflight,
        "strategy": {"id": strategy.name, "params": strategy.params, "config_hash": strategy.config_hash},
        "hypotheses": hypotheses, "engine_identity": _engine_identity(), "funded_authority": False})


def _saved(registry, registration):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE parent=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='RESULT' AND json_extract(body,'$.store')=? LIMIT 2",
        (registration["id"], FAMILY, registry.store)).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate autonomous terminal results")
    return registry.read_record(*rows[0]) if rows else None


def _publish(registry, registration):
    now = now_utc()
    if now < parse_ts(registration["recorded_at"]):
        raise ValueError("autonomous execution clock cannot precede its frozen registration")
    validate_request(registration["request"], now)
    if digest(registration["source"]) != registration["source_sha256"]:
        raise ValueError("frozen autonomous source identity mismatch")
    if registration["engine_identity"] != _engine_identity():
        raise ValueError("unfinished autonomous replay requires its registered code/runtime identity")
    report = run_autonomous_replay(registry.root, registration, registry.store)
    report = json.loads(json.dumps(report, default=str, allow_nan=False))
    if len(json.dumps(report).encode()) > 16 * 1024 * 1024:
        raise ValueError("autonomous result exceeds 16 MiB; narrow the request")
    return registry.append("RESEARCH_NOTES", registration["id"], {"family": FAMILY, "record_type": "RESULT",
        "request_id": registration["request_id"], "request_sha256": registration["request_sha256"],
        "source_sha256": registration["source_sha256"], "report": report, "report_sha256": digest(report)})


def _failure(registry, registration, error):
    try:
        registry.conn.execute("BEGIN IMMEDIATE")
        if _saved(registry, registration) is None:
            registry.append("RESEARCH_NOTES", registration["id"], {"family": FAMILY, "record_type": "FAILED_ATTEMPT",
                "request_id": registration["request_id"], "failure_class": type(error).__name__,
                "financial_account_updated": False,
                "registered_source_snapshot_sha256": registration["source"]["snapshot_sha256"],
                "source_snapshot_status": "REQUIRES_VERIFICATION_ON_RETRY"})
        registry.conn.commit()
    except BaseException:
        registry.conn.rollback()


def _response(record, registration, root):
    if (record["request_sha256"] != registration["request_sha256"]
            or record["source_sha256"] != registration["source_sha256"]
            or digest(record["report"]) != record["report_sha256"]):
        raise ValueError("autonomous result does not match its frozen registration")
    with frozen_market(root, registration["source"]):
        pass
    return {"schema": registration["request"]["schema"], "record_id": record["id"], "registration_id": registration["id"],
        "request_id": registration["request_id"], "request_sha256": registration["request_sha256"],
        "report_sha256": record["report_sha256"], "report": record["report"]}


def _inputs(request, market_root, adapted_manifest, adapted_manifest_sha256):
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        strategy = validate_request(request, now_utc())
    location = source_location(market_root=market_root, adapted_manifest=adapted_manifest,
                               adapted_manifest_sha256=adapted_manifest_sha256)
    return request, location, strategy


def prepare_autonomous_paper_research(root, request, *, market_root=None, adapted_manifest=None,
                                    adapted_manifest_sha256=None, store="demo"):
    """Freeze a bounded request and its source without executing the replay."""
    request, location, strategy = _inputs(request, market_root, adapted_manifest, adapted_manifest_sha256)
    with (research_decimal_context(160), journal_lock(Path(root) / "autonomous-paper"),
          ExperimentRegistry(root, store=store) as registry):
        registration = _registered(registry, request, location, strategy)
        return {"registration_id": registration["id"], "request_id": registration["request_id"],
                "request_sha256": registration["request_sha256"], "source_sha256": registration["source_sha256"],
                "funded_authority": False}


def _registration(registry, registration_id):
    digest_ref(registration_id, "autonomous registration")
    row = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (registration_id,)).fetchone()
    if row is None:
        raise ValueError("unknown autonomous registration")
    record = registry.read_record(*row)
    if record.get("family") != FAMILY or record.get("record_type") != "REGISTRATION":
        raise ValueError("a frozen autonomous registration is required")
    return record


def _run_registered(registry, registration):
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        record = _saved(registry, registration)
        if record is None:
            record = _publish(registry, registration)
        result = _response(record, registration, registry.root)
        registry.conn.commit()
        return result
    except BaseException as error:
        registry.conn.rollback()
        _failure(registry, registration, error)
        raise


def resume_autonomous_paper_research(root, registration_id, *, store="demo"):
    """Use exactly the frozen registration, including after an uncertain worker exit."""
    with (research_decimal_context(160), journal_lock(Path(root) / "autonomous-paper"),
          ExperimentRegistry(root, store=store) as registry):
        return _run_registered(registry, _registration(registry, registration_id))


def saved_autonomous_paper_result(root, registration_id, *, store="demo"):
    """Verify a committed result without running an unfinished registration."""
    if not (Path(root) / "experiments.sqlite3").is_file():
        raise ValueError("an existing autonomous experiment journal is required")
    with ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            registration = _registration(registry, registration_id)
            record = _saved(registry, registration)
            return _response(record, registration, registry.root) if record is not None else None
        finally:
            registry.conn.rollback()


def inspect_autonomous_paper_preparation(root, registration_id, *, store="demo"):
    """Verify source and result identities before a runner starts any work."""
    if not (Path(root) / "experiments.sqlite3").is_file():
        raise ValueError("an existing autonomous experiment journal is required")
    with ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            registration = _registration(registry, registration_id)
            if digest(registration["source"]) != registration["source_sha256"]:
                raise ValueError("frozen autonomous source identity mismatch")
            record = _saved(registry, registration)
            if record is None:
                with frozen_market(root, registration["source"]):
                    pass
            else:
                _response(record, registration, root)
            return {"registration_id": registration_id, "request_id": registration["request_id"],
                    "request_sha256": registration["request_sha256"], "source_sha256": registration["source_sha256"],
                    "result_id": record["id"] if record else None,
                    "current_engine_matches": registration["engine_identity"] == _engine_identity()}
        finally:
            registry.conn.rollback()


def autonomous_paper_research(root, request, *, market_root=None, adapted_manifest=None,
                             adapted_manifest_sha256=None, store="demo"):
    """Run once from frozen inputs; an exact retry retrieves the same native research result."""
    request, location, strategy = _inputs(request, market_root, adapted_manifest, adapted_manifest_sha256)
    with (research_decimal_context(160), journal_lock(Path(root) / "autonomous-paper"),
          ExperimentRegistry(root, store=store) as registry):
        return _run_registered(registry, _registered(registry, request, location, strategy))
