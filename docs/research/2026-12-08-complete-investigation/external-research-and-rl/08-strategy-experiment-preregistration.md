# Preregistration — exact decision value, irrelevant information, and complementary studies

Status: registered before implementation or outcomes. Date: 2026-12-08. Synthetic analytical experiment only; no venue data, market payoff, user demand, financial return, or product ROI is measured. All numbers are dimensionless illustrative utility units.

## Question

Can a research/data-acquisition ranking based on total information or one-step expected value miss the best feasible evidence choice, even with exact inference and correctly specified finite models?

## Models and fixed constants

Case A: binary decision-relevant state H has prior P(H=1)=0.4. Choose act or abstain; act utility is +4 if H=1 and -3 otherwise; abstain utility is 0. Evidence R reveals H without error and costs 0.2. Evidence Z reveals one independent uniform variable with 16 categories and costs 0.2. Both streams are eligible. Compare no acquisition, maximum joint-state entropy reduction, and maximum net one-step EVSI. Repeat P(H=1) on the fixed grid {0.05,0.2,0.4,0.6,0.8,0.95}. Use base-2 Shannon entropy and net expected terminal utility. Acquisition selection by information gain ignores utility; ties use lexical name.

Case B: independent fair bits A and B determine H = A XOR B. Same act/abstain utilities as Case A. A study perfectly reveals one bit; each costs 0.2. Compare no study, a myopic one-step net-EVSI rule with stop option, a fixed paired-study policy, and exact enumeration of all subsets of the two studies. Report posterior decision utility and net value. No claim is made that XOR resembles actual financial data; it is a constructive counterexample to universal greedy-optimality claims.

Case C: purchase a perfect H study, but evaluate affordability and delay sensitivity. Reuse Case A grid; study costs {0,0.2,0.5,1,2}, and horizon multipliers {0,0.25,1}. Scale terminal utility by horizon multiplier before subtracting cost. Report all cells; no parameter selection after results. The zero horizon explicitly models evidence arriving after the relevant decision expires. Compare buy versus stop using exact net EVSI.

## Metrics and acceptance

Primary metrics: prior best decision utility, expected posterior best decision utility, gross EVSI, acquisition cost, net study value, selected action/study, and entropy reduction. Exact enumeration is the reference calculation. Tests assert probability normalization, no perfect-information bound violation, independence of irrelevant Z, and agreement between direct enumeration and closed-form binary values. No confidence intervals are appropriate for these exact finite calculations.

The strategic hypothesis is supported **only as an existence result** if (i) total-state information selects irrelevant Z while decision value selects R in at least one predeclared grid cell, and (ii) the myopic rule stops while the paired study has positive net value in Case B. If either fails, report failure and do not modify constants. All Case C values are retained regardless of pattern.

## Stopping and scope

One script, standard library only, no learned scheduler or hyperparameter search. Stop after exact calculations and independent arithmetic review. Do not expand into a benchmark. Findings cannot estimate empirical regret, learning efficiency, value of actual data, or adoption ROI. The proposed practical response is to allow a small explicitly registered bundle of complementary studies and an expiry field, not to infer that a full POMDP or RL allocator is warranted.
