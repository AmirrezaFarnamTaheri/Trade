# Supplemental source review — data admissibility and research custody

Status: assigned six-file source batch completed, with one reproduced contained diagnostic finding. Source commit: `3459570ee606ccaf9a794bd7588503891012242f`. Reviewer: root. Audit-only; no source writes or real data/holdout consumption.

Scope: remaining mechanically reviewed `services/research_ledger.py`, `research_protocol.py`, `market_quality.py`, `data_portal.py`, `historical_universe.py`, `cost_defaults.py` and directly relevant dependencies. The aim is to examine data-to-research admission and custody integration that was not fully represented by prior semantic coverage. This is separate from tests already executed and the initial quant review.

## Recovery checkpoint

Start with this file and `12-coverage.csv`. Read each file in bounded chunks and record full/targeted coverage only when actually inspected. Save any counterexample as an isolated audit script and result. Do not consume a real held-out terminal dataset, invoke external side effects or treat documentary independence as achieved custody.

## Findings and strengths

### D01 — Diagnostic preflight admits future quote evidence and expired rule vintages

**Classification:** Confirmed defect. **Severity:** P2. **Confidence:** verified by executing original source with a synthetic in-memory SQLite input. **Reach:** active read-only diagnostics API, not a protected order-admission or funded-authority bypass.

`gym-core/src/gym/services/market_quality.py:218–272` queries quote/trade/quality rows from the start of the displayed window without an upper bound at `now`, and selects the latest quote without a cutoff. Its freshness comparison accepts negative ages as FRESH. `data_eligibility_preflight:449–481` then counts those quotes and selects a rule vintage by `valid_from<=at`, without requiring the cutoff to precede `valid_to`. `gym-core/src/gym/api/diagnostics.py:234–242` exposes this helper through a current server-time, read-only preflight route; the API does not let the caller set the server clock.

**Counterexample 1:** At a 12:00 cutoff, all 20 quotes are from 12:01–12:20. The original source reports 20 historical quotes, `FRESH`, an age of **−1,200 seconds**, and `ELIGIBLE`, despite having zero quote observations available at the cutoff.

**Counterexample 2:** Replace these with 20 recent eligible-time quotes, but set the sole complete instrument specification to expire at 11:00. At 12:00 the source still reports `ELIGIBLE`, although no rule interval contains that instant. The existing test checks a rule whose `valid_from` lies in the future, but does not check the opposite end of the interval or future-dated quote evidence.

**Reproduction:** `12-data-quality-probes.py` / `12-data-quality-probe-results.json`. This imports and executes the original functions against a temporary in-memory schema. It does not modify the repository, inspect real market data, invoke HTTP or consume holdout observations.

**Impact:** A diagnostic eligibility/health surface can falsely assure a researcher after a collector/host clock anomaly, on retrospective use of the helper, or after a rule interval closes. No actual misclocked deployment or downstream order consumer was observed. `funded_authority=False` and read-only routing are meaningful mitigations.

**Repair:** Bound every as-of query at the same declared cutoff; require `0<=age<=maximum_age`; use the already stronger `DataPortal.metadata_at` effective interval predicate (`valid_from<=at` and `valid_to is null or valid_to>at`). Distinguish quote rows from actual bar coverage and disclose what the diagnostic threshold measures. Alternative: remove the ELIGIBLE verdict and expose only timestamped raw diagnostics until the admissibility contract is centralized. Small implementation effort, moderate regression/policy review. Acceptance: both counterexamples refuse, exact expiry and clock boundaries are tested, and appending future records cannot change an earlier diagnostic result. Residual risk: correctly bounded timestamps do not authenticate the venue or establish adequate research power/liquidity.

### Stronger contracts independently confirmed in the supplemental pass

**ResearchLedger:** source uses FULL-synchronous WAL, explicit write transactions, identifier/digest validation and source/configuration version checks. It claims/reclaims bounded work with a unique claim ID, checks ownership again before publication and preserves failure/recovery events. Operator interruption explicitly fences the attempt without claiming process termination or order cancellation. Offline shadow economics label their supplied-input source and per-side received-asset fee assumption. No source path grants capital authority. Full-file inspection supports these controls; it is not a new stress test of every concurrency race.

**ResearchProtocol:** registrations require a future disjoint window, purge, fixed strategy/engine identity and storage runway. Consumption is durably committed before holdout reads, and errors cannot silently restore the REGISTERED state. Outcomes and observations have immutable/retention triggers; observation known-at time is the maximum of receipt/publication/revision/confirmation. The response explicitly says independent final evidence is false and discloses raw-data/clock/alternate-ledger/malicious-filesystem limitations. This strongly refutes treating local consume-once machinery as independently custodied final evidence.

**DataPortal / historical universe:** quotes have bounded availability windows; candle vintages respect fetch-time cutoffs when supplied; effective instrument metadata uses both ends of the interval; valuation identifies derived mid prices and stale/unavailable states. Historical volume selection uses observations strictly before selection, caps the input budget and explicitly refuses to claim a complete survivorship-free listing census. Monthly liquidity manifests use completed daily candles and fetched-at cutoffs with digested inputs. Retain these stronger primitives when repairing diagnostics and forward paths.

**Cost defaults:** explicit overrides, authenticated recent account observations, published schedules and fallbacks remain distinguishable. `_recent` rejects future timestamps. Feed timing is explicitly a lower bound for order latency; modeled paper slippage is not reused as an independent slippage calibration. This is a useful existing source of truthful cost/provenance semantics, while actual current fee-tier/rule authenticity remains outside this offline audit.

## Coverage and limits

Read all six named files in bounded complete chunks (research ledger 511 lines, research protocol 393, market quality 481, data portal 304, historical universe 303, cost defaults 208). Targeted reads covered the diagnostic route, relevant market-quality tests and basic timestamp helpers. No real data, registered final window, external account or secret was touched. No additional full suite was needed because the new probe resolves a concrete untested condition against original source. Cross-store atomicity, production clock behavior and whole-system concurrency remain subject to the existing coverage/operational limits; no unproven race is promoted to a finding.
