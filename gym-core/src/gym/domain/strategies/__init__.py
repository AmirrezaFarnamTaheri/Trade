"""Specialist strategy controllers emitting typed proposals against DecisionFrames."""

from .defensive_macro import (
    DefensiveMacroController,
    FactorRiskSpec,
    OfflineMarginResearchResult,
    evaluate_ws8a_margin_stress,
)
from .majors_swing import MajorsSwingConfig, MajorsSwingController
from .maker_quoting import (
    MakerModelVariant,
    MakerSpecialistConfig,
    MakerSpecialistController,
    make_scheduled_maker_replanner,
)
from .rare_conviction_alts import (
    DomainGateTier,
    RareAltsConfig,
    RareConvictionAltsController,
)
from .relative_value_arb import (
    ArbitrageEdgeSpec,
    RelativeValueArbConfig,
    RelativeValueArbController,
)

__all__ = [
    "ArbitrageEdgeSpec",
    "DefensiveMacroController",
    "DomainGateTier",
    "FactorRiskSpec",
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
    "evaluate_ws8a_margin_stress",
    "make_scheduled_maker_replanner",
]
