# RISK-EXP01 — Treasury, dependency and finite-liquidity stress

## Scope and provenance

This is one preregistered synthetic mechanism study: 13 scenarios × two policies = 26 runs, each evaluated at 6 and 24 hours. Every registered run is preserved. No probabilities were assigned. No account data, venue calls, credentials, real orders, project imports or deployment were used. Monetary units are hypothetical USD, not an actual owner portfolio or recommended capital level.

The immutable protocol/configuration/implementations were SHA256-frozen at 2026-12-08T17:41:43.656072+00:00 before results. `protocol-freeze.json` records exact hashes. `engine.py` is a stateful account-and-payment implementation; `oracle.py` independently expresses cumulative flows and balance-sheet identities without importing the engine. Both were authored by assignment08; this is algorithmic independence, not independent investigators. Assignment10 subsequently reconstructed copied frozen cases independently: 26 runs, 52 stage ledgers, exact agreement. Its receipt and limitations are preserved in `independent-review-receipt.json`; originals were not changed.

## Fixed balance sheet and policies

Baseline assets total 135,000: immediate cash 18,000; cash at another bank 12,000 accessible after 12h; exchange cash 5,000 accessible after 4h; native stablecoin 25,000 and bridged form 15,000 sharing an issuer; risky asset 10,000; pledged collateral 40,000; settlement receivable 10,000 accessible after 12h. Baseline gross liabilities are 52,000: funding 2,000 and short debt 15,000 due at 6h, operating payable 5,000 due at 24h, long principal 30,000 due at 72h. Equity is 83,000. Scenarios explicitly alter marks, funding, route availability, timing and/or debt maturity.

NO_ACTION makes no voluntary sales. WATERFALL uses a fixed declared sequence of finite redemption/market routes to meet matured payments, a margin top-up if due, and a 5,000 cash target. Each route has a maximum quantity, price, required dependency and settlement time. It does not create liquidity beyond those quantities or reborrow. Available cash is a generic payment pool; S10 freezes one original cash source while other routes may still settle into that pool. This assumption is not an all-bank/payment-system outage model.

Both policies know the declared scenario at time zero. WATERFALL therefore tests conditional feasibility, not the ability to predict a shock or react before it. Its payment priority is an explicit modelling convention, not a legal insolvency waterfall. Reserve target is a soft buffer, not an additional debt. Due liabilities take priority over preserving that target.

A collateral top-up moves cash into an encumbered asset; it neither expenses that cash nor repays principal. An unpaid call is shown separately from balance-sheet debt. When the long loan is accelerated in S11, full debt settlement replaces the margin call to avoid double counting. Collateral is not automatically released on partial debt repayment. Later receipts can cure arrears, but a missed 6h deadline remains recorded. The 72h obligation remains outstanding at the 24h terminal horizon unless accelerated and paid.

## All registered outcomes

Amounts are rounded for display only; raw JSON preserves exact rational values. “Residual assets” excludes accessible cash and includes encumbered cash collateral; “gross debt/payables” includes all unpaid principal, funding and operating liabilities, including those not yet due. “Matured debt” is the overdue portion; “call” is the separate unmet cash collateral demand. Terminal shortfall equals matured debt plus unpaid call; it does not include the soft reserve target.

| Scenario | Policy | Cash accessible at 24h | Residual assets | Gross debt/payables | Matured debt | Unpaid call | Shortfall at 24h | Marked equity | Any missed deadline |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| S00 | NO_ACTION | 23,000 | 90,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S00 | WATERFALL | 23,000 | 90,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S01 | NO_ACTION | 23,000 | 82,000 | 30,000 | 0 | 0 | 0 | 75,000 | No |
| S01 | WATERFALL | 23,000 | 82,000 | 30,000 | 0 | 0 | 0 | 75,000 | No |
| S02 | NO_ACTION | 23,000 | 90,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S02 | WATERFALL | 23,000 | 90,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S03 | NO_ACTION | 18,000 | 95,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S03 | WATERFALL | 22,000 | 91,000 | 30,000 | 0 | 0 | 0 | 83,000 | No |
| S04 | NO_ACTION | 3,000 | 110,000 | 30,000 | 0 | 0 | 0 | 83,000 | YES |
| S04 | WATERFALL | 22,000 | 90,909.09 | 30,000 | 0 | 0 | 0 | 82,909.09 | No |
| S05 | NO_ACTION | 0 | 112,000 | 33,000 | 3,000 | 0 | 3,000 | 79,000 | YES |
| S05 | WATERFALL | 5,000 | 104,000 | 30,000 | 0 | 0 | 0 | 79,000 | No |
| S06 | NO_ACTION | 0 | 107,000 | 38,000 | 8,000 | 20,000 | 28,000 | 69,000 | YES |
| S06 | WATERFALL | 0 | 102,900 | 35,000 | 5,000 | 15,300 | 20,300 | 67,900 | YES |
| S07 | NO_ACTION | 23,000 | 50,000 | 30,000 | 0 | 0 | 0 | 43,000 | No |
| S07 | WATERFALL | 23,000 | 50,000 | 30,000 | 0 | 0 | 0 | 43,000 | No |
| S08 | NO_ACTION | 23,000 | 75,000 | 30,000 | 0 | 0 | 0 | 68,000 | No |
| S08 | WATERFALL | 23,000 | 75,000 | 30,000 | 0 | 0 | 0 | 68,000 | No |
| S09 | NO_ACTION | 0 | 52,000 | 38,000 | 8,000 | 25,000 | 33,000 | 14,000 | YES |
| S09 | WATERFALL | 0 | 51,000 | 37,300 | 7,300 | 25,000 | 32,300 | 13,700 | YES |
| S10 | NO_ACTION | 5,000 | 108,000 | 30,000 | 0 | 0 | 0 | 83,000 | YES |
| S10 | WATERFALL | 22,000 | 90,929.29 | 30,000 | 0 | 0 | 0 | 82,929.29 | No |
| S11 | NO_ACTION | 0 | 52,000 | 38,000 | 38,000 | 0 | 38,000 | 14,000 | YES |
| S11 | WATERFALL | 0 | 51,000 | 37,300 | 37,300 | 0 | 37,300 | 13,700 | YES |
| S12 | NO_ACTION | 0 | 104,000 | 35,000 | 5,000 | 11,000 | 16,000 | 69,000 | YES |
| S12 | WATERFALL | 0 | 102,900 | 35,000 | 5,000 | 3,300 | 8,300 | 67,900 | YES |

