"""Value contracts for preregistration and multiplicity evidence."""

from dataclasses import dataclass
from fractions import Fraction
from re import fullmatch

PARTICIPATION_RATIO = "RETURN_CORRELATION_EIGENVALUE_PARTICIPATION_RATIO"
EXPLORATORY_UNQUALIFIED = "EXPLORATORY_UNQUALIFIED"


@dataclass(frozen=True, slots=True)
class PreregistrationRecord:
    question_id: str
    hypothesis: str
    missing_data_rules_sha256: str
    regime_rules_sha256: str
    max_trial_budget: int
    effective_trial_estimator: str

    def __post_init__(self):
        for value in (self.question_id, self.missing_data_rules_sha256, self.regime_rules_sha256):
            if not isinstance(value, str) or not fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError("canonical preregistration digests required")
        if not isinstance(self.hypothesis, str) or not self.hypothesis.strip():
            raise ValueError("preregistered hypothesis required")
        if type(self.max_trial_budget) is not int or self.max_trial_budget < 1:
            raise ValueError("positive trial budget required")
        if self.effective_trial_estimator != PARTICIPATION_RATIO:
            raise ValueError("unsupported preregistered multiplicity estimator")


@dataclass(frozen=True, slots=True)
class MultiplicityAssessmentRecord:
    registration: PreregistrationRecord
    attempt_ids: tuple[str, ...]
    common_sample_sha256: str
    effective_trials: Fraction

    def __post_init__(self):
        if (type(self.registration) is not PreregistrationRecord
                or type(self.attempt_ids) is not tuple
                or any(not isinstance(value, str) or not value for value in self.attempt_ids)
                or len(set(self.attempt_ids)) != len(self.attempt_ids)):
            raise ValueError("unique attempt identifiers and preregistration required")
        if not isinstance(self.common_sample_sha256, str) or not fullmatch(r"[0-9a-f]{64}", self.common_sample_sha256):
            raise ValueError("common sample digest required")
        if (not isinstance(self.effective_trials, Fraction)
                or not 1 <= self.effective_trials <= self.total_trials <= self.registration.max_trial_budget):
            raise ValueError("effective trials must be bounded by all attempts and preregistered budget")

    @property
    def total_trials(self) -> int:
        return len(self.attempt_ids)
