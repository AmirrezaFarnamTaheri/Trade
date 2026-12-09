"""Append-only local thesis lifecycle over existing research/experiment journals.

Supplied labels do not authenticate an owner or reviewer. Evaluation results
are computed from native evidence; this module never submits orders or sends
notifications, and queue reads cannot initialize a missing journal.
"""

import json
import sqlite3
from pathlib import Path

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import fields
from ..domain.model import iso, now_utc, parse_ts
from ..domain.strategy import digest
from .claims.sources import EvidenceJournalReader
from .experiment_registry import ExperimentRegistry
from .investment_thesis import _text, evaluate_thesis
from .research_observations import identifier
from .thesis_lifecycle_state import (
    FAMILY,
    MAX_RECORDS,
    SCHEMA,
    ThesisProjection,
    integer,
    review_basis,
    validate_policy,
    validate_version,
)

_FIELDS = {"register_policy": "policy", "register_version": "policy_id version", "evaluate": "version_id",
           "review": "version_id evaluation_id disposition reviewer_id reason", "retire": "version_id reason",
           "queue": "policy_id through as_of"}
_TYPES = {"POLICY", "VERSION", "EVALUATION", "REVIEW", "RETIREMENT"}


def _records(conn, store, through=None):
    rows = conn.execute("""SELECT seq,id,body FROM events WHERE json_extract(body,'$.store')=?
        AND json_extract(body,'$.family')=? AND (? IS NULL OR seq<=?) ORDER BY seq LIMIT ?""",
        (store, FAMILY, through, through, MAX_RECORDS + 1)).fetchall()
    if len(rows) > MAX_RECORDS:
        raise ValueError("thesis lifecycle exceeds bounded journal review scope")
    result, previous, previous_at = [], None, None
    for seq, key, raw in rows:
        body = json.loads(raw)
        if (digest(body) != key or body.get("previous_event_sha256") != previous
                or body.get("record_type") not in _TYPES or body.get("store") != store):
            raise ValueError("thesis lifecycle digest, chain or schema mismatch")
        recorded_at = parse_ts(body["recorded_at"])
        if previous_at is not None and recorded_at < previous_at:
            raise ValueError("native lifecycle receipt clock regressed in saved history")
        result.append({"id": key, **body, "seq": seq})
        previous, previous_at = key, recorded_at
    return result


def _entry(records, key, kind):
    for row in records:
        if row["id"] == key and row["record_type"] == kind:
            return row
    raise ValueError("unknown thesis lifecycle identity in this store/snapshot")


