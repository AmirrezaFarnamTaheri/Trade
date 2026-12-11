# Checkpoint diagnostics and unresolved policy decisions

Current implementation clarification: 8 December 2026. This document describes the remediation branch's machine behavior. It does not amend the frozen [8 February 2027 protocol](2027-02-08-checkpoint-protocol.md), replace the owner, or retrospectively qualify prior output.

## Current ownership

| Concern | Current implementation owner | What the result establishes |
|---|---|---|
| Historical dates and registered trial count | `gym.services.governance.checkpoint_2027_02_08` and its byte-pinned protocol | Fixed 24 November 2025–23 November 2026 inclusive window and 21 registered trials; a digest identifies bytes, not policy ratification |
| Canonical DSR math | `gym.domain.performance.deflated_sharpe`, reached through `quant_v3_gates.compute_deflated_sharpe_ratio` | Conditional probability calculation only with explicit finite moments and empirical cross-trial per-period Sharpe variance |
| Caller-supplied qualification samples | `gym.services.governance.qualification` | Validated exploratory checks; raw arrays, hashes and caller booleans alone cannot establish independently released evidence |
| Current feed snapshot | `scripts/instant_gate_check.py::check_g1_instant` | A bounded, clock-checked snapshot. It does not establish elapsed service reliability |
| Candidate A hourly replay | `scripts/instant_gate_check.py::eval_candidate_a_hourly_causal` | Self-financing scenario cashflows and marked equity on a complete common clock; scenario fee entitlement and executable depth are unverified |
| Candidate B replay | `scripts/instant_gate_check.py::eval_candidate_b_sealed_holdout` | Descriptive historical allocation, fixed-window diagnostics and exploratory selection instability; a replay does not restore untouched holdout custody |
| Prospective cohort identity, recorded quotes and paper fees | `gym.services.forward.evidence_contract` and the forward journal/scorer modules | New versioned contracts bind all configuration/code/runtime inputs and immutable recorded marks; legacy histories retain their legacy status |
| Safety test execution | Named test run and its source/configuration receipt | Tested behavior in the named runtime. A raw `PASS` field cannot establish current installed-host qualification |
| Owner checkpoint decision and funded authorization | The existing owner/custody process | No report, date, synthetic result or local code repair grants authority |

## Fixed-window and numerical rules

The candle reader applies the end bound **before** its newest-row limit, then the candidate repeats the same bound. The upper endpoint is 24 November 2026 at 00:00 UTC, exclusive. Daily and hourly completeness are checked against the fixed interval; missing or duplicated clock cells cannot be called a complete 365-day window. Input dates and financial observations are not silently reclassified as fresh prospective evidence.

The diagnostic's default 21-trial DSR is unavailable until the actual trial census supplies its empirical variance in matching per-period units. Four local risk-aversion alternatives cannot stand in for all 21 trials. Full-window DSR cannot rescue a failed holdout. Candidate B also requires finite, in-range placebo and PBO diagnostics, positive holdout Sharpe and causality checks. These criteria still do not create an independent qualification receipt.

Hourly scenario returns now follow cash and units. A decision made at a close is executed at the next available aligned open; only previously owned holdings receive the price change into that open. Each modeled fee is charged once. Daily returns compound changes in marked portfolio equity. The report states whether development inventory was carried into the historical holdout and retains terminal quantities. A mark is not a full-quantity liquidation claim. The separate L1 order-book helper remains unqualified because overlapping probes and L1 exit prices do not establish shared cash feasibility or full executable depth.

The joint-power helper reports simultaneous success in each simulated replication. Its IID resampling of supplied blocks is a conditional scenario, not an assurance of market power under arbitrary dependence. The e-process loss-floor argument is the positive magnitude B of the justified floor `return >= -B`. No historical minimum automatically proves such a floor. The meta-label runner retains purged chronological training/calibration but calls the overlapping-label IID calculation a descriptive approximation, not a qualified confidence bound. Raw forecast percentile ranks are not conformal residual calibration and carry no coverage guarantee.

## Owner decision that remains unresolved

The frozen document records the 24 November owner direction to replace calendar waits with immediate historical diagnostics. Other product and elapsed-evidence text retains different definitions. This clarification **does not restore the retired wait or invent a new instant acceptance threshold**. It contains unsupported claims in executable diagnostics while keeping the competing definitions visible for one explicit, dated owner decision.

A reviewable policy decision must state which earlier statements it supersedes; the exact population, costs, dates, estimand, comparator and trial family; the custody/release evidence; how actual executable fees and terminal obligations are supported; and which host/runtime evidence is required. Until that reconciliation and its supporting evidence exist, the packet's qualification remains `NOT_ESTABLISHED`. The 8 February 2027 decision itself remains future work as of this clarification.

## Invalidation and compatibility

Source, dependency, configuration, fee or model changes invalidate new cohort identity. Changed observations require a new receipt; missing fresh marks yield unavailable valuation. No historical journal, frozen protocol, recorded owner direction or prior audit result is rewritten. Legacy keyword compatibility for the old `use_conformal` flag maps to score-rank behavior only; conflicting new and old flags are refused.
