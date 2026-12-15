# Causal market models, paper research only

Improvement plan items 19–23 define opt-in paper research models. Item 24 deliberately
remains an unpromoted experiment unless separately verified preregistered OOS
evidence beats the **existing fixed ADX regime gate**. A model implementation
does not establish an edge, funded authority, or executable venue capacity.

## 19 — One shared high–low EWMA volatility

`parkinson-ewma` computes the causal closed-bar variance

`v_t = 0.94 v_(t-1) + 0.06 (ln(high_t / low_t) ** 2) / (4 ln 2)`.

The first available closed bar seeds the estimate. Gap resets prevent
non-contiguous bars from masquerading as uninterrupted history. It is a diffusion
volatility model, not ATR gap-risk measurement.

- Paper entry sizing: `gymctl paper ... --vol-target 0.002 --volatility-model parkinson-ewma`
- Strategy exits: `exit_atr_multiple` plus
  `exit_volatility_model: parkinson-ewma` (sigma times closed-bar price, NOT ATR)
- Regime classification: `regime_gate: RANGE` plus
  `regime_volatility_model: parkinson-ewma`; fixed ADX thresholds stay unchanged
- Portfolio risk scale: `policy.volatility_model: parkinson-ewma` preserves
  observed correlations, replaces variance diagonal with the common bar sigma

Every setting is off by default, and historical run identities remain unchanged.

## 20 — Ledoit–Wolf covariance shrinkage

`policy.covariance_shrinkage: ledoit-wolf-constant-correlation` computes a
constant-correlation target and nonnegative, bounded Ledoit–Wolf plug-in
intensity from synchronized historical return rows. The report discloses
intensity, target, and the half-L1 target-weight turnover of successive
shrunk and raw-covariance counterfactual targets. The method retains original
sample variances: pure inverse-volatility weights should be unchanged, while
risk parity and covariance-dependent correlation caps may change. This is
*target* turnover, not executed turnover. Strict window and quadratic
computational budgets apply.

## 21 — Per-market square-root public-print impact

The opt-in model `sqrt-impact/1` estimates

`cost_bps(q) = a * spread_bps/2 + b * sigma_bps * sqrt(quantity / volume_base)`

with nonnegative coefficients and an 80% chronological fit/20% held-out
validation split. The estimator uses *public aggressive trade-print prices
relative to earlier public quotes* as an impact proxy. Public prints do NOT
establish independent funded fill costs. The fit returns an explicit
`UNIDENTIFIABLE` / `INSUFFICIENT_DATA` / `OUT_OF_RANGE` result rather than
inventing a coefficient. Fitted and held-out RMSE are disclosed.

The paper simulator and one-shot paper TWAP use the *same* optional
`impact_models` by symbol, adding only modeled excess above the half-spread
already present in the public bid/ask. Buy quantity is conservatively capped by
cash after modeled uplift. Price guards and normal venue-rule checks remain.
Neither path submits venue orders.

## 22 — Tehran-hour spread and read-only fee observations

`execution-model-calibrate` takes
`{"symbol":"BTCUSDT","from":"<aware ISO>","to":"<aware ISO>"}`.
It observes bounded quote snapshots, reporting each Tehran hour's P95
public spread only when at least 20 qualified quotes exist. When present,
it appends exact maker/taker rates from authenticated, locally stored
read-only GET account observations. Missing fees stay `null`, not zero.
A missing hour has no implied/default spread. Synthetic DEMO reports never
produce live-selectable profiles.

The result's `cost_models` is only a **candidate** opt-in input. For paper
replay, use `--cost-models-json '<JSON>'` with explicit `impact_models` and/or
`hourly_costs` or supply the corresponding portfolio cost object. For
`twap-preview`, use its optional `cost_models` field. A model trained
after the replay window begins fails before any result is recorded.
Replay fill diagnostics disclose observed and modeled spreads and applied
fee rates separately; no assumption is silently applied.

## 23 — Conservative modeled USDT capacity

Every `experiment-scorecard/2` row has a `capacity` block. A verified
native paper outcome with positive net USDT after costs, eligible dated
per-symbol impact profile, adequate held-out fit, and actual fills can show
the size at which incremental model impact consumes half the observed
paper return per traded notional:

