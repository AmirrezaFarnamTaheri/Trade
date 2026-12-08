# TF-CAD-01 preregistered synthetic cadence and proportional-cost experiment

## Registration and evidence class

This protocol is written and frozen before generating prices, simulating policies or examining any outcomes. It is an isolated synthetic mechanism demonstration; there are no market observations, project imports, exchange calls or financial actions. Its results cannot establish market alpha, annual returns, deployment readiness or access. The independent capability baseline was frozen separately before project inspection.

## Questions and hypotheses

1. With identical causal observations, how does restricting exposure decisions to every 1, 6 or 24 periods change gross P&L, turnover and net P&L?
2. Can a simple proportional-cost no-trade rule use frequent observations without requiring frequent exposure changes?
3. Where does cost-aware inaction lose benefit, and how do no-edge, wrong-sign and structural-break cases invalidate optimistic claims?

Mechanistic expectations are not acceptance targets. Fixed-path net P&L must be affine in the cost coefficient. Frequent decisions can capture short-lived favorable signals in the specified generator but may incur more turnover. Hysteresis may help at positive costs and can underperform slower fixed rules, cash or buy-and-hold; all outcomes must be retained. No strategy is required to win.

## Units, account and calendar

One synthetic price unit is one USD per synthetic share. The interval is an abstract minute; T=480 intervals represent eight continuous synthetic hours with no exchange calendar. Prices begin at P_0=100 USD/share. Every policy begins with cash C_0=1,000 USD, zero shares and no liabilities. Permitted holdings are 0 or 1 share, with one optional 0.5-share buy-and-hold baseline. Maximum position is fixed in shares, not a repeatedly rebalanced fraction of wealth. No leverage, reinvestment, borrowing, interest, dividends, tax, margin or external flows occur. Immediate synthetic settlement and perfect fill completion are assumed. These omissions prohibit market/capacity conclusions.

At each t=0,...,479, the price P_t and observable signal x_t are available. The policy may set q_t using only x_0:t, P_0:t, previous holdings, declared common environment metadata and time remaining. An order fills at P_t, plus an explicitly debited proportional friction; future epsilon and x are unavailable. Then price advances to P_(t+1). At t=480 every remaining holding is liquidated at P_480 and charged the same one-way friction. Both initial entry and terminal exit are included. All policies see the same full observation stream; cadence changes permission to revise holdings, not information access. Zero delay and exogenous unaffected prices are optimistic simplifications.

## Generator, seeds and all scenarios

Use NumPy Generator(PCG64(seed)). Seeds are integers 24000,...,24023 inclusive, 24 independent synthetic paths per scenario. For each seed generate x0_raw from N(0,1), eta[0:479] from N(0,1), then epsilon[0:480] from N(0,1), in that order. Reinitialize the same seed for every scenario so innovations are paired across scenarios. Clip x0_raw to [-3,3]. For t>=1, x_t = clip(rho*x_(t-1)+sqrt(1-rho^2)*eta_(t-1), -3, 3). Set P_(t+1)=P_t + beta_t*x_t + sigma*epsilon_t, with sigma=0.03 USD/share per interval and reference beta=0.005 USD/share per signal-unit per interval.

| Scenario | rho | beta_t | Purpose |
|---|---:|---|---|
| slow_edge | 0.98 | +0.005 throughout | Persistent observable predictor |
| fast_edge | 0.20 | +0.005 throughout | Rapidly decaying observable predictor |
| no_edge | 0.20 | 0 throughout | Predictive model has no economic edge |
| wrong_sign | 0.98 | -0.005 throughout | Policy's directional assumption is wrong |
| structural_break | 0.98 | +0.005 for t<240; -0.005 thereafter | Unannounced sign reversal |

All policies receive rho and the same assumed beta=+0.005; actual beta_t, its reversal and future shocks are not provided to any policy. Scenario names are used only for analysis, not branches within policies. Common metadata is not fitted. In particular, the cost-aware policy is deliberately misspecified in the last three scenarios. Clipping means its analytic forecast is an approximation, even in favorable scenarios.

## Proportional friction sensitivity

One-way rates in basis points of absolute traded notional: 0, 0.5, 1, 2, 5 and 10; c=rate/10,000. For a trade delta_q at time t, friction is c*abs(delta_q)*P_t USD. This hypothetical linear all-in friction is not a real venue fee quote or calibrated spread/impact model. No negative rebates. Market impact, queueing, capacity, adverse selection, partial fills and operational fixed costs are outside this experiment. Observational costs are equal because all policies receive the same stream.

## All policies and fixed parameters