class _Lifecycle:
    def __init__(self, registry, request, evidence_root):
        self.registry, self.request, self.evidence_root = registry, request, evidence_root
        self.now = now_utc()
        self.records = _records(registry.conn, registry.store)
        if self.records and parse_ts(self.records[-1]["recorded_at"]) > self.now:
            raise ValueError("native lifecycle clock cannot move behind its saved history")

    @property
    def operation_digest(self):
        source = str(Path(self.evidence_root).resolve()) if self.evidence_root is not None else None
        return digest({"request": self.request, "explicit_evidence_root": source})

    def append(self, kind, parent, body):
        event = self.registry.append("EXPERIMENT" if kind == "POLICY" else "RESEARCH_NOTES", parent,
            {"family": FAMILY, "record_type": kind, "operation_id": self.request["request_id"],
             "request_sha256": self.operation_digest,
             "previous_event_sha256": self.records[-1]["id"] if self.records else None, **body})
        if parse_ts(event["recorded_at"]) < self.now:
            raise ValueError("native lifecycle receipt clock cannot precede operation evaluation")
        return event

    def policy(self, key):
        return _entry(self.records, key, "POLICY")

    def version(self):
        version = _entry(self.records, self.request["version_id"], "VERSION")
        if not version["admitted"]:
            raise ValueError("a denied version registration is not an active thesis version")
        policy = self.policy(version["policy_id"])
        return version, policy, ThesisProjection(self.records, policy, self.now)

    def register_policy(self):
        policy = self.request["policy"]
        validate_policy(policy)
        if any(r["record_type"] == "POLICY" and r["policy"]["policy_id"] == policy["policy_id"] for r in self.records):
            raise ValueError("policy identity is immutable; retry its exact original request")
        return self.append("POLICY", None, {"policy": policy, "owner_authorization": "UNVERIFIED"})

    def register_version(self):
        policy, version = self.policy(self.request["policy_id"]), self.request["version"]
        validate_version(version, self.now)
        same = [r for r in self.records if r["record_type"] == "VERSION" and
                (r["version"]["thesis_id"], r["version"]["version_tag"]) == (version["thesis_id"], version["version_tag"])]
        if any(r["version"] != version or r["policy_id"] != policy["id"] for r in same):
            raise ValueError("thesis version tag cannot redefine an earlier admitted or denied declaration")
        if any(r["admitted"] for r in same):
            raise ValueError("version already admitted; retry its exact original operation")
        records = [r for r in self.records if r["record_type"] == "VERSION" and r["admitted"]]
        if any(r["version"]["thesis_id"] == version["thesis_id"] and r["policy_id"] != policy["id"] for r in records):
            raise ValueError("a thesis cannot move policies to reset its recorded capacity or history")
        before = ThesisProjection(self.records, policy, self.now)
        candidate = {"id": "pending-version", "record_type": "VERSION", "policy_id": policy["id"],
                     "version": version, "admitted": True, "recorded_at": iso(self.now)}
        projected = ThesisProjection([*self.records, candidate], policy, self.now)
        failures = projected.capacity_failures()
        return self.append("VERSION", policy["id"], {"policy_id": policy["id"], "version": version,
            "admitted": not failures, "admission_failures": failures,
            "supersedes_version_id": before.active.get(version["thesis_id"]) if not failures else None,
            "capacity_before": before.capacity(), "projected_capacity": projected.capacity()})

    def evaluate(self):
        version, policy, before = self.version()
        if before.items[version["id"]]["lifecycle"] != "ACTIVE":
            raise ValueError("evaluate the active version; superseded and retired evidence stays historical")
        report = self._native_report(version)
        completed_at = now_utc()
        if completed_at < self.now:
            raise ValueError("native lifecycle clock cannot regress during evaluation")
        self.now = completed_at
        basis = review_basis(version["id"], report)
        candidate = {"id": "pending-evaluation", "record_type": "EVALUATION", "policy_id": policy["id"],
                     "version_id": version["id"], "report": report, "review_basis_sha256": basis,
                     "recorded_at": iso(self.now)}
        after = ThesisProjection([*self.records, candidate], policy, self.now)
        item = after.items[version["id"]]
        return self.append("EVALUATION", version["id"], {"policy_id": policy["id"], "version_id": version["id"],
            "report": report, "report_sha256": digest(report), "review_basis_sha256": basis,
            "previous_evaluation_id": before.items[version["id"]]["latest_evaluation_id"],
            "transition": {"from": before.items[version["id"]]["latest_status"], "to": item["latest_status"]},
            "source_observation_ids": _source_ids(report), "pending_review": item["pending_review"],
            "capacity": after.capacity(), "reference_gate": after.reference_gate(version["id"], freshly_evaluated=True)})

    def _native_report(self, version):
        template = version["version"]["thesis"]
        if self.now >= parse_ts(template["expires_at"]):
            return {"status": "ABSTAIN", "reason": "THESIS_EXPIRED", "facts": [], "invalidation": [],
                    "consumed_at": iso(self.now), "funded_authority": False, "order_submitted": False}
        if self.evidence_root is None:
            return {"status": "ABSTAIN", "reason": "EVIDENCE_JOURNAL_UNAVAILABLE", "facts": [], "invalidation": [],
                    "consumed_at": iso(self.now), "funded_authority": False, "order_submitted": False}
        try:
            with EvidenceJournalReader(Path(self.evidence_root) / "research_protocol.sqlite3",
                                       store=self.registry.store, clock=lambda: self.now) as reader:
                # evaluate_thesis owns its own consistent read transaction. The
                # reader's constructor snapshot is only schema/integrity validation.
                reader.conn.rollback()
                return evaluate_thesis(reader, {**template, "as_of": iso(self.now)})
        except (ValueError, OSError, sqlite3.Error) as error:
            return {"status": "ABSTAIN", "reason": "NATIVE_EVALUATION_FAILED", "error": str(error)[:1000],
                    "facts": [], "invalidation": [], "consumed_at": iso(self.now),
                    "funded_authority": False, "order_submitted": False}

    def review(self):
        version, policy, state = self.version()
        identifier(self.request["reviewer_id"], "declared reviewer")
        _text(self.request["reason"], "review reason")
        disposition = self.request["disposition"]
        if disposition not in ("ACCEPT_FOR_RESEARCH", "ACKNOWLEDGE", "REJECT"):
            raise ValueError("unsupported local review disposition")
        item, capacity = state.items[version["id"]], state.capacity()
        failures = self._review_failures(version, state)
        if capacity["remaining_reviews"] is None or capacity["remaining_reviews"] <= 0:
            failures.append("REVIEW_CAPACITY_UNAVAILABLE")
        return self.append("REVIEW", version["id"], {"policy_id": policy["id"], "version_id": version["id"],
            "evaluation_id": self.request["evaluation_id"], "review_basis_sha256": item["review_basis_sha256"],
            "disposition": disposition, "reviewer_id": self.request["reviewer_id"], "reason": self.request["reason"],
            "performed": not failures, "failures": failures, "reviewer_authenticated": False,
            "capacity_before": capacity, "eligible_for_research_reference": False})

    def _review_failures(self, version, state):
        item, failures = state.items[version["id"]], []
        if self.request["evaluation_id"] != item["latest_evaluation_id"]:
            failures.append("REVIEW_MUST_BIND_LATEST_EVALUATION")
        if item["latest_evaluation_id"] is None and item["lifecycle"] == "ACTIVE":
            failures.append("ACTIVE_THESIS_REQUIRES_NATIVE_EVALUATION")
        if self.request["disposition"] == "ACCEPT_FOR_RESEARCH":
            ignored = {"REVIEW_UNRESOLVED_OR_NOT_ACCEPTED", "FRESH_EVIDENCE_EVALUATION_REQUIRED_AT_USE",
                       "REVIEW_CAPACITY_EXCEEDED", "REVIEW_BACKLOG_LIMIT_EXCEEDED"}
            failures.extend(r for r in state.reference_gate(version["id"])["reasons"] if r not in ignored)
        return failures

    def retire(self):
        version, policy, state = self.version()
        _text(self.request["reason"], "retirement reason")
        if state.items[version["id"]]["lifecycle"] == "RETIRED":
            raise ValueError("retirement is immutable; retry its original operation")
        return self.append("RETIREMENT", version["id"], {"policy_id": policy["id"], "version_id": version["id"],
            "reason": self.request["reason"], "previous_lifecycle": state.items[version["id"]]["lifecycle"],
            "unresolved_review_retained": state.items[version["id"]]["pending_review"]})


