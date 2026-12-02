"""Unified portfolio combination, nested-OOS MetaAllocator & multi-period research challengers."""

from .meta_allocator import (
    AllocationParadigm,
    MetaAllocationResult,
    MetaAllocator,
    SpecialistStreamRecord,
)
from .multiperiod_challenger import (
    MultiPeriodStep,
    MultiPeriodTrajectoryResult,
    evaluate_multiperiod_challenger,
)
from .paper_sizing import cashflow_returns, portfolio_sizing, rebalance_preview

__all__ = [
    "AllocationParadigm",
    "MetaAllocationResult",
    "MetaAllocator",
    "MultiPeriodStep",
    "MultiPeriodTrajectoryResult",
    "SpecialistStreamRecord",
    "cashflow_returns",
    "evaluate_multiperiod_challenger",
    "portfolio_sizing",
    "rebalance_preview",
]
