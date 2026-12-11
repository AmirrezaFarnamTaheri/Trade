# G4-E1 reproduction notes

This is a synthetic methodological comparison of forecast accuracy and decision utility. It is not a market backtest, a profitability result, an assessment of live execution or a replication of a financial paper. The four scenarios and every seed, candidate, policy and cost were configured before outcomes.

## Run

Use a fresh directory containing the unchanged configuration and experiment script. The runner refuses to overwrite an existing run. The observed environment was Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0 and scikit-learn 1.8.0; the machine-readable summary is authoritative for the exact Python version.

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python 06-ml-experiment.py
    python 06-ml-experiment-analysis.py

No external market data, internet access, installations, repository imports or trading credentials are required. The plotting script additionally uses Matplotlib 3.10.8 in the observed environment. The main run took approximately 13.66 seconds; timings are hardware dependent.

## Integrity

- Config SHA256: 65e055225b6611d6900f19837cfa254a88b6c797c84723617470b5b922c0b092
- Code SHA256: 3acec501cb437128d77b62dafa019673207648e0aaf3bd6712ab3ee6cc21370a
- One prescribed run completed, with no failed trials and no post-outcome parameter search or rerun.
- Every recorded inner fit and final refit has its scenario, seed, configuration, cutoff and status.
- Final artifact hashes are in 06-ml-manifest.sha256. Timing fields and gzip container timestamps may differ on reproduction; prediction and decision metrics should reproduce within numerical/library tolerances.

## Counts and independence

There are **32 independent random seeds**, each evaluated in **four scenarios**, giving **128 scenario-world configurations**. The same seed reuses its covariate and noise draws across scenarios, so scenarios are coupled by design. There are 800 test time steps per configuration.

The **1,920 census records** consist of 1,152 inner model fits, 384 selected final refits and 384 fixed-reference records. The mean, zero and conditional-mean references do not require a hyperparameter search.

The **7,680 result rows** are aggregate evaluation records: scenario × seed × six forecasts × five cost settings × two policies. They are not 7,680 individual actions.

The **614,400 saved forecast rows** repeat each of **102,400 scenario/time outcome records** across six forecasts. They do not represent 614,400 independent labels. The uncertainty calculation uses paired differences across the 32 independent seeds within each scenario, with 2,000 bootstrap resamples and seed 900000. Intervals are descriptive and not corrected for the full multiplicity of the prespecified contrasts. They cannot establish a market discovery.

## Timing and fitting

Decision-time features are assumed available before a synthetic one-step outcome. Inner training uses indices 0 through 1198, validation 1200 through 1598, final fitting 0 through 1598, and test 1600 through 2399. Indices 1199 and 1599 supply conservative gaps. All scaler fitting is within the relevant training prefix. Selection is by validation MSE with deterministic candidate-index tie breaking, and no test-based tuning.

## Targets and policies

The known data-generating process contains a persistent slow feature, a fast feature, eight irrelevant features and independent outcome noise. One scenario uses a nonlinear fast signal, one reverses the fast coefficient only at test time, and one sets the conditional mean to zero. This deliberate structure makes failure modes testable; its coefficients and costs are not empirical estimates.

The raw policy is long at unit exposure when the forecast is positive and flat otherwise. The fixed hysteresis policy enters when forecast exceeds the one-sided cost, exits when it is below negative cost and otherwise retains the previous position. Both start flat and pay entry, position-change and terminal-liquidation costs. The latter is not claimed to optimize multi-period utility.

Gross and net outcomes are additive returns at unit exposure, reported in basis points per synthetic step. Drawdown is an additive cumulative-return drawdown; it is not the percentage drawdown of a compounded self-financing NAV. The experiment has no leverage, shorting, borrow, impact, capacity, stochastic fill or venue latency model.

The true conditional mean is an unattainable information reference. Its use is disclosed and it is not eligible as a deployable candidate. No GRU, LSTM, transformer or foundation model is trained in this experiment.

## Main negative cases

At 10 bps per unit turnover, better full-ridge predictive accuracy in the stable linear case yields worse raw-policy net outcomes than slow-only ridge. In the nonlinear case boosting improves forecast loss over full ridge but does not beat the slow-only raw policy at that cost. After signal reversal, cost hysteresis improves full ridge's outcome but leaves it negative. In the null case, random finite-sample gross gains disappear or become losses after costs; occasional unadjusted positive differences are not evidence of signal.

All cases, means, oracle results and contrasts remain in the full output. The experiment proves that ranking reversals can occur in a declared process; it does not estimate their frequency in real financial markets.
