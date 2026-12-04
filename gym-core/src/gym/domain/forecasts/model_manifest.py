"""Decision-time admission of model inputs: cadence, age, phase, coverage and model-byte identity (B2).

The manifest is the economic contract for one model version: which cadence it expects, how old an
input may be, which fit cutoff it was trained under, how much of a decision bucket must be present
and how a gap is treated. Admission returns a named reason instead of a silently stale score.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class AdmissionReason(StrEnum):
    MODEL_BYTES_UNBOUND = "MODEL_BYTES_UNBOUND"
    FEATURE_SCHEMA_UNBOUND = "FEATURE_SCHEMA_UNBOUND"
    FIT_CUTOFF_VIOLATION = "FIT_CUTOFF_VIOLATION"
    WRONG_PHASE = "WRONG_PHASE"
    MISSING_OBSERVATION = "MISSING_OBSERVATION"
    STALE_INPUT = "STALE_INPUT"
    INCOMPLETE_COVERAGE = "INCOMPLETE_COVERAGE"
    UNKNOWN_VOLUME_GAP = "UNKNOWN_VOLUME_GAP"


class GapPolicy(StrEnum):
    ABSTAIN = "ABSTAIN"
    HOLD = "HOLD"


@dataclass(frozen=True, slots=True)
class ModelManifest:
    """Immutable admission contract for one model version."""

    model_sha256: str
    feature_schema_sha256: str
    cadence_seconds: int
    fit_cutoff_ts: datetime
    max_age_seconds: int
    validity_interval_seconds: int
    coverage_floor: float = 1.0
    gap_policy: GapPolicy = GapPolicy.ABSTAIN

    def __post_init__(self) -> None:
        for digest in (self.model_sha256, self.feature_schema_sha256):
            if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError("manifest digests must be lowercase sha256 hex")
        if type(self.cadence_seconds) is not int or self.cadence_seconds <= 0:
            raise ValueError("cadence_seconds must be a positive integer")
        if not isinstance(self.fit_cutoff_ts, datetime) or self.fit_cutoff_ts.tzinfo is None:
            raise ValueError("fit_cutoff_ts must be timezone-aware")
        if type(self.max_age_seconds) is not int or self.max_age_seconds < 0:
            raise ValueError("max_age_seconds must be a nonnegative integer")
        if type(self.validity_interval_seconds) is not int or self.validity_interval_seconds <= 0:
            raise ValueError("validity_interval_seconds must be a positive integer")
        if not 0.0 < self.coverage_floor <= 1.0:
            raise ValueError("coverage_floor must lie in (0, 1]")
        if type(self.gap_policy) is not GapPolicy:
            raise ValueError("gap_policy must be an explicit GapPolicy")

    @property
    def manifest_sha256(self) -> str:
        material = "|".join((
            self.model_sha256,
            self.feature_schema_sha256,
            str(self.cadence_seconds),
            self.fit_cutoff_ts.isoformat(),
            str(self.max_age_seconds),
            str(self.validity_interval_seconds),
            f"{self.coverage_floor:.6f}",
            self.gap_policy.value,
        ))
        return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Admission:
    admitted: bool
    reason: AdmissionReason | None
    bucket_start: datetime
    age_seconds: float | None
    coverage: float | None
    manifest_sha256: str
    model_sha256: str

    @property
    def abstain(self) -> bool:
        return not self.admitted

    def record(self) -> dict:
        """Journal-ready record of the admission decision."""
        return {
            "admitted": self.admitted,
            "reason": self.reason.value if self.reason else None,
            "bucket_start": self.bucket_start.isoformat(),
            "age_seconds": self.age_seconds,
            "coverage": self.coverage,
            "manifest_sha256": self.manifest_sha256,
            "model_sha256": self.model_sha256,
        }


def _aligned_to_cadence(bucket_start: datetime, cadence_seconds: int) -> bool:
    return int(bucket_start.timestamp()) % cadence_seconds == 0


def admit_model_inputs(
    manifest: ModelManifest,
    *,
    model_bytes: bytes,
    feature_schema_sha256: str,
    decision_at: datetime,
    bucket_start: datetime,
    slot_count: int,
    expected_slots: int,
    last_observation_ts: datetime | None,
    unknown_volume_slots: int = 0,
) -> Admission:
    """Decide whether a snapshot may drive a decision, naming the first unmet contract term."""
    if decision_at.tzinfo is None or bucket_start.tzinfo is None:
        raise ValueError("decision clocks must be timezone-aware")

    def verdict(reason: AdmissionReason | None) -> Admission:
        age = (
            (decision_at - last_observation_ts).total_seconds()
            if last_observation_ts is not None
            else None
        )
        coverage = slot_count / expected_slots if expected_slots > 0 else None
        return Admission(
            admitted=reason is None,
            reason=reason,
            bucket_start=bucket_start,
            age_seconds=age,
            coverage=coverage,
            manifest_sha256=manifest.manifest_sha256,
            model_sha256=manifest.model_sha256,
        )

    if hashlib.sha256(model_bytes).hexdigest() != manifest.model_sha256:
        return verdict(AdmissionReason.MODEL_BYTES_UNBOUND)
    if feature_schema_sha256 != manifest.feature_schema_sha256:
        return verdict(AdmissionReason.FEATURE_SCHEMA_UNBOUND)
    if decision_at < manifest.fit_cutoff_ts or bucket_start < manifest.fit_cutoff_ts:
        return verdict(AdmissionReason.FIT_CUTOFF_VIOLATION)
    if not _aligned_to_cadence(bucket_start, manifest.cadence_seconds):
        return verdict(AdmissionReason.WRONG_PHASE)
    if decision_at - bucket_start > timedelta(seconds=manifest.max_age_seconds):
        return verdict(AdmissionReason.STALE_INPUT)
    if last_observation_ts is None:
        return verdict(AdmissionReason.MISSING_OBSERVATION)
    if (decision_at - last_observation_ts).total_seconds() > manifest.max_age_seconds:
        return verdict(AdmissionReason.STALE_INPUT)
    if expected_slots <= 0 or slot_count / expected_slots < manifest.coverage_floor:
        return verdict(AdmissionReason.INCOMPLETE_COVERAGE)
    if unknown_volume_slots > 0 and manifest.gap_policy is GapPolicy.ABSTAIN:
        return verdict(AdmissionReason.UNKNOWN_VOLUME_GAP)
    return verdict(None)


def admissible_phase(manifest: ModelManifest, *, decision_at: datetime) -> datetime:
    """Latest cadence-aligned bucket that the declared validity interval allows at this decision."""
    stamp = int(decision_at.timestamp())
    return datetime.fromtimestamp(
        (stamp // manifest.cadence_seconds) * manifest.cadence_seconds, tz=decision_at.tzinfo
    )
