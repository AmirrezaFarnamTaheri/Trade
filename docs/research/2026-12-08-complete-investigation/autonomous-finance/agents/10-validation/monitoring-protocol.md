# VAL-EXP-01 — bounded repeated-alarm illustration

This protocol, code and config will be SHA256 frozen before simulation. It fills an evidence gap: sign-estimation errors in the adaptive-control study are not false-alarm probabilities. This is a statistical monitoring illustration, not a financial-performance study, calibrated regime detector, or protection against arbitrary model misspecification.

## Fixed process and rules

There are 200 monitoring opportunities. Each statistic is independently normal with known unit variance. Under the null all means are zero. Two alternatives have mean zero for opportunities1–100 and mean1.5 or3 thereafter. No overlapping windows, estimated null, serial correlation or hidden volatility changes occur. A two-sided valid normal p-value is available at each time.

Compare three fixed rules: per-test alpha0.05; Bonferroni alpha0.05/200 for a fixed family; and alpha-spending alpha_t=0.05/[t(t+1)], which sums to at most0.05 over an unlimited sequence. All stop at their first alarm. Budgets never reset. The last rule is simple union-bound spending, not a confidence-sequence implementation or an optimal change detector. It sacrifices later power for guaranteed cumulative error control under valid marginal tests.

Generate50,000 independent noise sequences with NumPy PCG64 seed2026120810; reuse each sequence across methods and alternatives for paired comparisons. There are450,000 scenario-rule records but only50,000 common random innovation sequences. These are an experiment-author-generated simulator sample, not external confirmation. No tuning or new scenarios after outcomes.

## Endpoints

Report null probability of any false alarm; pre-change false alarms; correct first alarm after the change, both unconditional and conditional on no pre-change false alarm; no-detection fraction; delay conditional on detection; and delay censored at101 monitoring intervals for survivors without detection during100 post-change observations. Distinguish these estimands carefully: a procedure that almost always alarms before the real change does not have high valid detection power merely because post-change p-values would be small.

Each alarm incurs exactly3 abstract research-cost units and7 abstract switching-cost units, once at the first alarm. Report expected false research and switching costs. These stipulated units have no currency, return, operational-cost estimate or investment interpretation. No benefits are assigned to a switch and no net financial utility is claimed.

## Checks and retention

Compute independent analytical false-alarm and power/delay formulas from the normal CDF and products of per-test survival probabilities. Simulation estimates should lie within a five-Monte-Carlo-standard-error tolerance of the exact probability (minimum tolerance0.0002), except that failures are retained and investigated instead of retuned. Report Wilson95% intervals for binomial fractions and make clear their conditional simulator scope. Preserve per-sequence first alarms/capped delays in compressed NPZ, summary JSON/CSV, seed/generator/runtime versions, generated-noise SHA256, and first256 noise sequences for audit; full noise is deterministically regenerable from fixed config. Preserve all outputs without overwrite. Stop after the frozen run.
