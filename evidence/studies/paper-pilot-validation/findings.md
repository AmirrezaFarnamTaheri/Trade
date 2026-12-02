# TradingGYM paper-pilot validation

December 3, 2026 · Application revision `44a025f` · [Registered protocol](protocol.md) · [Raw results](results.json)

## What we learned

Two functions in the Instant checkpoint script disagreed with the declared return or admission rules. Both findings reproduced on controlled synthetic data. Eleven other scenarios confirmed specific replay and accounting behavior or the feasibility of a small recovery design.

| Study | Result | What the study exercised |
|---|---|---|
| **H1. Return timing** | **6 of 9 daily returns disagreed.** The largest error was 20 percentage points. | Actual Candidate A evaluator and per-trade calculation, with an isolated candle database and deterministic entry and exit signals. |
| **H2. Checkpoint logic** | **3 of 9 cases received an incorrect pass.** A separate case included 367 days in a 365-day window. | Actual Candidate B gate predicate and date slicing. Statistics and portfolio weights were supplied as fixtures. |
| **H3. Executable size** | **3 of 3 agreed.** Orders filled 8 units at a stable quote, 0 after the quote moved, and 8 then 2 when two orders shared 10 units. | Actual depth replay with a small synthetic book and a one-second order-arrival delay. |
| **H4. Cash flows** | **3 of 3 agreed.** A 100-unit deposit raised account value by 10% and left investment return at 0%. A transfer with a 1-unit fee returned −0.10%. | Actual cash-flow return helper supplied with independently specified balance and fee snapshots. |
| **H5. Recovery** | **5 of 5 agreed in a prototype.** A slot-only retry missed 0–2 required effects depending on where the run stopped. | A temporary SQLite model of a recorded decision and two linked effects. Production scheduling and order placement were outside this prototype. |

## How the disagreements arose

**Candidate A.** The evaluator mutates the position at a bar's open and uses the new position to calculate the price movement that ended at that open. A new holding receives the preceding move. A holding closed at that open loses credit for the move it actually experienced. With a 10% pre-entry gain and a 10% loss while invested, the daily series reported **+9.70%** and the per-trade result reported **−10.30%**, using the same modeled cost. The three equal-move cases happened to agree. Calculate each interval from the position held during that interval and check that daily returns and trade returns reconcile on isolated trades. [Candidate A loop](../../../gym-core/scripts/instant_gate_check.py#L155)

**Candidate B.** The gate uses the full-period Deflated Sharpe Ratio probability in its predicate. That probability adjusts the evidence for trial selection and return distribution. Supplying **0.99** for the full period and **0.91** for the held-out period produced a pass against a held-out minimum of **0.95**. The gate also passed placebo values **0.05** and **0.20**, both rejected by the written strict cutoff of **p < 0.05**. The placebo checks how often a simulated no-signal comparison would look at least as strong. A probability of backtest overfitting (PBO) of **0.50**, a missing PBO, failed causality, and an undersized sample all blocked as intended. The date slice starts on November 24, 2025 and currently lacks the November 23, 2026 end bound. The fixture supplied extra days and confirmed both were counted. [Candidate B evaluation](../../../gym-core/scripts/instant_gate_check.py#L396) · [Written rules](../../../docs/2027-02-08-checkpoint-protocol.md#L14)

## Which checks belong in the pilot

1. **Correct evidence before interpreting it.** Fix the two evaluators first. Keep each boundary case and one passing control. Capture the precise selected dates and stage-specific statistics in the checkpoint receipt. Verify executable fee schedules, the registered 21-trial denominator and the 500-run placebo separately using pinned inputs. The fixture verified rule application with supplied statistics.
2. **Carry executable quantity through the workflow.** Use observed depth at the order's arrival and consume it once across competing orders. Apply separate minimum-size, freshness, and price-limit checks. Report a conservative finite fill range when order-level depth is unavailable. The three replay cases cover one book and a fixed delay.
3. **Keep a transfer visible at every stage.** Record the source debit, in-transit asset and destination credit under one transfer identity. Scope the spendable balances to their respective accounts. For the test, venue A drops from 1,000 to 799, 200 is in transit, and that same 200 later appears at venue B. The total is 999 after the fee both while in transit and after settlement. Post the fee once as an investment cost. Only an external contribution or withdrawal adjusts out the capital flow.
4. **Resume each effect from its own receipt.** Reuse the journal slot and the financial store's order identities. Record a terminal disposition for an expired intent. Recover after the decision commit, partial completion, or an unanswered success. Reopening the prototype recovered the valid pair to a balance of 698, and the expired case retained 899 with one recorded effect. Confirm this behavior through the actual scheduled paper entry point before switching the pilot.
5. **Lock the interpretation before running the comparison.** The already seen stress window can exercise engineering and failure cases. Register an untouched or prospective cohort before claiming independent edge. Preserve an explicit insufficient-data outcome. [Stress-window inventory](../../../docs/architecture/ensemble-gateway-design.md#L82) · [Evidence custody rules](../../../gym-core/docs/independent-custody-protocol.md#L46)

## Reproducibility and limits

From the repository root with the project's Windows virtual environment available, run:

```powershell
gym-core/.venv/Scripts/python.exe evidence/studies/paper-pilot-validation/run_fixtures.py
```

Protocol commit `e417202` preceded evaluation. The runner requires the three source files it exercises to match the pinned application revision and records their SHA-256 digests. Two runs wrote identical JSON with SHA-256 `6715d863337e1aec150a26388c9322f1dd729da8cf3129bb4b1dcaa816b18b0c`. Three existing targeted tests passed for shared liquidity, a late fill after restart, and duplicate concurrent admission. The 29 scenarios measure synthetic behavior. Transfer posting and interrupted scheduler handoffs still need integration checks.

Two literature notes informed the study design. Byrd, Hybinette, and Balch model exchanges with distinct event and message-arrival times in [ABIDES](https://arxiv.org/abs/1904.12066). That distinction motivated the order-arrival fixture. Bailey, Borwein, López de Prado, and Zhu estimate the probability that a strategy selected in sample performs poorly out of sample in [The Probability of Backtest Overfitting](https://scholarworks.wmich.edu/math_pubs/42/). Their work informed the separation of gate logic from the quality of the supplied statistics and holdout.