1. **cash:** q_t=0 throughout, no economic policy evaluation after initialization.
2. **buy_hold:** buy one share at t=0 and hold to terminal liquidation.
3. **half_buy_hold:** buy 0.5 share at t=0 and hold to terminal liquidation; a fixed lower-exposure baseline, not a 50%-wealth rebalance.
4. **sign_1:** every interval set q_t=1 if x_t>0, else 0.
5. **sign_6:** at t divisible by 6 set q_t=1 if x_t>0, else 0; otherwise retain holdings.
6. **sign_24:** same rule with cadence 24.
7. **hysteresis_1:** evaluate each interval. Let H=min(24,480-t) and m_t=0.005*x_t*sum(rho^j, j=0,...,H-1), an approximate forecast dollar gain per share. If currently flat, buy one share only when m_t>2*c*P_t. If holding one share, exit only when m_t < -2*c*P_t. Otherwise retain holdings. The boundary conservatively approximates exit plus potential re-entry cost. It is a fixed heuristic, not a claim of Bellman optimality. At c=0 it should produce the same path as sign_1 except zero-signal ties; Gaussian draws have no designed exact-zero signals.

No parameter search, model learning, retuning, path replacement, outcome-based exclusion or additional scenarios are permitted. Planned run count: 5 scenarios x 24 seeds x 6 costs x 7 policies = 5,040 trials. Common forced liquidation is an execution event, not an alpha decision. Cadence evaluation count is recorded independently of nonzero trades.

## Accounting and primary metrics

At each trade, C_after=C_before-delta_q*P_t-c*abs(delta_q)*P_t. Marked wealth is C_after+q_t*P_t. During each interval q_t earns q_t*(P_(t+1)-P_t). Final shares must be zero; terminal wealth equals cash. Report terminal net P&L in USD, net P&L/C_0 for actual toy account return, gross P&L, total friction, absolute dollar turnover (sum of both buys and sells), share turnover, turnover divided by initial price 100 (reference one-share notional), nonzero trade count, decision evaluations, mean held shares, realized holding episode durations, maximum marked peak-to-trough drawdown in USD and percentage, and minimum cash/wealth.

Do not label turnover using the ambiguous one-half convention. Do not annualize returns, risk or Sharpe. Baseline comparisons have different exposure paths, so P&L ranking alone is not equal-risk superiority. Report paired per-seed net P&L differences for sign_1 vs sign_6/sign_24 and hysteresis_1 vs sign_1/cash/buy_hold. Across seeds, present mean, standard deviation, descriptive Monte Carlo standard error and empirical 5th/95th percentiles. These measure this generator's sampling variability, not real-market uncertainty. No hypothesis significance or discovery claim is made.

## Independent arithmetic oracle and implementation checks

The main simulator uses cash updates and marked wealth. A separately expressed oracle must reconstruct positions from the persisted trade tape and price paths without importing simulator functions, then compute exposure-times-price-change P&L and subtract summed friction. It must compare against terminal ledger cash for every trial. An additional Decimal cash-flow sum uses persisted prices and trades, with at least 40-digit precision. Exact formula: buy-and-hold net=(P_T-P_0)-c*(P_0+P_T); half-buy-and-hold is exactly one half; cash is zero. For policies whose holdings do not depend on costs, verify each slope against its traded notional and constancy of gross P&L. Verify zero-cost hysteresis/sign_1 equality.

The simulator is not its own financial oracle. The separate implementation is independence of expression, not an independent institution or real market validation. Independent reviewer inspection may follow but cannot silently change frozen parameters.

## Fail, stop and amendment criteria

Stop and record a failed execution if any price is nonpositive, any value nonfinite, holdings violate their declared set, any cash is below -1e-8 USD, terminal holdings are nonzero, trial/path counts differ, or oracle/closed-form errors exceed 1e-8 USD absolute. Do not silently drop a seed. A code error may be fixed through a dated, separate amendment explaining the error and preserving failed outputs; the original protocol remains immutable. No extension based on favorable or adverse performance. Completion means every planned case, negative findings and verification status are saved, not that any policy outperforms.

## Retained artifacts and reproducibility

Save protocol.md, config.json, their SHA256 freeze records, generator/simulator source, separately expressed oracle source, environment versions, full path CSV, all trial summaries CSV, compressed all-trades CSV, aggregate and paired-comparison CSV/JSON, verification JSON, execution log, results interpretation, amendments if needed, and hashes. All path and trial rows are retained. Trade tape records all nonzero initial, intermediate and terminal trades and permits reconstruction of all holdings. No copyrighted source texts or project code are copied.
