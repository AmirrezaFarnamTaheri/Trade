# Negative results, rejected ideas and evidence limits

## Research retrieval and software limits

- 2026-12-08: `https://skfolio.org/user_guide/cross_validation.html` returned an internal inaccessible-page error. No claims rely on this URL. Official homepage and retrieved optimization/API docs supply the actual software evidence.
- skfolio DistributionallyRobustCVaR documentation says transaction costs and regularization are unsupported by that estimator. This is an implementation boundary; piecewise linear transaction costs are not intrinsically incompatible with every DRO formulation.
- QuantLib official reference labels documentation incomplete. API/model conventions require independent fixture verification and pinned versions. No QuantLib/Riskfolio/skfolio package was installed, benchmarked or production-certified here.
- Riskfolio documentation and repository snapshots show different enumerated feature counts. Avoid feature-count marketing and pin exact release+solver when evaluating. Only shared, explicit families of capabilities are recommended.
- Independent published evidence (DeMiguel et al.) reports no consistently superior estimator among its fourteen studied models across seven datasets. This motivates equal-weight and robust-estimation baselines; it does not prove a universal superiority theorem.

## Experiment PORT-EXP-01

- Independent maximal sleeve requests fail cash, factor, gross, net and counterparty constraints. Their algebraic terminal cash is not attainable and is null in the economically valid result field.
- Feasible period-return ranking is worse than the fixed static allocation in this synthetic case. More active ranking is not necessarily more useful.
- The deterministic joint optimum is fragile to all five preregistered stresses. It allocates to its stated cash and factor boundaries; it is not robust to unmodeled return or settlement uncertainty.
- B's failure to earn its assumed3% leaves the frozen plan1.05 CU below the t3 reserve floor. That is a reserve breach, not by itself proof of a missed contractual liability. Delayed B settlement makes the full frozen plan impossible at t1; an actual system would need to suspend discretionary C, draw on separately authorized contingency resources, or otherwise follow a pre-approved recovery policy.
- Stress-known-at-t0 reoptimization is a counterfactual, not a policy observed adapting without foresight. No performance gain from learning or RL was tested or demonstrated.
- Netting and hedge subcases are arithmetic assertions and authority examples. The reservation subcase is a small simulated state machine. Neither is production-grade accounting or real venue integration.
- LP, separately coded vertex enumeration and exact rational analytical certificate agree. All were authored by one specialist; algorithmic verification is independent, but independent human/agent review remains requested from root.
- The raw field `liabilities_and_execution_obligation_feasible` conservatively means the complete prescribed plan including its cash floor is feasible. A false value does not identify which real obligation would actually default, because no emergency recourse policy is simulated.

## Rejected or deferred ideas

Reject naive compounding of a one-time return; net-only financial limits; one ledger per strategy with unconstrained pooling; a policy's power to alter mandate, cash, netting eligibility or tax status; autonomous override of protected hedges; and blanket allocation of every idle dollar. Defer RL allocation until a specific dynamic problem defeats deterministic MPC/DP baselines under matched costs and constraints. Defer personalized tax/wealth allocation until the actual owner, account, jurisdiction and goals are supplied.