`quantity = volume_base * (edge_bps/(2*b*sigma_bps)) ** 2`.

The model reports `capacity_usdt` using the observed average fill price
as a conversion **assumption**. If the impact model, eligible per-fill USDT
conversion, positive edge, quality, or sufficient volume is missing, capacity
is `null` with an explicit reason. In particular, TMN paper runs without
causal per-fill FX are unavailable: boundary FX must never be reused as
fill-time FX. These are model diagnostics, not independent future tradable
capacity forecasts or evidence of repeatable alpha.

## 24 — Three-state probabilistic regime, NOT PROMOTED

`experimental_probabilistic_regime.py` implements bounded causal,
three-tercile trend/volatility Gaussian probabilities (`DOWN_TREND`,
`RANGE`, `UP_TREND`). It is descriptive, not probability calibrated to
predictive outcomes. The model is **not in `create_strategy` or `catalog`**.
The promotion review is fail-closed; it refuses to select a regime gate based
on locally supplied scores, claimed IDs, unregistered tests, or circular
paper performance. Without independently attested prospective
evidence and multiple-comparison-adjusted results beating fixed ADX,
the required outcome is `NOT_PROMOTED` /
`REMOVE_EXPERIMENTAL_GATE`. No favorable true OOS evidence was available
in this implementation; the production fixed ADX gate is retained.

## Historical direction and logged-policy diagnostics

The existing `evaluate_artifact` interface accepts two additional opt-in
research models. Neither model is a strategy registration or execution adapter.

- `historical-direction-calibration`: parameters are `source`, `bars`, and
  `train_end`. Source metadata includes provider, instrument, interval_seconds,
  retrieved_at, evidence_ref, and sample_sha256 (the canonical strategy.digest
  of the supplied rows). Each row contains start_at, end_at, and close as a
  positive decimal string. Complete contiguous fixed periods and an exact split
  boundary are mandatory. The one-lag empirical direction classifier and its
  base-rate benchmark fit only the training prefix with Laplace smoothing.
  Exact paired Brier losses, skill relative to the benchmark, and test-record
  identities are returned. This is retrospective, not point-in-time receipt
  verification, an independent prospective holdout, or a profitability test.
- `logged-policy-diagnostics`: parameters are `plan`, `episodes`, and
  `as_of`. The plan binds declared source kind/reference, reward unit,
  target and behavior policy hashes, training/freeze/test/retrieval clocks,
  fixed horizon, minimum effective episodes, and canonical episode digest.
  Each complete nonoverlapping episode carries exact decision/state/reward
  clocks, state/action/reward evidence hashes, a feasible action mask,
  full behavior and target probabilities on that mask, the logged action,
  and a signed net reward in the common declared unit. Unknown or invalid
  propensities, reused evidence, and inconsistent clocks are rejected.
  Missing observed-state action support or insufficient effective episodes
  withholds both ordinary and self-normalized trajectory importance estimates.
  Price candles are not action logs. Modeled logs remain explicitly modeled.
  All log identities, probability declarations and rewards still require
  independent authentication; no offline-policy skill or promotion is established.

Both paths reuse the existing exact timestamp, bounded decimal and artifact
contracts. The forecast-calibration entry point also isolates arithmetic
from ambient caller contexts; its existing dispatched results are preserved.
The synthetic RL inventory study remains separate from logged-policy evidence.

## Frozen deep-learning and linear direction comparison

`historical-network-calibration` accepts `source`, `bars`, `train_end`, and
`model`. It reuses the same historical close and exact split contracts.
Five preceding simple returns, scaled by ten and clipped to [-1, 1], are
computed from the six completed closes strictly before the outcome close.
At least 64 training pairs and (for scoring only) 16 test closes are required.
The artifact schema `historical-direction-networks/1` binds the provider,
instrument, interval, exact training boundary, training sample digest and
feature specification. The linear network has shape 5-1; the deep network
has shape 5-8-4-1, two ReLU hidden layers and a sigmoid output (logits clipped
at +/-40). Coefficients are bounded signed decimal strings. The application
validates shapes and evaluates fixed weights using its existing Decimal
policy. The training-only Laplace-smoothed base rate, linear benchmark and
deep candidate share every scored outcome. Training identity does not
independently authenticate the fitting procedure or original feed receipt.

