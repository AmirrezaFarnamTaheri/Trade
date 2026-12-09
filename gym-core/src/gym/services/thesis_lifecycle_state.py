"""Bounded declarations and deterministic projection of the thesis review journal."""

from datetime import timedelta

from ..domain.market_models import fields
from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .investment_thesis import _input_contract, _text
from .research_observations import identifier

MAX_RECORDS = 10000
SCHEMA = "tradinggym-thesis-lifecycle/1"
FAMILY = "THESIS_LIFECYCLE_V1"


def integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an exact integer in {minimum}..{maximum}")


def validate_policy(policy):
    fields(policy, "policy_id max_active_theses max_pending_reviews review_capacity_per_window window_seconds "
           "review_interval_seconds max_evaluation_age_seconds")
    identifier(policy["policy_id"], "policy identity")
    for name in ("max_active_theses", "max_pending_reviews"):
        integer(policy[name], 1, 128, name)
    if policy["review_capacity_per_window"] is not None:
        integer(policy["review_capacity_per_window"], 0, 128, "declared review capacity")
    integer(policy["window_seconds"], 60, 31 * 86400, "capacity window")
    integer(policy["review_interval_seconds"], 1, 31 * 86400, "review interval")
    integer(policy["max_evaluation_age_seconds"], 1, policy["review_interval_seconds"], "evaluation age")


def validate_version(version, now):
    fields(version, "thesis_id version_tag owner_id mandate_id materiality thesis")
    for name in ("thesis_id", "version_tag"):
        identifier(version[name], name)
    for name in ("owner_id", "mandate_id"):
        if version[name] is not None:
            identifier(version[name], name)
    materiality = version["materiality"]
    fields(materiality, "priority basis")
    if materiality["priority"] not in ("UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"):
        raise ValueError("materiality requires an explicit declared priority or UNKNOWN")
    _text(materiality["basis"], "materiality basis")
    thesis = version["thesis"]
    if type(thesis) is not dict or thesis.get("as_of", "missing") is not None:
        raise ValueError("monitoring template as_of must be null; native evaluation supplies the current cutoff")
    _input_contract({**thesis, "as_of": iso(now)}, now)
    if thesis["thesis_id"] != version["thesis_id"]:
        raise ValueError("thesis identity must match its immutable version envelope")


def review_basis(version_id, report):
    # Native receipt and evaluation cut change on an unchanged recheck. The
    # evidence, scenarios, costs, invalidation and status still bind the review.
    stable = {key: value for key, value in report.items()
              if key not in ("consumed_at", "as_of", "report_id", "request_digest")}
    return digest({"version_id": version_id, "report": stable})


def terminal_basis(version_id):
    return digest({"version_id": version_id, "basis": "UNASSESSED_TERMINAL_VERSION"})


