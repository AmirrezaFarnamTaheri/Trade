# TradingGYM paper-pilot validation protocol

**Registered December 3, 2026 · Application baseline `44a025f`**

Ask whether the components named in the remediation plan can distinguish an economically possible paper trade and an admissible research result from plausible-looking counterexamples. Use synthetic fixtures with independently calculable outcomes. Treat the observed application behavior and the proposed acceptance rules as separate measurements.

## Frozen experiments

| Study | Baseline and comparison | Primary check |
|---|---|---|
| Entry and exit marks | Run Candidate A's hourly evaluator on a 3 × 3 grid. The price move before entry and the move while held each take values −10%, 0%, +10%. Inject signals on the same UTC slots in all nine fixtures so selection cannot change with the price. Use the runner's 30 bp round-trip fee and identical equal-weight symbols. The independent result is exit open divided by entry open minus one, less the stated cost. | The daily-return score agrees within 0.02 percentage points. Changing only the price before entry leaves the fee-adjusted result unchanged, and the interval ending at exit is counted. Also record the scorer's per-trade net as a cross-check. |
| Checkpoint predicates and dates | Run Candidate B with synthetic candles at and around both boundaries and controlled statistics. Keep all other inputs fixed while switching one of the held-out DSR, placebo p, PBO, or causality values to a failing boundary. Include a passing positive control and insufficient held-out evidence. Inspect sample membership with sentinel dates. | Compare the production verdict to the explicitly defined independent G2 fixture rule and the inclusive 365-day window. Fixture statistics isolate wiring. Actual fee and statistic calibration remain outside this test. |
| Executable depth | Use the existing depth replay with a one-second submit delay. Compare a stable book, an ask moving through a buy limit before arrival, and two orders each requesting eight units from the same ten-unit ask. | Match 8, 0, and a combined 10 units respectively. Use event-time receipts and the same declared limit and latency. |
| Cash-flow accounting | Use the existing cash-flow return routine with a flat book, a 100 USDT outside top-up, and an owned internal 200 USDT transfer with a 1 USDT fee. Compare unadjusted NAV change with the convention that only outside funding changes contributed capital. | The outside top-up has 0% investment return and the internal transfer costs 0.1%, with consolidated NAV of 999 in transit and after settlement. Use exact arithmetic. The transfer scope balances are specified fixture inputs, and the return helper does not establish that they were reconciled by an actual transfer pipeline. |
| Decision-to-ledger recovery | Use a disposable decision/receipt harness with two independent effects. Compare a slot-only resume rule with reapplying stable per-effect identities and consulting durable ledger receipts. Interrupt before the first effect, after the first commit and before the reply, and after the second commit and before the reply. Include uninterrupted and expired-pending cases. | Valid executions converge to exactly the expected postings. Retrying adds no duplicate effects, final balances match uninterrupted execution, and an unused expired intent has an explicit terminal outcome. Label this a proposed handoff fixture, separate from the deployed scheduler. |

Use the local TradingGYM source and Python environment. No sealed historical outcomes, exchange requests, live balances or funded credentials enter the fixture inputs. The results diagnose software behavior on the version above. They do not measure market edge. An implementation change belongs in a separate code revision with the failed and passing controls carried forward.

## Stopping rule

Run the five studies, repeat the deterministic suite once, and reconcile every mismatch with a trace or an explicit limit. Then synthesize which tasks should be prerequisites of the one-venue pilot and which should be prerequisites of the checkpoint. A follow-up should start from those identified boundaries.