### Scenario definitions and comparison

| Case | Declared mechanism | Maximum deadline shortfall NO_ACTION | Maximum deadline shortfall WATERFALL |
|---|---|---:|---:|
| S00 | Baseline | 0 | 0 |
| S01 | Stablecoin mark depeg to 0.8; issuer redemption remains available | 0 | 0 |
| S02 | Issuer redemption freeze alone | 0 | 0 |
| S03 | Exchange withdrawal freeze alone | 0 | 0 |
| S04 | Collateral haircut rises from 25% to 75% | 14,000 | 0 |
| S05 | Bank/receivable delayed to 72h; funding payable rises to 6,000 | 3,000 | 0 |
| S06 | Joint depeg, redemption/bridge/withdrawal freeze, haircut, delay, funding and reduced depth | 28,000 | 20,300 |
| S07 | Common issuer failure impairs both stablecoin forms | 0 | 0 |
| S08 | Bridge failure impairs bridged form only | 0 | 0 |
| S09 | Common issuer plus collateral impairment, freezes/delays/funding and shallow risky-asset exit | 33,000 | 32,300 |
| S10 | Original 18,000 bank cash source restricted | 12,000 | 0 |
| S11 | S09 plus long debt acceleration; replaces margin top-up | 38,000 | 37,300 |
| S12 | S06 with 12,000 cash prepositioned; initial total wealth unchanged | 16,000 | 8,300 |

## What the results establish

The independently reviewed joint-shock S06 reaches a 20,300 cash shortfall despite 67,900 positive marked equity. Assets still exist; the available routes cannot turn enough of them into payment cash by the deadline. The common-issuer/collateral stress S09 leaves 32,300 shortfall and 13,700 equity. Accelerated debt in S11 leaves 37,300 unpaid debt/payables, 51,000 residual assets and zero accessible cash. Liability repayment is never inferred from a kill switch, favorable mark, liquidation flag or posted collateral.

The same-wealth prepositioning counterfactual S12 lowers S06 shortfall by exactly 12,000, from 20,300 to 8,300. It does not eliminate failure. This demonstrates that location and arrival time matter separately from total wealth; it does not establish how to anticipate an actual freeze.

In S04, NO_ACTION misses 14,000 at 6h and later cures it. S10 similarly misses 12,000 before later receipts. Their zero terminal shortfalls do not erase the earlier failure. WATERFALL avoids these declared misses at explicit liquidation costs. In contrast, common issuer failure alone (S07) loses 40,000 marked asset value without missing immediate obligations because the cash ladder still suffices. A depeg alone likewise is not necessarily a payment default. Liquidity and solvency measures must both be retained.

Assignment10 independently bounded all usable route proceeds. Within the fixed fixtures, the 20,300 (S06), 37,300 (S11), and 8,300 (S12) terminal shortfalls are attained lower bounds even after allowing every declared route. This is a feasibility certificate for those fixtures, not a proof of universal WATERFALL optimality.

## Negative results, limits and stopping

Four WATERFALL cases still miss a deadline: S06, S09, S11, S12. Seven NO_ACTION cases miss a deadline. The study does not justify a safe reserve percentage, a probability of ruin, leverage permission, a forecast-quality claim or profitable trading. Marks, haircuts, maturity, recoveries and route depths are deliberately supplied, not estimated from market data.

Issuer/bridge impairments are manually specified scenarios. The study does not implement a general automatic dependency propagation engine; overlapping dependency exposure totals must not be added as independent assets. It also lacks legal priority disputes, dynamic liquidations/cross-default, market feedback, adaptive adversaries, tax, full multi-currency conversion, gas/MEV, stochastic intraday route failures and a horizon beyond 24h. All can matter operationally. The narrowly defined mechanism and arithmetic questions are answered; further optional scenarios are not needed to claim completion of this registered study.
