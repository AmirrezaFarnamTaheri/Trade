"""Differential verification comparing MetaAllocator shrunk-covariance ERC against skfolio."""

from fractions import Fraction

import pytest

np = pytest.importorskip("numpy")
skfolio = pytest.importorskip("skfolio")

from gym.domain.portfolio.meta_allocator import (  # noqa: E402
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
)


def test_meta_allocator_erc_tracks_skfolio_shrunk_risk_budgeting():
    from skfolio import RiskMeasure
    from skfolio.moments import ShrunkCovariance
    from skfolio.optimization import RiskBudgeting
    from skfolio.prior import EmpiricalPrior

    rng = np.random.default_rng(42)
    r1 = rng.normal(0.0005, 0.004, size=240).tolist()
    r2 = rng.normal(0.0005, 0.012, size=240).tolist()
    r3 = rng.normal(0.0005, 0.024, size=240).tolist()

    X = np.column_stack([r1, r2, r3])
    sk_model = RiskBudgeting(
        risk_measure=RiskMeasure.VARIANCE,
        prior_estimator=EmpiricalPrior(covariance_estimator=ShrunkCovariance(shrinkage=0.20)),
        max_weights=0.80,
    )
    sk_model.fit(X)
    sk_w = sk_model.weights_

    meta = MetaAllocator(("s1", "s2", "s3"), min_weight=Fraction(0), max_weight=Fraction(4, 5))
    res = meta.allocate(
        streams=(
            SpecialistStreamRecord("s1", tuple(r1)),
            SpecialistStreamRecord("s2", tuple(r2)),
            SpecialistStreamRecord("s3", tuple(r3)),
        ),
        qualified_engines={"s1", "s2", "s3"},
        available_engines={"s1", "s2", "s3"},
        paradigm=AllocationParadigm.EQUAL_RISK_CONTRIBUTION,
    )
    our_w = np.array([float(res.weights["s1"]), float(res.weights["s2"]), float(res.weights["s3"])])
    assert our_w[0] > our_w[1] > our_w[2]
    assert np.max(np.abs(our_w - sk_w)) < 0.03
