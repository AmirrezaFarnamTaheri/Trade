"""Research governance: trial multiplicity, checkpoint enforcement, and R01-R18 qualification."""

from .qualification import (
    EIGHT_ATTRIBUTION_FACTORS,
    FAMILY_NULL_BENCHMARKS,
    DegradationMode,
    DegradationObservation,
    QualificationEvidenceInput,
    QualificationRecord,
    compute_ex_ante_power,
    diagnose_degradation,
    estimate_effective_sample_size,
    evaluate_r01_r18_qualification,
)

__all__ = [
    "EIGHT_ATTRIBUTION_FACTORS",
    "FAMILY_NULL_BENCHMARKS",
    "DegradationMode",
    "DegradationObservation",
    "QualificationEvidenceInput",
    "QualificationRecord",
    "compute_ex_ante_power",
    "diagnose_degradation",
    "estimate_effective_sample_size",
    "evaluate_r01_r18_qualification",
]