def _source_ids(report):
    return sorted({row["observation_id"] for row in report.get("facts", [])} |
                  {row["observation_id"] for row in report.get("invalidation", [])} | set(report.get("related_ids", [])))


def _queue(root, request, store):
    path = Path(root) / "experiments.sqlite3"
    if path.is_symlink() or not path.is_file():
        raise ValueError("queue inspection requires an existing regular experiment journal")
    if request["as_of"] is not None and type(request["as_of"]) is not str:
        raise ValueError("queue inspection time must be a zoned timestamp or explicit null")
    through, at = request["through"], now_utc() if request["as_of"] is None else parse_ts(request["as_of"])
    if through is not None:
        integer(through, 0, 2**63 - 1, "snapshot boundary")
    if at > now_utc():
        raise ValueError("queue inspection time cannot be in the future")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        if conn.execute("PRAGMA user_version").fetchone() != (1,) or conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("unsupported or damaged experiment journal")
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        triggers = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if tables != {"events"} or triggers != {"frozen_event", "retain_event"}:
            raise ValueError("unsupported experiment schema or retention triggers")
        maximum = conn.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
        through = maximum if through is None else through
        if through > maximum:
            raise ValueError("queue snapshot boundary is beyond recorded events")
        records = _records(conn, store, through)
        if records and parse_ts(records[-1]["recorded_at"]) > at:
            raise ValueError("queue time cannot precede its native event boundary")
        policy = _entry(records, request["policy_id"], "POLICY")
        state = ThesisProjection(records, policy, at)
        items = sorted(state.items.values(), key=lambda item: (item["review_due_at"], item["version_id"]))
        return {"policy_id": policy["id"], "through": through, "as_of": iso(at),
                "journal_head_sha256": records[-1]["id"] if records else None,
                "queue_items": [item for item in items if item["pending_review"]], "versions": items,
                "capacity": state.capacity(), "admission_failures": state.capacity_failures(),
                "denied_registration_ids": [r["id"] for r in state.records if r["record_type"] == "VERSION" and not r["admitted"]],
                "observation_scope": "SAVED_JOURNAL_ONLY; every proposed reference use requires a fresh evaluate action",
                "process_liveness": "UNKNOWN", "eligible_for_research_reference": False}
    finally:
        conn.close()


