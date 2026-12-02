"""Recover the optimizer inputs and right marginal utility at each scheduled symbol."""
import csv
from datetime import date
from unittest.mock import patch
import gym.services.promoted_portfolio as engine
from gym.domain import covariance_models as ah
from gym.services.experiments import strategy_promotion_and_revival_study as owner
from candle_study import ROOT,OUT,write


def main():
    db=engine.open_readonly_market_db(ROOT/"data/live/market.db")
    with engine.readonly_snapshot(db):
        panel={s:engine.load_keyed_candles(db,s,"1d") for s in engine.BASE_13_SYMBOLS}
    db.close()
    solve=ah.solve_convex_portfolio
    allocate=owner.solve_s1_s5_admm_weights
    rows={}
    def inspect(active,signals,prior,cov):
        ts=next(iter(signals.values())).as_of
        if not date(2025,7,1)<=ts.date()<=date(2026,11,24):
            return allocate(active,signals,prior,cov)
        def record(problem):
            result=solve(problem)
            for j,s in enumerate(active):
                w=result.weights[j];prev=prior[j]
                risk=problem.risk_aversion*sum(v*k for v,k in zip(cov[j],result.weights))
                impact=problem.l2_impact_costs[j]*(w-prev)
                # Right derivative, before accounting for budget/box constraints.
                cost=problem.l1_fee_costs[j]*(1 if w>=prev else -1)
                mu=problem.expected_returns[j]
                marginal=mu-risk-impact-cost
                signal=signals[s]
                rows[str(ts.date()),s]=dict(s1=signal.s1_trend,s5=signal.s5_defensive_gold,breadth=signal.crypto_breadth,
                    forecast_bp=10000*mu,risk_derivative_bp=10000*risk,right_utility_bp=10000*marginal,
                    optimizer_prior=prev,weight=w,solver_converged=int(result.converged),residual=result.kkt_residual,
                    zero_context=("allocated" if w>1e-6 else "forecast_nonpositive" if mu<=0 else "positive_forecast_nonpositive_marginal" if marginal<=0 else "positive_marginal_at_zero"))
            return result
        with patch.object(ah,"solve_convex_portfolio",record):
            return allocate(active,signals,prior,cov)
    with patch.object(owner,"solve_s1_s5_admm_weights",inspect):
        engine.build_frozen_slow_targets(panel)
    with (OUT/"decisions.csv").open() as f: decisions=list(csv.DictReader(f))
    for r in decisions:
        detail=rows.get((r["date"],r["symbol"]))
        if detail:
            assert abs(float(r["raw_target"])-detail["weight"])<=1.1e-6
            r.update(detail)
        else:r["zero_context"]="absent_from_optimizer"
    write("decision_trace.csv",decisions)


if __name__=="__main__":main()
