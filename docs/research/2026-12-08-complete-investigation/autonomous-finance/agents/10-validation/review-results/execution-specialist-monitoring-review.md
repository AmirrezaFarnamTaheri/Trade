# Independent bounded review of VAL-EXP-01

Reviewer: execution specialist 06, independent of the monitoring experiment author. Method: read-only inspection of frozen protocol/configuration, simulation code and reported results; no rerun, new simulation, source changes or parameter tuning. This review is separate from specialist 10’s review of the execution fixtures. Originals remain unchanged.

## Decision

The first-alarm and censoring formulas are coherent for the specified independent, known-unit-variance normal process and fixed mean shifts. The example supports a bounded lesson about repeated false alarms, alpha budgeting and conditional detection. It does not validate a financial regime detector, adaptive switching profitability or monitoring under dependent/misspecified data.

## Mathematical checks

1. With two-sided level a_t, the critical threshold is c_t=Phi^-1(1-a_t/2). Under mean mu and unit variance, rejection probability is Phi(-c_t-mu)+Phi(mu-c_t), matching the code. The first 100 opportunities correctly use null levels.
2. Under the null, probability of any alarm through horizon H is 1-product(1-a_t). The product requires the stipulated independence. The union-bound guarantee sum(a_t)<=0.05 itself does not require independence when each marginal p-value remains valid and budgets are fixed as stipulated.
3. For alpha_t=0.05/[t(t+1)], telescoping gives sum from 1 through T equal to 0.05[1-1/(T+1)], or 0.04975124378109453 for T=200, and limit 0.05. This is not a resettable or renewable budget.
4. Under a change after opportunity 100, correct first detection requires survival of the first 100 tests. Conditional post-change detection is 1-product_{t=101..200}(1-q_t); unconditional correct first detection multiplies that by pre-change survival. The code distinguishes these. The naive rule’s nearly certain conditional post-change detection is not high unconditional correct detection: most paths have already falsely stopped.
5. Delay 1 is an alarm at opportunity 101. Survivors without an alarm by opportunity 200 receive delay 101. Consequently E[min(D,101) | no early alarm] is 1+sum_{j=1..100}product of the first j post-change survival probabilities, matching the code’s 101-term sum. Delay given detected conditions on an alarm and is a different estimand. Raw delay arrays assign 101 to early false alarms too; analyses must retain the provided survivor mask/first-alarm indicator and exclude those early stops from the conditional delay estimand.
6. False research and switching costs equal 3 and 7 abstract units times false-first-alarm probability. The labels correctly describe false costs, not total alarm costs, net utility, dollars or returns. No benefit or financial loss function is modeled.

## Sample size and confidence intervals

There are 50,000 independent innovation paths reused across three scenarios and three rules, producing 450,000 dependent scenario-rule records. Per-row binomial fractions use independent paths, while cross-rule/scenario comparisons are paired. The effective sample count must never be reported as 450,000 independent observations. Conditional detection uses the number of paths surviving the pre-change phase, only 317 for the naive alternatives in this output; its uncertainty is correspondingly different.

Wilson intervals are marginal Monte Carlo intervals under this simulator, not simultaneous bounds or a claim that every interval contains the exact value. In the mean 3 alpha-spending row, the reported exact conditional detection probability 0.9872151588 is outside the displayed Wilson interval [0.9880253218,0.9899014904]. This can occur for a random 95% interval and does not by itself invalidate the generator or justify changing the seed. It should not be hidden or described as universal agreement with all interval bands.

## Narrowings and reproducibility observations

- `all_checks_pass` covers the 15 recorded false-alarm and unconditional correct-first-detection comparisons. It does not implement a separate numerical acceptance test for conditional detection or delay. The delay formula was independently reviewed here; do not describe all reported estimands as having passed automated checks.
- Floating-point Wilson output includes an upper endpoint 1.0000000000000002 in one row. This is display-rounding noise; clamp presentation to [0,1] in an amendment or rendering without modifying original outputs.
- results.json records Python and NumPy versions but not the SciPy version used for `ndtr`. Add that provenance in a separate amendment if available; the current result should not claim a complete numerical dependency lock solely from this file.
- The first-alarm/no-budget-reset design deliberately avoids repeated post-stop costs and subsequent regime changes. Its low false-cost result is not a portfolio utility result, and alpha spending sacrifices later power by construction.

No blocking mathematical disagreement was found within the stated design. Retain the finite scope, the untested dependent/overlapping/estimated-null cases, the first-alarm conditioning and the Monte Carlo interval exception above.