class ThesisProjection:
    def __init__(self, records, policy, at):
        self.policy, self.at = policy, at
        self.rules = policy["policy"]
        self.records = [r for r in records if r.get("policy_id") == policy["id"]]
        self.versions = {r["id"]: r for r in self.records if r["record_type"] == "VERSION" and r["admitted"]}
        self.active, self.retired, self.monitoring_ended_at = {}, set(), {}
        self.evaluations, self.reviews = {}, {}
        self._project()
        self.items = {key: self._item(version) for key, version in self.versions.items()}

    def _project(self):
        for row in self.records:
            kind = row["record_type"]
            if kind == "VERSION" and row["admitted"]:
                thesis_id = row["version"]["thesis_id"]
                previous = self.active.get(thesis_id)
                if previous is not None:
                    self.monitoring_ended_at[previous] = parse_ts(row["recorded_at"])
                self.active[thesis_id] = row["id"]
            elif kind == "RETIREMENT":
                version = self.versions[row["version_id"]]
                key = version["version"]["thesis_id"]
                if self.active.get(key) == row["version_id"]:
                    del self.active[key]
                self.monitoring_ended_at.setdefault(row["version_id"], parse_ts(row["recorded_at"]))
                self.retired.add(row["version_id"])
            elif kind == "EVALUATION":
                self.evaluations[row["version_id"]] = row
            elif kind == "REVIEW" and row["performed"]:
                self.reviews[row["version_id"]] = row

    def _item(self, row):
        key, version = row["id"], row["version"]
        lifecycle = ("RETIRED" if key in self.retired else
                     "ACTIVE" if self.active.get(version["thesis_id"]) == key else "SUPERSEDED")
        evaluation, review = self.evaluations.get(key), self.reviews.get(key)
        basis = evaluation["review_basis_sha256"] if evaluation else terminal_basis(key)
        matched = review is not None and review["review_basis_sha256"] == basis
        due = parse_ts(review["recorded_at"] if matched else row["recorded_at"]) + timedelta(seconds=self.rules["review_interval_seconds"])
        # Ending monitoring freezes its deadline clock; it cannot erase a
        # review already due at that native transition or create later ones.
        deadline_at = self.at if lifecycle == "ACTIVE" else self.monitoring_ended_at[key]
        pending = not matched or deadline_at >= due
        if lifecycle == "ACTIVE" and evaluation is None:
            pending = True
        if pending and evaluation is not None and not matched:
            due = min(due, parse_ts(evaluation["recorded_at"]))
        return {"version_id": key, "thesis_id": version["thesis_id"], "version_tag": version["version_tag"],
                "lifecycle": lifecycle, "owner_id": version["owner_id"], "mandate_id": version["mandate_id"],
                "materiality": version["materiality"], "materiality_verified": False,
                "pending_review": pending, "review_due_at": iso(due),
                "latest_evaluation_id": evaluation["id"] if evaluation else None,
                "latest_status": evaluation["report"]["status"] if evaluation else "UNEVALUATED",
                "latest_reason": evaluation["report"].get("reason") if evaluation else "MISSING_MONITORING_EVIDENCE",
                "review_basis_sha256": basis, "latest_review_id": review["id"] if review else None,
                "latest_review_disposition": review["disposition"] if review else None}

    def capacity(self):
        origin = parse_ts(self.policy["recorded_at"])
        interval = timedelta(seconds=self.rules["window_seconds"])
        if self.at < origin:
            raise ValueError("inspection cannot precede policy registration")
        start = origin + ((self.at - origin) // interval) * interval
        used = sum(r["record_type"] == "REVIEW" and r["performed"] and parse_ts(r["recorded_at"]) >= start
                   for r in self.records)
        capacity = self.rules["review_capacity_per_window"]
        remaining = None if capacity is None else max(0, capacity - used)
        pending = sum(item["pending_review"] for item in self.items.values())
        return {"window_start": iso(start), "window_end": iso(start + interval), "declared_capacity": capacity,
                "performed_reviews": used, "remaining_reviews": remaining, "pending_reviews": pending,
                "active_theses": len(self.active), "max_active_theses": self.rules["max_active_theses"],
                "max_pending_reviews": self.rules["max_pending_reviews"], "capacity_authenticity": "UNVERIFIED"}

    def capacity_failures(self):
        value, failures = self.capacity(), []
        if value["remaining_reviews"] is None:
            failures.append("REVIEW_CAPACITY_UNKNOWN")
        elif value["pending_reviews"] > value["remaining_reviews"]:
            failures.append("REVIEW_CAPACITY_EXCEEDED")
        if value["pending_reviews"] > value["max_pending_reviews"]:
            failures.append("REVIEW_BACKLOG_LIMIT_EXCEEDED")
        if value["active_theses"] > value["max_active_theses"]:
            failures.append("ACTIVE_THESIS_LIMIT_EXCEEDED")
        return failures

    def reference_gate(self, version_id, *, freshly_evaluated=False):
        item, version = self.items[version_id], self.versions[version_id]["version"]
        reasons = self.capacity_failures()
        if item["lifecycle"] != "ACTIVE":
            reasons.append("VERSION_NOT_ACTIVE")
        if version["owner_id"] is None or version["mandate_id"] is None:
            reasons.append("OWNER_OR_MANDATE_UNKNOWN")
        if version["materiality"]["priority"] == "UNKNOWN":
            reasons.append("MATERIALITY_UNKNOWN")
        if parse_ts(version["thesis"]["expires_at"]) <= self.at:
            reasons.append("THESIS_EXPIRED")
        evaluation = self.evaluations.get(version_id)
        age = self.at - parse_ts(evaluation["report"]["consumed_at"]) if evaluation is not None else None
        if age is None or not timedelta(0) <= age <= timedelta(seconds=self.rules["max_evaluation_age_seconds"]):
            reasons.append("MONITORING_MISSING_OR_STALE")
        if item["latest_status"] != "HYPOTHETICAL_REVIEW":
            reasons.append("THESIS_NOT_USABLE")
        if item["pending_review"] or item["latest_review_disposition"] != "ACCEPT_FOR_RESEARCH":
            reasons.append("REVIEW_UNRESOLVED_OR_NOT_ACCEPTED")
        if not freshly_evaluated:
            reasons.append("FRESH_EVIDENCE_EVALUATION_REQUIRED_AT_USE")
        return {"eligible_for_research_reference": not reasons, "reasons": reasons,
                "as_of": iso(self.at), "source_authenticity_verified": False, "reviewer_authenticated": False,
                "qualification": "Local documentary research-reference gate at this evaluation only; never financial or promotion authority."}
