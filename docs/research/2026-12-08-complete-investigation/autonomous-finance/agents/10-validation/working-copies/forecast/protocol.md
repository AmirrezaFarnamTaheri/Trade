# ROOT-EXP-01 — forecast error versus decision utility

## Claim and scope

Test whether lower aggregate point-forecast error is sufficient to rank the net economic value of a fixed cost-aware decision rule. This is a deliberately constructed finite counterexample, not a learned strategy, market backtest, realistic return forecast, profitability estimate or statistical generalization. Its purpose is to verify the logical need for decision-specific evaluation.

## Frozen design

Use exactly100 independent one-period opportunities, with no overlapping commitments and identical unit notional. Ninety opportunities have a realized gross return of1basis point; ten have100basis points. ForecastA predicts6and100basis points respectively. ForecastB predicts0and50basis points respectively. The forecasts and outcomes are synthetic and fixed before execution; no fitting or tuning is performed. The two event types are construction labels, not a proposed observable market signal.

Compare identical deterministic policies: trade one unit iff the forecast strictly exceeds the specified complete round-trip cost. Otherwise hold cash. Costs are exactly0,1,5,10and20basis points per completed trade. One trade's payoff is realized return minus cost. There are no financing, impact or other costs beyond the frozen complete cost assumption. Each opportunity is reset to the same unit notional, so summed basis-point payoff is an additive score across100 opportunities, not a compounded portfolio or annualized return.

Baselines: no trade; trade all; and an explicitly infeasible-in-practice hindsight upper bound using realized return rather than a forecast. The hindsight bound is only an analytical check and is not an investable competitor. Record squared error, root mean squared error, mean absolute error, trade count, gross score, cost score and net score for every policy/cost pair.

## Acceptance, falsification and stopping

The claim is confirmed only ifAhas lower MSE and MAE thanBwhile the same cost-aware decision rule yields a lower net score forAin at least one frozen cost case. Report every cost case, including equality or reversals. Verify scores by a separately expressed two-group analytical formula using exact rational arithmetic. Verify the hindsight bound is never exceeded and every policy score equals gross minus costs. Do not select an unregistered cost, fit a strategy or claim thatBdominates generally.

The program must stop on any mismatch; fixes require a dated amendment and retention of failed output. One first run plus one exact repeat verifies deterministic reproducibility. No significance test is applicable to a deterministic constructed counterexample. An independent specialist will inspect the protocol and challenge the interpretation and arithmetic.

## Resource and authority boundary

Python standard library only; local synthetic CSV/JSON; no network, accounts, credentials, project imports, repository edits, trades or deployment. All outputs live under this experiment directory. The protocol is hashed before execution; source and inputs are hashed in the run receipt.
