# Negative results, counterexamples and scope failures

All findings are preserved rather than used to tune away adverse cases. Frozen original baseline/protocol/code/fixture/results were not modified.

## Registered study negatives

1. **Positive marked equity is insufficient for dated cash solvency.** S06/WATERFALL retains 67,900 marked equity but 20,300 shortfall; S09 retains 13,700 equity with 32,300 shortfall; S11 retains 13,700 equity with 37,300 unpaid debt/payables. Residual assets and liabilities remain separately reported.
2. **A declared liquidation policy does not guarantee survival.** Four of thirteen WATERFALL scenarios and seven NO_ACTION scenarios miss a deadline. Fixed available exits do not remove the joint-shock deficit.
3. **Prepositioning is not a complete cure.** S12 conserves initial wealth and reduces S06 shortfall by 12,000, but 8,300 remains. The study assumes the shock is known at time zero; it supplies no causal prediction evidence.
4. **Terminal success can conceal an earlier breach.** S04/NO_ACTION misses 14,000 and S10/NO_ACTION 12,000 at 6h, although both later cure by 24h. Missed-deadline flags stay true.
5. **Issuer/default loss and immediate liquidity failure are different.** S07 loses 40,000 marked asset value without missing immediate obligations in this cash ladder. S01 depeg alone loses 8,000 without a deadline miss. No universal freeze/default outcome is implied.
6. **Debt and collateral must not be erased or double-counted.** Cash collateral remains an encumbered asset; principal remains debt until paid. S11 acceleration replaces the simultaneous margin demand in this specified model. No liquidation/stop label extinguishes either obligation.
7. **Independent validation narrows the dependency claim.** Issuer/bridge impairments are manually supplied fixture conditions, not demonstrated general automatic graph propagation. Overlapping exposure totals cannot be summed as separate assets.
8. **Finite horizons remain material.** The 24h terminal report retains 72h debt. Future financing, dynamic liquidation and ultimate recovery are not evaluated. No calibrated probabilities, minimum safe reserves, real capital adequacy or leverage permission follow.

## Source and semantic review corrections

9. **MKT-S18 source-title/cohort attribution failed.** `/deribit/coinbase-faqs` is Coinbase User FAQs, not the institutional FAQ. Correct institutional and Deribit migration documents support only their actual cohorts. Original record remains unchanged; cross-review.json preserves corrected URLs and scope.
10. **Staff guidance is not binding approval.** SEC tokenized-securities statement has no legal force; the fund educational bulletin is also staff material. ESMA classification guidelines/registry information have defined scope; white-paper notification is not safety or access approval. No user eligibility approved.
11. **Current holder-economics mechanisms differ.** UNI burn mechanics and AAVE reserve-held purchases are not the same mechanism, and neither automatically distributes protocol revenue to every token holder. Unsupported direct DCF is not proof of zero economic value.
12. **InvestmentThesis finite tests do not establish semantic completeness.** Static review found unconstrained model inputs, truthiness-based holder-bridge verification, calibration_ref without evidence-ID resolution, and expiry tested against artifact as_of rather than live consumption time. The schema's no-funded-authority boundary remains supported; no funded bypass was identified or tested.
13. **Revised Fed model-risk guidance excludes agentic/generative AI.** It is a bounded banking-design analogy, not a basis for agentic approval or financial delegation.

## Project and arithmetic negatives

14. **Main NAV unit defect reproduced independently.** At a USD-per-USDT basis 0.8/1.2, main's multiplication differs from dimensional division. Main agrees only at parity in the three specified cases; the separate unmerged repair agrees in all three. No live market validation or deployment claim.
15. **Main treasury suggestions do not establish cash reservations or complete liquidity.** Source inspection identifies source-budget reuse and unavailable-mark/utilisation issues addressed in separate repairs. Repairs remain unmerged; actual transfer restrictions and settlement windows need external evidence.
16. **Bid-based valuation is not complete liquidation evidence.** Current available/debt marking and seven named shocks do not establish finite size, nonlinear payoff coverage, settlement speed, actual custody eligibility or calibrated tails.
17. **Source DISARMED is not observed installed-host state.** No present host, accounts, remote orders, balances, credentials or permissions were inspected. STOP acknowledgement does not prove canceled orders or settled exits; HALT also stops automatic exits.
18. **Historical accepted tests are not current operational certification.** Prior broad local repair tests were read, not rerun. No current native Windows/disposable-host, real-browser or same-head remote CI completion was claimed by this assignment.
19. **Economics remain conditional.** Owner resources, liability schedule, exact accounts/jurisdiction, data rights, costs, tax, funding, latency and available recovery staffing are unknown. No profitable multi-market/HFT or affordable full autonomy claim is established.

The independently re-expressed existing market/investment arithmetic matches all 23 fixed reviewed cases within the specified exact/rounding comparisons; this supports narrow mechanisms, not performance or deployment. See cross-review/arithmetic-review.json, experiments/report.md and cross-review.json.