Fit using the existing optional research group, not application dependencies:

```sh
uv sync --group research
uv run --no-sync python scripts/fit_direction_networks.py input.json output.json
uv run --no-sync python scripts/fit_direction_networks.py prefix.json frozen.json --fit-only
```

The input contains source, bars and train_end. The first command fits and
scores a retrospective sample; the second requires the supplied closes to
end at the training cutoff and can freeze weights before any future outcome
is present. Output is create-only. For later evaluation, combine the frozen
model with the matching training prefix and newly available closes via the
existing artifact evaluator. The script fixes the logistic and MLP
architectures, L-BFGS configuration and seed, rejects one-class training
and convergence failures, and records library versions. No test tuning or
independent custody is claimed. Use the existing prospective trial and
custody contracts for any eventual promotion; this scorer alone is not a
promotion gate.

Logged-policy diagnostics now use bounded exact rational trajectory weights,
reward arithmetic and effective-episode comparisons. The common denominator
is limited to 32,768 bits to bound arithmetic work; exceeding it fails closed.
The displayed effective sample size is Decimal-rounded, while the
effective_episodes_gate_passed field reflects the exact comparison. Neither
rounding a just-insufficient sample up nor rounding equal weights down can
change the support decision.

## Larger intraday research studies

Use the existing research fitter with complete contiguous 1m, 3m, 5m,
15m, 30m or 1h close history. The optional offline-only study accepts up
to 600,000 base closes per input; the application artifact limit stays
at 1,000. The cap bounds input size, not guaranteed runtime or memory
usage at the maximum. Use multiple predetermined windows for longer
histories. Keep the original input and evidence alongside the output.

```sh
uv run --no-sync python scripts/fit_direction_networks.py intraday.json study-15m.json --intraday-research
uv run --no-sync python scripts/fit_direction_networks.py intraday.json study-1h.json --intraday-research --horizon-steps 4
uv run --no-sync python scripts/fit_direction_networks.py prefix.json frozen.json --intraday-research --fit-only
uv run --no-sync python scripts/fit_direction_networks.py intraday.json scored.json --intraday-research --score-frozen frozen.json
```
With one-minute input, add `--intraday-research --walk-forward 2 --horizon-steps 15 --cost-bps 1`
to simulate 15-minute trades at a hypothetical cost of one basis point per side.
The direction rule goes long above 50% predicted probability. The selective rule
also requires positive expected net return. It weights the training mean exit/entry
price ratios for up and non-up targets by the forecast probabilities. Both rules
enter by default one base close after the decision and exit at the target close. Net return
is the price ratio times (10000 - cost) / (10000 + cost), minus one. Abstentions
contribute zero per opportunity. A fold with no trades has no per-trade mean.
This assumes stable conditional payoffs and does not model depth or actual fills.

Use `--entry-delay 2 --spread-bps 2 --slippage-bps 1` with `--cost-bps 1`
to wait two base periods and stress the close as a midpoint proxy. Entry must
precede exit. In this scenario the cost flag covers fees only. Avoid including
spread or slippage twice. Half the full spread plus per-side slippage gives
the adverse movement A in basis points. Multiply the gross price ratio by
(10000 - A) / (10000 + A) before applying fees. Both training payoffs and
test returns use the same delay. Defaults are one period and zero extra costs.

For expanding-window evaluation, use `--intraday-research --walk-forward 2`
with an input whose first cutoff leaves at least two 90-day test windows plus
one embargo period per window. For 2024 minute bars, use a July 1 UTC cutoff
and `--horizon-steps 15`. Each fold fits only the prefix through its cutoff,
then skips the first target. Later fits include earlier test history. Each
fold must retain at least 2,000 scored targets. Walk-forward fits allow up to
5,000 solver iterations. Single fits retain the 1,000 iteration limit. Both
reject convergence warnings and record the limit and actual iteration counts.
Scores share market history
and are retrospective. Brier scores alone do not measure execution costs or net returns.


The examples above assume 15m input. The existing Binance archive script
can prepare the exact source/bars/train_end JSON and its source manifest
from a bounded calendar window. For example, prepare one year of one-minute
BTCUSDT candles (2024 has 527,040 minutes) and score a 15m horizon:

```sh
uv run --no-sync python scripts/binance_archive.py prepare-intraday BTCUSDT 1m --start 2024-01-01T00:00:00Z --train-end 2024-08-28T00:00:00Z --end 2025-01-01T00:00:00Z --output study-btc-1m --fetch-missing
uv run --no-sync python scripts/fit_direction_networks.py study-btc-1m/input.json study-btc-15m.json --intraday-research --horizon-steps 15
```

The cache uses the existing data/binance-public/<interval> directory
layout (override with --cache). Place named monthly ZIP and .CHECKSUM
files together there; omit --fetch-missing for strictly offline preparation.
Missing files may be fetched from the public archive without credentials.
The loader checks file hashes, exact decimal closes, monthly membership,
source inclusive closing clocks and every selected period; it never
fills holes or silently overwrites cached revisions. Milliseconds before
2025 and microseconds from 2025 onward are normalized to exclusive UTC
period ends. Keep the original ZIPs, checksums and manifest.json with
input.json. The manifest binds the assembled sample and file identities;
assembly time is not an original receipt or independent source attestation.
Monthly archives must be published before they can be used. Select markets,
dates and horizons before seeing test scores. For a fit-only freeze set
--end equal to --train-end, use --fit-only in the fitter, and retain the
frozen input and its manifest separately.

Each larger study requires at least 5,000 training pairs over 180 calendar
days, and at least 2,000 test outcomes over 90 calendar days after a
one-target-period embargo. These are screening floors, not a significance
or promotion claim. Explicit horizons aggregate consecutive complete
base periods (maximum 12h) and reject any partial cutoff or tail.
Train only on the prefix; a fit-only input must stop at that cutoff.
The same fixed five-return, linear and two-hidden-layer network contracts
are reused; no automatic test selection. For a previously frozen model,
the score-only command uses the saved horizon
and weights, never refits, and requires exact base and projected training
prefix identities. It records the frozen artifact digest and both frozen
source identities. Preserve the original frozen file; self-reported hashes
do not establish independently protected prospective evidence. The offline
result records both projected and original source identities. Nonoverlapping targets do not imply independent
observations. Establish actual skill using protected future cohorts,
dependence-aware inference, realistic execution, and the existing
independent custody protocol.

## Safety boundaries and verification

- All models are off by default, paper-only, and recorded in input identity.
- The command and local research API have no new funded executor capability,
  exchange credentials, or external network access for these models.
- Causal fit cutoff, data availability and sample limits fail closed.
- Empty, stale, synthetic, unavailable and ambiguous evidence remains explicitly
  unavailable; no trade or capacity claim is inferred.
- No model is authorized for funded trading or claimed to outperform the
  baseline without independent prospective evidence.

Run `cd gym-core && uv run --no-sync ruff check src tests` after syncing the locked development dependencies, then
`uv run --with coverage==7.6.10 coverage run --source=src/gym -m pytest -q`;
also use the repository's Linux, Windows, security and browser CI suites.

### Signed observed policy logs

For independently pinned inputs, call
`gym.services.trial_governance.evaluate_attested_policy(plan, episodes, receipts, as_of, signature=..., trusted_public_key=..., expected_plan_sha256=...)`.
Supply a trusted raw Ed25519 public key and plan digest through a separate
channel. Keep private keys outside TradingGYM. The detached signature covers
`b"TradingGYM observed-policy/1\\x00" + bytes.fromhex(expected_plan_sha256)`
with one NUL separator. The plan uses the existing strategy digest and binds
the ordered episodes. This digest covers completed observations, so it cannot
establish a prospective freeze.

Supply one receipt per step in episode order. Each step's
`reward_evidence_sha256` is the strategy digest of its receipt. Include
`action_evidence_sha256`, a unique `settlement_sha256`, `reward_unit`,
`reward_known_at`, and nonnegative decimal strings for `proceeds`, `basis`
and `fees`. All three amounts use the same reward unit. For a closed position,
the signed reward must equal proceeds less basis and fees. Multi-leg or
shared settlements require prior independent reconciliation.

Verification establishes signer possession and arithmetic consistency only.
Source authenticity, actual fills, cost basis, policy probabilities, independent
custody and strategy skill still require separate evidence. The result cannot
authorize an order. Untrusted artifact parameters cannot provide a trust root.
