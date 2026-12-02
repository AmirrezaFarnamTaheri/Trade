"""Specialist strategy controllers emitting typed proposals against DecisionFrames."""

from .defensive_macro import (
    DefensiveMacroController,
    FactorRiskSpec,
    OfflineMarginResearchResult,
    evaluate_tmn_borrow_stress,
)
from .majors_swing import (
    BEAR_MAJORS_4,
    BEAR_MAJORS_4_PLUS_GOLD,
    BearMajorsConfig,
    MajorsSwingConfig,
    MajorsSwingController,
    compute_daily_vol_and_kaufman_er,
    evaluate_calm_bear_short_signal,
)
from .maker_quoting import (
    MakerModelVariant,
    MakerSpecialistConfig,
    MakerSpecialistController,
    make_scheduled_maker_replanner,
)
from .rare_conviction_alts import (
    IGNITION_18_CRYPTO,
    BellmanStoppingDecision,
    DomainGateTier,
    RareAltsConfig,
    RareConvictionAltsController,
    evaluate_bellman_continuation,
    expand_bellman_interactions,
)
from .relative_value_arb import (
    ArbitrageEdgeSpec,
    RelativeValueArbConfig,
    RelativeValueArbController,
)

__all__ = [
    "ArbitrageEdgeSpec",
    "BEAR_MAJORS_4",
    "BEAR_MAJORS_4_PLUS_GOLD",
    "BearMajorsConfig",
    "BellmanStoppingDecision",
    "DefensiveMacroController",
    "DomainGateTier",
    "FactorRiskSpec",
    "IGNITION_18_CRYPTO",
    "MajorsSwingConfig",
    "MajorsSwingController",
    "MakerModelVariant",
    "MakerSpecialistConfig",
    "MakerSpecialistController",
    "OfflineMarginResearchResult",
    "RareAltsConfig",
    "RareConvictionAltsController",
    "RelativeValueArbConfig",
    "RelativeValueArbController",
    "compute_daily_vol_and_kaufman_er",
    "evaluate_bellman_continuation",
    "evaluate_calm_bear_short_signal",
    "evaluate_tmn_borrow_stress",
    "expand_bellman_interactions",
    "make_scheduled_maker_replanner",
]