def thesis_lifecycle_action(root, request, *, evidence_root=None, store="demo"):
    """Strict local adapter. An evidence path is an explicit argument, never JSON."""
    if (type(request) is not dict or request.get("schema") != SCHEMA or type(request.get("action")) is not str
            or request["action"] not in _FIELDS or store not in ("demo", "live")):
        raise ValueError("unsupported thesis lifecycle request/store")
    action = request["action"]
    fields(request, "schema action " + ("" if action == "queue" else "request_id ") + _FIELDS[action])
    try:
        encoded = json.dumps(request, allow_nan=False)
    except (ValueError, TypeError, RecursionError) as error:
        raise ValueError("thesis lifecycle input requires finite bounded JSON") from error
    if len(encoded.encode()) > 1024 * 1024:
        raise ValueError("thesis lifecycle input exceeds 1 MiB")
    for key in ("policy_id", "version_id", "evaluation_id"):
        if key in request and not (key == "evaluation_id" and request[key] is None):
            digest_ref(request[key], key)
    if evidence_root is not None and action != "evaluate":
        raise ValueError("an explicit evidence root applies only to native evaluation")
    if action == "queue":
        return {"schema": SCHEMA, "action": action, **_queue(root, request, store), "funded_authority": False,
                "order_submitted": False, "promotion_authority": False}
    identifier(request["request_id"], "operation identity")
    if action != "register_policy" and not (Path(root) / "experiments.sqlite3").is_file():
        raise ValueError("this action requires an existing thesis lifecycle journal")
    with ExperimentRegistry(root, store=store) as registry:
        return _mutate(registry, request, evidence_root)


def _mutate(registry, request, evidence_root):
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        service = _Lifecycle(registry, request, evidence_root)
        prior = [r for r in service.records if r["operation_id"] == request["request_id"]]
        if prior:
            if len(prior) != 1 or prior[0]["request_sha256"] != service.operation_digest:
                raise ValueError("operation identity belongs to a different immutable lifecycle request")
            event = {key: value for key, value in prior[0].items() if key != "seq"}
        else:
            event = getattr(service, request["action"])()
        registry.conn.commit()
        return {"schema": SCHEMA, "action": request["action"], "event": event, "idempotent": bool(prior),
                "funded_authority": False, "order_submitted": False, "promotion_authority": False,
                "owner_authorization": "UNVERIFIED", "independent_custody": False, "process_liveness": "UNKNOWN"}
    except BaseException:
        registry.conn.rollback()
        raise
