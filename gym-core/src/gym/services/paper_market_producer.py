"""Frozen native market derivations published into the recurring PAPER controller."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    require_decision_instruments,
)
from ..domain.paper_market_producer import (
    INPUT_SCHEMA_V2,
    INPUT_SCHEMA_V3,
    SOURCE_KIND,
    NoNewNativeBar,
    require_instruments,
    validate_request,
)
from ..domain.persistent_paper import INSTRUMENT_SCHEMA as INSTRUMENT_DECISION_SCHEMA
from ..domain.persistent_paper import MAX_REVISIONS, account_publication_cutoff
from ..domain.persistent_paper import SCHEMA as DECISION_SCHEMA
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .autonomous_paper_sources import freeze_source, frozen_market
from .experiment_registry import ExperimentRegistry
from .local_data_files import safe_path
from .paper_account_history import pending_account_operations, read_account_history
from .paper_controller_inputs import publish_controller_input
from .paper_market_producer_source import evaluate_source
from .paper_snapshot_pages import JournalRecordSequence
from .persistent_paper import read_paper_account
from .readonly_experiment_registry import ReadOnlyExperimentRegistry
from .research_observations import validate_evidence
from .research_protocol import ResearchProtocol
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PAPER_MARKET_PRODUCER_V1"


def _engine():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.paper_market_producer",),
                                            lockfile=package.parents[1] / "uv.lock")


def producer_records(registry, producer_id):
    found = registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='PRODUCER_REQUEST' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.producer_id')=? ORDER BY seq LIMIT ?", (FAMILY, registry.store, producer_id, MAX_REVISIONS)).fetchall()
    if len(found) >= MAX_REVISIONS:
        raise ValueError("native producer history exceeds its bounded scope")
    return JournalRecordSequence(registry, [row[0] for row in found])


def saved_producer_result(registry, record):
    found = registry.conn.execute("SELECT id,body FROM events WHERE parent=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='PRODUCER_RESULT' AND json_extract(body,'$.store')=? LIMIT 2",
        (record["id"], FAMILY, registry.store)).fetchall()
    if len(found) > 1:
        raise ValueError("duplicate native producer result")
    return registry.read_record(*found[0]) if found else None


def _account(root, request, store):
    account = read_paper_account(root, request["mandate"]["account_id"], store=store)
    if account["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA:
        require_decision_instruments(account, request)
    else:
        if account.get("quote_asset", "USDT") != request["mandate"]["quote_asset"]:
            raise ValueError("native producer quote denomination differs from the canonical account")
        if account.get("instruments") != request.get("instruments"):
            raise ValueError("native producer must retain the account's immutable instrument contracts")
    require_instruments(request, now_utc())
    if (account["state_id"] != request["expected_account_state_id"]
            or account["revision"] != request["expected_account_revision"]):
        raise ValueError("native producer expected account state or revision is stale")
    if any(account[key] != request["mandate"][key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("native producer cannot cross its canonical account scope")
    with ExperimentRegistry(root, store=store) as registry:
        pending = pending_account_operations(registry, account["account_id"])
    if pending or account["pending_order_ids"] or account["report"]["account"]["reconciliation_breaks"]:
        raise ValueError("native producer requires recovery of unfinished canonical operations and orders")
    cutoff = account_publication_cutoff(account)
    if now_utc() < cutoff:
        raise ValueError("native producer must wait for the account publication and financial cutoff")
    return account


def _normalized(value):
    return json.loads(json.dumps(value, default=lambda item: iso(item) if isinstance(item, datetime) else str(item),
                                allow_nan=False))


def producer_configuration(request, paths):
    return {"paths": paths, "request": {key: value for key, value in request.items()
        if key not in ("request_id", "sequence", "expected_account_state_id", "expected_account_revision")}}


def _register(registry, request, paths):
    identity = digest({"request": request, "paths": paths, "store": registry.store})
    previous = producer_records(registry, request["producer_id"])
    found = [record for record in previous if record["request_id"] == request["request_id"]]
    if found:
        if len(found) != 1 or found[0]["request_sha256"] != identity:
            raise ValueError("native producer identity is bound to different inputs or paths")
        return found[0]
    if len(previous) >= MAX_REVISIONS - 1 or request["sequence"] != len(previous) + 1:
        raise ValueError("native producer sequence must be the next bounded identity")
    if previous:
        if producer_configuration(request, paths) != producer_configuration(previous[0]["request"], previous[0]["paths"]):
            raise ValueError("native producer identity cannot change its source, strategy, mandate or controls")
        if saved_producer_result(registry, previous[-1]) is None:
            raise ValueError("resume the unfinished producer request before admitting a new identity")
    if now_utc() >= instant(request["rights"]["expires_at"]):
        raise ValueError("native producer source permission declaration expired")
    account = _account(registry.root, request, registry.store)
    market_root = safe_path(paths["market_root"], directory=True)
    source = freeze_source(registry.root, {"kind": "NATIVE_MARKET_DB", "path": str(market_root)})
    consumed = now_utc()
    data = _normalized(evaluate_source(registry.root, source, request, account, consumed))
    _new_bar(previous, data)
    _account(registry.root, request, registry.store)
    body = json.loads(json.dumps({"family": FAMILY, "record_type": "PRODUCER_REQUEST",
        "producer_id": request["producer_id"], "request_id": request["request_id"], "sequence": request["sequence"],
        "account_id": account["account_id"], "request": request, "request_sha256": identity, "paths": paths,
        "account_state_id": account["state_id"], "account_revision": account["revision"], "source": source,
        "derived": data, "derived_sha256": digest(data), "source_consumed_at": iso(consumed),
        "computed_at": iso(now_utc()), "source_identity": _engine(),
        "funded_authority": False}, default=str, allow_nan=False))
    return registry.append("EXPERIMENT", account["state_id"], body)


def _new_bar(previous, data):
    if not previous:
        return
    old = {row["symbol"]: row for row in previous[-1]["derived"]["signals"]}
    for row in data["signals"]:
        if row["symbol"] in old and instant(row["last_bar"]["avail"]) <= instant(old[row["symbol"]]["last_bar"]["avail"]):
            raise NoNewNativeBar("native producer requires a new closed bar; old signals cannot be republished as new")


def _observation(record, signal):
    request, bar = record["request"], signal["last_bar"]
    target = "1" if signal["native_action"] == "BUY_REQUEST" else "-1" if signal["native_action"] == "SELL_REQUEST" else "0"
    return {"source_id": "native-market-producer", "series": record["id"][:48],
        "subject": "paper:" + signal["symbol"], "kind": "FUNDAMENTAL", "unit": "dimensionless", "value": target,
        "published_at": record["computed_at"], "revision_at": None, "measured_at": bar["end"],
        "evidence": {"reporting_context": {"taxonomy": "native-paper-computation", "concept": "ClosedBarStrategyAction",
            "period_start": record["derived"]["window_start"], "period_end": bar["end"], "basis": "DURATION",
            "dimensions": {"instrument": "paper:" + signal["symbol"], "venue": request["venue"],
                           "strategy": request["strategy"]["id"]}},
            "measure": {"kind": "RATIO", "currency": None, "scale": 0},
            "document": {"uri": "urn:tradinggym:native-producer:" + record["id"], "sha256": record["derived_sha256"],
                         "locator": "native-signal:" + signal["symbol"], "authority": "UNKNOWN"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": request["rights"]["allowed_uses"],
                       "basis": request["rights"]["basis"], "expires_at": request["rights"]["expires_at"]},
            "revision": 0, "supersedes": [], "status": "ACTIVE", "expires_at": request["rights"]["expires_at"]}}


def _bound_envelope(record, observations, published):
    request = record["request"]
    proposals, signals = [], []
    for signal, observation in zip(record["derived"]["signals"], observations, strict=True):
        action = {"BUY_REQUEST": "ENTRY", "SELL_REQUEST": "EXIT"}.get(signal["native_action"], "HOLD")
        instrument = "paper:" + signal["symbol"]
        proposals.append({"proposal_id": signal["signal_id"], **{key: request["mandate"][key]
            for key in ("owner_id", "mandate_id", "account_id", "venue_id")}, "instrument_id": instrument,
            "purpose": request["purpose"], "available_at": iso(published), "horizon_seconds": request["horizon_seconds"],
            "target_weight": request["target_weight"] if action == "ENTRY" else "0", "priority": 1,
            "evidence": [{key: observation[key] for key in ("source_id", "series", "subject", "kind", "unit")}]})
        signals.append({"signal_id": signal["signal_id"], "instrument_id": instrument,
                        "action": action, "available_at": iso(published)})
    versioned = "instruments" in request
    return {"schema": INPUT_SCHEMA_V3 if versioned else INPUT_SCHEMA_V2,
        "producer_id": request["producer_id"], "sequence": request["sequence"],
        "produced_at": iso(published), "rights": request["rights"], "signals": signals,
        "source_context": {"kind": SOURCE_KIND, "producer_record_id": record["id"],
            "account_state_id": record["account_state_id"], "account_revision": record["account_revision"],
            "market_snapshot_sha256": record["source"]["snapshot_sha256"], "max_bar_age_seconds": request["max_bar_age_seconds"],
            "bar_available_at": min(row["last_bar"]["avail"] for row in record["derived"]["signals"])},
        "decision": {"schema": INSTRUMENT_DECISION_SCHEMA if versioned else DECISION_SCHEMA,
            **({"instruments": request["instruments"]} if versioned else {}),
            "environment": "paper", "simulation": request["simulation"],
            "as_of": iso(published), "expires_at": iso(published + timedelta(seconds=request["expires_seconds"])),
            "mandate": request["mandate"], "markets": record["derived"]["markets"], "proposals": proposals}}


def _envelope(record, observations, published):
    return _bound_envelope(record, observations, published)


def _publish(registry, record):
    if _engine() != record["source_identity"] or digest(record["derived"]) != record["derived_sha256"]:
        raise ValueError("unfinished native producer requires its original derivation/runtime")
    _require_current_record(registry, record)
    observations = [_observation(record, signal) for signal in record["derived"]["signals"]]
    evidence_root = safe_path(record["paths"]["evidence_root"], directory=True, create=True)
    with ResearchProtocol(evidence_root, store=registry.store, clock=now_utc) as journal:
        imported = journal.ingest_observations({"observations": observations})
    published = now_utc()
    _require_current_record(registry, record)
    envelope = _envelope(record, observations, published)
    from ..domain.paper_controller import validate_input
    validate_input(envelope)
    report = {"envelope": envelope, "input_core_sha256": digest(envelope), "observation_ids": imported["imported_ids"],
        "source_snapshot_sha256": record["source"]["snapshot_sha256"], "computed_at": record["computed_at"],
        "published_at": iso(published), "original_collector_through": record["derived"]["collector_through"],
        "original_bar_clocks": {row["symbol"]: row["last_bar"]["avail"] for row in record["derived"]["signals"]},
        "strategy": record["request"]["strategy"], "native_actions": [row["native_action"] for row in record["derived"]["signals"]],
        "financial_account_updated": False, "source_authenticity_verified": False, "rights_verified": False,
        "funded_authority": False, "order_submitted": False}
    _verify_report(record, report)
    _require_current_record(registry, record)
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        # The account comparison and immutable result append share the native
        # registry write lock. A separate account actor cannot advance between.
        _verify_publication_head(registry, record)
        result = registry.append("RESEARCH_NOTES", record["id"], {"family": FAMILY, "record_type": "PRODUCER_RESULT",
            "producer_id": record["producer_id"], "account_id": record["account_id"], "report": report, "report_sha256": digest(report)})
        producer_receipt(record, result)
        registry.conn.commit()
        return result
    except BaseException:
        registry.conn.rollback()
        raise


def _require_current_record(registry, record):
    _account(registry.root, record["request"], registry.store)
    _require_source_clocks(record)
    with frozen_market(registry.root, record["source"]):
        pass


def _require_source_clocks(record):
    request, data, consumed = record["request"], record["derived"], now_utc()
    require_instruments(request, consumed)
    if not max(instant(record["computed_at"]), instant(record["recorded_at"])) <= consumed < instant(request["rights"]["expires_at"]):
        raise ValueError("producer publication precedes its receipt or follows source permission expiry")
    deadlines = [(data["collector_through"], request["publication_max_age_seconds"])]
    deadlines.extend((signal["last_bar"]["avail"], request["max_bar_age_seconds"]) for signal in data["signals"])
    deadlines.extend((market[key], request["mandate"]["max_quote_age_seconds"])
                     for market in data["markets"] for key in ("observed_at", "available_at"))
    if any(not timedelta(0) <= consumed - instant(stamp) <= timedelta(seconds=age) for stamp, age in deadlines):
        raise ValueError("original native source clocks are stale or future at producer publication")


def _verify_publication_head(registry, record):
    # Native account writers acquire their file lock before the SQLite writer
    # lock. Never call read_paper_account while holding this SQLite transaction.
    # The previously verified immutable state must still be the current head.
    history = read_account_history(registry, record["account_id"])
    if not history or (history[-1]["id"], history[-1]["revision"]) != (record["account_state_id"], record["account_revision"]):
        raise ValueError("native producer expected account state or revision is stale at publication")
    if pending_account_operations(registry, record["account_id"]):
        raise ValueError("native producer publication is blocked by an unfinished canonical operation")
    _require_source_clocks(record)


def producer_receipt(record, result):
    report = result["report"]
    if result["report_sha256"] != digest(report) or digest(report["envelope"]) != report["input_core_sha256"]:
        raise ValueError("native producer output identity mismatch")
    if (result.get("family") != FAMILY or result.get("record_type") != "PRODUCER_RESULT"
            or result.get("parent") != record["id"]
            or any(result.get(key) != record[key] for key in ("producer_id", "account_id", "store"))):
        raise ValueError("native producer result scope differs from its immutable registration")
    _verify_report(record, report)
    if instant(result["recorded_at"]) < instant(report["published_at"]):
        raise ValueError("native producer publication precedes its declared output receipt")
    return {"producer_record_id": record["id"], "result_id": result["id"], "report_sha256": result["report_sha256"], **report}


def _verify_report(record, report):
    verify_producer_record(record)
    published = instant(report["published_at"])
    observations = [_observation(record, signal) for signal in record["derived"]["signals"]]
    expected = _bound_envelope(record, observations, published)
    from ..domain.paper_controller import validate_input
    validate_input(expected)
    bindings = ((report["envelope"], expected), (report["source_snapshot_sha256"], record["source"]["snapshot_sha256"]),
        (report["computed_at"], record["computed_at"]), (report["original_collector_through"], record["derived"]["collector_through"]),
        (report["original_bar_clocks"], {row["symbol"]: row["last_bar"]["avail"] for row in record["derived"]["signals"]}),
        (report["strategy"], record["request"]["strategy"]),
        (report["native_actions"], [row["native_action"] for row in record["derived"]["signals"]]),
        (report["observation_ids"], [_observation_id(row, record["store"]) for row in observations]))
    if (any(actual != expected for actual, expected in bindings)
            or published < max(instant(record["computed_at"]), instant(record["recorded_at"]))
            or any(report.get(key) is not False for key in ("financial_account_updated", "source_authenticity_verified",
                                                          "rights_verified", "funded_authority", "order_submitted"))):
        raise ValueError("native producer output differs from its original registered source and computation")


def _observation_id(row, store):
    evidence, context_id = validate_evidence(row)
    return digest({**row, "evidence": evidence, "context_id": context_id, "store": store,
                   "source_authenticity_verified": False, "rights_verified": False, "origin": "USER_SUPPLIED_OBSERVATION"})


def verify_producer_record(record):
    request = validate_request(record["request"])
    identity = digest({"request": request, "paths": record["paths"], "store": record["store"]})
    bindings = ((record.get("family"), FAMILY), (record.get("record_type"), "PRODUCER_REQUEST"),
        (record["producer_id"], request["producer_id"]), (record["request_id"], request["request_id"]),
        (record["sequence"], request["sequence"]), (record["account_id"], request["mandate"]["account_id"]),
        (record["account_state_id"], request["expected_account_state_id"]), (record["parent"], record["account_state_id"]),
        (record["account_revision"], request["expected_account_revision"]),
        (record["derived_sha256"], digest(record["derived"])), (record["request_sha256"], identity))
    if any(actual != expected for actual, expected in bindings):
        raise ValueError("native producer registration differs from its original source, scope or request")


def source_path_identity(value):
    # A completed receipt can be redelivered after an original source directory
    # is retired. New acquisition/write paths are still checked by safe_path.
    if not isinstance(value, (str, Path)) or not str(value) or ".." in Path(value).parts:
        raise ValueError("producer path must not contain parent traversal")
    return str(Path(os.path.abspath(value)))


def produce_paper_controller_input(root, request, *, market_root, evidence_root, inbox_root, store="demo"):
    """Derive once from a fresh native snapshot; deliver immutable inputs on retry."""
    request = validate_request(request)
    root = safe_path(root, directory=True)
    if not (root / "experiments.sqlite3").is_file():
        raise ValueError("an existing canonical paper account is required")
    paths = {"market_root": source_path_identity(market_root), "evidence_root": source_path_identity(evidence_root),
             "inbox_root": source_path_identity(inbox_root)}
    with (research_decimal_context(160), journal_lock(root / "native-paper-producer"),
          ExperimentRegistry(root, store=store) as registry):
        record = _register(registry, request, paths)
        result = saved_producer_result(registry, record) or _publish(registry, record)
        response = producer_receipt(record, result)
        response["delivery"] = publish_controller_input(paths["inbox_root"], response["envelope"])
        return response


def verify_producer_input(root, registry, envelope, account, *, seed=None, paths=None):
    """New native admission must still match its producer's exact capital and bytes."""
    context = envelope["source_context"]
    record = registry.read(context["producer_record_id"])
    if (record.get("family") != FAMILY or record.get("record_type") != "PRODUCER_REQUEST"
            or record["producer_id"] != envelope["producer_id"] or record["account_id"] != account["account_id"]):
        raise ValueError("controller producer source belongs to a different account or kind")
    result = saved_producer_result(registry, record)
    if result is None or producer_receipt(record, result)["envelope"] != envelope:
        raise ValueError("controller input differs from its immutable native producer result")
    if seed is not None and producer_configuration(record["request"], record["paths"]) != producer_configuration(seed, paths):
        raise ValueError("native input differs from the controller's immutable producer configuration")
    if (account["state_id"] != context["account_state_id"] or account["revision"] != context["account_revision"]):
        raise ValueError("controller cannot retarget a producer signal against changed canonical capital")
    with frozen_market(root, record["source"]):
        pass


def read_paper_market_producer(root, producer_id, *, store="demo"):
    """Project immutable producer progress; historical results retain their clocks."""
    from ..domain.decision_contracts import identifier
    identifier(producer_id, "producer ID")
    root = safe_path(root, directory=True)
    if not (root / "experiments.sqlite3").is_file():
        raise ValueError("an existing canonical paper account is required")
    with ReadOnlyExperimentRegistry(root, store=store) as registry:
        rows = []
        for record in producer_records(registry, producer_id):
            saved = saved_producer_result(registry, record)
            rows.append({"producer_record_id": record["id"], "request_id": record["request_id"],
                "sequence": record["sequence"], "account_id": record["account_id"],
                "account_state_id": record["account_state_id"], "computed_at": record["computed_at"],
                "state": "PUBLISHED" if saved else "PENDING_PUBLICATION",
                "result": producer_receipt(record, saved) if saved else None})
    return {"producer_id": producer_id, "store": store, "records": rows, "funded_authority": False,
            "publication_scope": "IMMUTABLE_JOURNAL_RESULT", "delivery_inspected": False,
            "delivery_availability": "NOT_INSPECTED"}
