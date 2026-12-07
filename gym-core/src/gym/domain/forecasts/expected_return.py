"""The one named boundary where a sleeve score becomes an expected return.

B2 of the consolidation plan. Before this module the same conversion appeared four times in library
code, each repeating the score scale, the information-coefficient prior and the bps-to-decimal step:

| Site | Form |
|---|---|
| `domain/covariance_models.s1_s5_gross_return` | `mean(present sleeves) * 20.0`, `ic_prior=0.08`, `/ 10000.0` |
| `services/forward/champion_v2_journal` (slow allocation) | the same, hand-inlined |
| `services/forward/forward_helpers` (self-financing arm) | the same, `mu_bps / 10000.0` |
| `scripts/instant_gate_check`, `scripts/record_mix_journal_v2` | the same, with an explicit regime multiplier |

Editing `ic_prior` or the score scale in one place used to leave the reference replay, the V2 forward
journal and the research arm computing three different expected returns from one forecast. They now
share this boundary.

The reference mapping and the defensive-gold policy are preserved exactly; only their location
changed. The numeric core stays `convex_optimizer.forecast_to_expected_return_bps` so there is still
one place that clamps a score and scales it by volatility.
"""
from __future__ import annotations

import math

from ..convex_optimizer import forecast_to_expected_return_bps

#: Reference information coefficient and score scale. Declared once.
IC_PRIOR = 0.08
SCORE_SCALE = 20.0
BPS_PER_UNIT_RETURN = 10_000.0


def horizon_vol_bps(annualised_vol: float, horizon_days: float) -> float:
    """Annualised volatility scaled to the forecast horizon, in basis points."""
    return float(annualised_vol) * math.sqrt(float(horizon_days)) * BPS_PER_UNIT_RETURN


def sleeve_score(*, s1_trend: float | None, s5_defensive_gold: float | None) -> float:
    """The reference mapping: the mean of the sleeve values that are present, else zero.

    A sleeve in warmup is `None` and is excluded rather than treated as a flat zero, which is what the
    original `s1_s5_gross_return` did and what the defensive-gold policy depends on.
    """
    parts = [value for value in (s1_trend, s5_defensive_gold) if value is not None]
    return sum(parts) / len(parts) if parts else 0.0


def expected_return_bps(
    *,
    s1_trend: float | None,
    s5_defensive_gold: float | None,
    horizon_vol_bps: float,
    ic_prior: float | None = None,
) -> float:
    """Sleeve values to expected gross horizon return, in basis points."""
    return forecast_to_expected_return_bps(
        sleeve_score(s1_trend=s1_trend, s5_defensive_gold=s5_defensive_gold) * SCORE_SCALE,
        ic_prior=IC_PRIOR if ic_prior is None else ic_prior,
        horizon_vol_bps=horizon_vol_bps,
    )


def score_to_gross_return(score: float, *, horizon_vol_bps: float, ic_prior: float | None = None) -> float:
    """A single already-blended score to a decimal gross horizon return."""
    return forecast_to_expected_return_bps(
        float(score) * SCORE_SCALE,
        ic_prior=IC_PRIOR if ic_prior is None else ic_prior,
        horizon_vol_bps=horizon_vol_bps,
    ) / BPS_PER_UNIT_RETURN


def gross_horizon_return(
    *,
    s1_trend: float | None,
    s5_defensive_gold: float | None,
    horizon_vol_bps: float,
    ic_prior: float | None = None,
) -> float:
    """The reference mapping as a decimal gross return, which is what the allocators consume."""
    return score_to_gross_return(
        sleeve_score(s1_trend=s1_trend, s5_defensive_gold=s5_defensive_gold),
        horizon_vol_bps=horizon_vol_bps,
        ic_prior=ic_prior,
    )
