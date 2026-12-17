# TradingGYM implementation roadmap for Wallex and Nobitex

**16 December 2026 · Spot and تعهدی · Research and PAPER only**

This plan replaces the sequencing and venue assumptions of the [November master specification](profitable-system-plan.md) and the two proposed agent roadmaps. Historical registrations, [trial results](../gym-core/docs/trial-log.md), owner decisions and the [February 8 checkpoint](2027-02-08-checkpoint-protocol.md) retain their original terms. This is a work plan. No new strategy, account, leverage or execution authority has been approved.

**Objective.** Determine whether a 10,000 USDT research account can earn material, repeatable net gains over idle USDT and feasible passive alternatives at acceptable risk. Count all capital, including inactive cash and immobilized collateral. Prefer the simplest supported policy. No participation, a passive allocation, an active spot book and a portfolio with margin are all possible outcomes.

[Independent critique](research/2026-12-16-trading-roadmap-review.md) · [Nobitex verification](research/2026-12-16-nobitex-verification.md) · [Spot and margin snapshot](research/2026-12-16-nobitex-markets.csv) · [Two-venue margin inventory](research/2026-12-16-margin-comparison.csv)

## 1. Decisions and constraints

- Both exchanges enter the same study from day one. Compare each venue separately before combining. Include USDT and local-currency markets. Keep the 10,000 total across venues, with 1,000 and 5,000 sensitivity runs. No assumed global venue, free transfer, stablecoin redemption or unverified discount.
- Spot purchases require available settled cash. No naked spot shorts. For تعهدی, test permitted long and short positions separately at the lowest supported exposure, then 1.5× and 2× only where valid. **2× is a ceiling.** Apply it to selected leverage and effective exposure after fees and rounding. I also propose a conservative 2× gross exposure ceiling at both venue and consolidated account levels. A smaller venue, account, instrument, side, liquidity or strategy limit always wins. Start comparisons at ≤1× aggregate gross.
- Use gross absolute marked risky exposures including spot, both margin directions and worst-case outstanding fills, divided by conservative net equity after liabilities. Count the underlying economic position once. Do not double-count borrowed funding as another investment. Do not offset longs and shorts for gross limits. Track stablecoin, FX, issuer and venue concentration separately. Example at 10,000 equity, 6,000 spot plus 8,000 long and 7,000 short is 2.1× gross and fails despite 7,000 net exposure. A mark shock can cause a breach after admission. Block increases, cancel outstanding increases and follow the simulated reduction policy. Never assume an immediate exit.
- Child ceiling is 500 USDT equivalent at worst permitted price with fees and FX reserve. Smaller probes at 100 and 250. Apply parent, inventory, participation and exit limits independently. Do not split to defeat limits. Give every experiment a loss budget, drawdown stop, liquidity reserve and exposure caps fixed before scoring. If risk parameters or the required account evidence are missing, allow labeled scenarios only.
- Research priority is 12h and daily, then 4h and 6h. Evaluate 3-, 7- and 30-day holds or schedules on completed data. Keep sub-4h observations for execution, health, event timing and separately justified tests. The clock simulation supplies a cost sensitivity, not a universal bound.
- For prospective 250 USDT-equivalent spot selection, enumerate the [filtered signal grid](../evidence/h2a-studies/signal-grid.csv) and use the [second-stage modeling universe](../evidence/h2a-studies/model-universe.md) for model comparisons before dated risk and execution checks. The [screening rules](../evidence/h2a-studies/signal-screen.md) apply only to that search. Preserve every instrument for observation, historical comparisons, hedging analysis and position management.
- Keep custody disarmed and funded loss authority at zero. Obtain qualified review of data rights, account and jurisdiction, sanctions, issuer, venue, API terms and withdrawal eligibility before any funded consideration. Both exchanges are named in [OFAC FAQ 1257](https://ofac.treasury.gov/faqs/1257). Two balances can share correlated legal, network and stablecoin risks.

### Coverage and priority

On December 16 the [Wallex public margin list](https://api.wallex.ir/margin-trade/v1/public/markets) returned 35 pairs (18 USDT, 17 TMN), each with a 21-day maximum age field. [Nobitex](https://apiv2.nobitex.ir/margin/markets/list) returned 131 (65 USDT, 66 IRT). Matching literal base and normalized quote found **25 common pairs, 10 Wallex-only and 106 Nobitex-only**. The snapshots are asynchronous. Verify economic identity, multipliers and settlement independently. Raw Wallex risk coefficients and Nobitex leverage fields have different definitions. Never use either public maximum as a risk target.

| Research order | Exposure | Wallex | Nobitex | First question |
|---|---|---|---|---|
| 1 | BTC, ETH, XAUT | Spot and margin | Spot and margin | Can the two adapters reproduce the same decisions at matched opportunities and risk? |
| 2 | PAXG, local USDT conversion | Check each spot route and freshness, PAXG absent from margin list | PAXG spot, USDT/IRT also appears in margin list | Can a second gold issuer or different quote currency improve realized diversification or exits? |
| 3 | SLVON, USOON, COPXON | Spot and public margin on both quotes | Spot only in snapshot | Are discounts collectible at actual size after waiting, financing and liquidation risk? |
| 4 | Remaining common margin markets and venue-specific liquid crypto | Point-in-time admission | Point-in-time admission | Does breadth improve net results after shared capital and selection costs? |
| 5 | Equities, boxes, pools | Verify listed equivalents and claims separately | TSM, SKHY, BABA, NX products | Are trading hours, turnover, rights, NAV and redemption adequate? Keep outside the primary baseline until demonstrated. |

## 2. Implementation sequence

Estimates are proposed engineering days for one contributor, excluding observation time, external decisions and failed gates. Each ticket ends in a reviewable change, tests and a dated receipt with commit, dirty diff hash, input hashes, command, cutoffs, exceptions and disposition. Reuse existing owners. No parallel trading framework.

| Order | Work package | Depends on | Estimate | Exit evidence |
|---|---|---|---:|---|
| P0.1 | Storage and collector recovery | Start | 2–5 | Restore rehearsal and one compatible writer per feed |
| P0.2 | Regression and evidence boundaries | Start | 1–2 | Green affected tests and reservation map |
| P0.3 | Market identity, units and clocks | P0.2 | 2–4 | Golden fixtures for both venues and both quotes |
| P1.1 | Targeted collection and history | P0.1–3 | 3–5 | Reconciled scheduled coverage by instrument |
| P1.2 | Shared spot ledger and execution costs | P0.3, fixtures first | 4–7 | Balanced accounts and capacity surfaces |
| P1.3 | Executable investment baselines | P1.1–2 | 3–5 | Matched cash, passive and risk-control reports |
| P2.1 | Separate margin term models | P0.3, parallel with P1 | 4–7 | Validated contracts or explicit unsupported states |
| P2.2 | Margin lifecycle and stress replay | P1.2, P2.1 | 5–9 | Reconciled long, short, liquidation and outage paths |
| P3 | Registered economic experiments | P1.3 for spot, P2.2 for margin | 5–10 | Family-level decisions with uncertainty |
| P4 | Conditional model and allocation improvements | P3 survivors | 5–10 | Paired incremental value at intended size |
| P5 | Frozen autonomous PAPER and recovery | Validated baseline or survivor | 4–7 plus observation | Operational receipts and independent disposition |
| P6 | Independent qualification decision | Existing governance | Separate | Written decision, no automatic promotion |

Begin prospective recording as soon as its P0 dependencies pass. Keep developing fixtures and historical diagnostics during downtime. A blocked margin path must not delay an independently valid spot study. A failed signal must not trigger an automatic model upgrade.

### P0.1 — Prevent data loss and restore trustworthy collection

1. Recheck free space, growth, scheduled jobs and writer ancestry. At inspection only 4.17 GiB remained and recent raw growth was 2.4–3.45 GB per active day. Reserve space for database journals, restore tests and safe shutdown. Forecast days remaining from rolling high growth. Stop ingestion before exhausting the reserve.
2. Inventory hot tables, cold partitions, pins, quarantine, trial inputs and backup hashes. Identify the owning storage version. The local version-8 packed database exposes views where the current schema guard expects tables. Inspect commit `969b58a2` and the [schema validator](../gym-core/src/gym/adapters/market_schema.py). Rehearse on isolated storage. No version bump, destructive pruning or production rewrite to bypass validation.
3. Prove equivalent reads across partition boundaries, timestamp precision, candle vintages and event uniqueness. Rehearse restoration and rollback. Validate one writer and restart recovery by feed using ownership locks and durable sequence gaps. The observed Python launcher and child alone do not prove duplicate collection.
4. Restore Wallex books, prints and candle refresh, Nobitex and permissible reference feeds independently. Verify fresh valid two-sided observations, no stale carry across reconnects and expected publication clocks. Preserve missing slots. A heartbeat or file timestamp alone fails.

### P0.2 — Protect research integrity

- Resolve the missing high-band regression in [horizon_study.py](../gym-core/scripts/horizon_study.py) with an explicit historical diagnostic mode or a versioned report contract. Preserve old outputs. Rerun horizon, campaign and sweep tests, then the forward evidence suite. Prior results were 17/18 and 45/45 respectively. Verify the actual scheduled code and fee registrations before trusting journals.
- Inventory all research periods and families as explored, reserved, contaminated or unopened. Preserve the funding experiment through February 8, 2027 pending complete monthly files and the breadth experiment until after May 19, 2027. Do not consume them for model selection. The funding crowding screen failed before holdout scoring. The confirmation variant consumed its daily trend evaluation.
- Give every run a frozen identity over code, model, input selection, policy, costs and timestamps. Mutating a later candle, fee tier or symbol mapping must leave earlier decisions unchanged. Record newly explored variants prospectively without rewriting the existing trial log.

### P0.3 and P1.1 — Build a common market record

- Key by venue, product, economic claim, native symbol, scale, settlement, quote and validity interval. Preserve raw and normalized prices and quantities. Date lot size, tick, minimums, account tier, fee currency, transfers, session state and directional availability. Do not equate copper miners with copper, an oil fund with crude or a local equity claim with direct shares.
- Fix the [Nobitex parser](../gym-core/src/gym/adapters/nobitex.py#L226) before enabling depth-specific streams. Strip validated depth and interval separately. Standard and optional channels must yield identical symbols and price units on the same payload. Reject malformed suffixes. Test raw IRT rials divided by ten for books and stats, observed toman candles without a second conversion, USDT unchanged, gold grams versus ounces, and scaled token quantities.
- Preserve exchange event, publication, receipt and first usable time. Store clock uncertainty, source sequence and reconnect epoch. Measure drift independently. Do not infer latency from HTTP Date alone. Use a backward as-of join with predeclared age and skew rules. Block causal lead/lag claims where the event clock remains unproved.
- Use [Nobitex capture](../gym-core/src/gym/services/nobitex_capture.py), [Wallex public feeds](../gym-core/src/gym/adapters/wallex_public_feeds.py) and the [recorder](../gym-core/scripts/record_multi_venue_quotes.py) with explicit ownership per stream. Snapshot via REST, observe change-driven books and prints, resnapshot after gaps. Start with BTC, ETH, XAUT, PAXG and USDT/local, then the three funds. Collect equity and box metadata and sampled books under a byte budget. Maintain periodic broad coverage including rejected and delisted assets. Respect channel and rate limits.
- Backfill permitted hourly and daily bars with pagination, checksums, timezone, split adjustments, missing and zero-volume flags. Keep the original label and actual completed interval. Nobitex daily labels appeared at 20:30 UTC and four-hour labels at a 30-minute UTC offset. Rebuild matched windows from sufficiently fine observations or declare unaligned. Preserve source rights and restrictions. Backfill reference ETFs, gold, futures funding and open interest only where publication times and provenance can be established.
- Publish scheduled counts, fresh pairs, both-side coverage, gap duration, traded hours, source conflicts and effective independent episodes by day, session and venue. The 365-day Nobitex sample contained 365 positive-volume days for each gold token, 52 for silver and 51 for copper miners. Missing history stays missing. Multi-year proxy research and short executable replay receive distinct labels.

### P1.2 — One account and credible execution

Build on the [PAPER account guide](paper-accounts.md), [execution simulator](../gym-core/src/gym/domain/passive_execution.py) and [schedule](../gym-core/src/gym/domain/execution_schedule.py).

1. Maintain separate settled, reserved, pending and inaccessible inventories per venue and currency. Record fees in the charged asset, partial fills, collateral, accrued liabilities, realized cash flows and terminal liquidation in decimal units. Reconcile opening balances plus flows and P&L to closing equity. Duplicates, retries and restarts must not change balances. Prohibit free transfers, collateral reuse and spending expected proceeds.
2. Price both direct USDT and local routes from identical starting inventory. For local currency per USDT multiply by bid when selling USDT and divide by ask when buying it back. Charge only actual conversion legs. Show local purchasing power, stablecoin impairment and stranded balances separately.
3. Compare 100, 250 and 500 child sizes and 1,000–2,000 parent schedules. Walk observed depth once, round conservatively and wait for evidence of replenishment. Model delay, cancellation, adverse selection, failed exits and unfilled opportunity cost. A walk already includes spread. Compare immediate execution, bounded waiting, participation and abstention. Preserve ambiguous passive fill and no-fill paths through subsequent trades and unwind.
4. Use dated actual terms where available, published base fees otherwise as scenarios. Verify maker qualification. Treat discounts, zero-fee BTC legs and pools separately. Stress higher fees, twice the delay, half the depth and 1%, 5%, 10% participation. A 500 side at 10% needs 5,000 daily quote turnover. Only 63 of 244 two-sided open Nobitex USDT markets cleared that snapshot screen.
5. Produce per-side fill fraction, median and p90 shortfall, time to exit, unfilled residual, maximum feasible size and break-even friction conditional on the signal. Report scheduled and conditional denominators. In 133 matched historical XAUT observations Nobitex was cheaper 99 times, while Wallex had more recorded opportunities. Compare venue-only and prefunded split accounts with identical total capital. No retrospective best-route selection.

**Pass** when all orders trace to available books, rules and funds, no depth or cash is double spent, unavailable valuations remain explicit and simulated transactions reconcile to the smallest applicable unit. Otherwise block the affected route.

### P1.3 — Investment benchmarks before forecasting

Run idle USDT, BTC and gold buy-and-hold, an eligible equal-weight basket, a risk-budgeted basket and a simple lower-exposure alternative. Preserve the historical six-asset proxy study separately. Reproduce its inverse 60-day volatility, 15% annual volatility target, monthly schedule and five-percentage-point drift band before changing one feature at a time. Lock fallback rules in advance. Missing buys remain in cash, unavailable sales remain in inventory. Compare scheduled versus bounded asynchronous rebalancing and the value of doing nothing.

Report starting and terminal net wealth, forced unwind and recovery scenarios, annualized net dollars where justified, time invested, turnover, peak drawdown, tail loss and concentration. Use identical dates and routes. Set acceptable losses and minimum annual benefit after maintenance before scoring. No default 60–80% core. Assess pools and NXFIX separately as credit and liquidity exposures with currency risk. An unavailable or unsuitable core leaves cash as a valid outcome.

### P2 — Two margin contracts, one accounting interface

**Wallex.** Trace [public terms](../gym-core/src/gym/adapters/wallex_margin.py), [credit-ratio replay](../gym-core/src/gym/domain/margin.py) and [portfolio integration](../gym-core/src/gym/services/portfolio_margin.py). Preserve historical Wallex semantics. Verify coefficient grid, collateral, actual exposure, liability asset, liquidation margin, financing, settlement and maximum age against dated terms and independently worked examples. Never equate the raw coefficient with economic leverage without proof. A 30-day strategy cannot assume indefinite renewal of a 21-day contract.

**Nobitex.** Introduce a separate term adapter behind the same replay interface. Store side enablement, permitted leverage steps, maintenance and liquidation rules, collateral, pool state, remaining delegation by side and leverage, fee tiers, renewal clock, expiry and settlement. Buy capacity uses quote units and sell capacity base units. Public position rates of 5 bp and 3 bp for USDT/IRT are scenario inputs. Account rates may differ. The [margin documentation](https://apidocs.nobitex.ir/margin_trade/مشاهده-بازارهای-معاملات-تعهدی) allows user-dependent limits. Unknown terms cannot silently become zero financing or unlimited borrowing. Do not grant trade access to retrieve position data.

**Shared lifecycle.** Validate scope and reserve cash and delegation before admission. Recheck before each partial fill. Accrue fees on the correct liability and venue boundary. Revalue collateral and close-out equity on each relevant observation, including between slow decisions. Treat settlement, expiry, partial liquidation and residual debt explicitly. Distinguish venue trigger mark from actual executable close. Never allow the portfolio to rely on stop execution at a skipped price.

| Required fixture | Acceptance condition |
|---|---|
| Flat price, long and short across a renewal | Net loss equals all applicable fees, financing and execution costs on the right units |
| Partial fill, cancel, restart and duplicate event | Filled liability survives once, unused reserves release exactly once |
| Missing terms, pool disabled or delegation exhausted | Block new exposure and retain existing liabilities and exit handling |
| Adverse gap, thin book, stop and liquidation in same bar | Use observed ordering or adverse branches, record residual debt and uncertainty |
| Cross-venue hedge with one failed leg | Charge actual naked exposure and unwind costs, no shared collateral credit |
| Fee tier, margin grid or eligibility changes mid-position | Apply documented vintage rules and preserve prior decisions |
| Attempt above 2×, rounded child above 500 or multiple simultaneous parents | Reject or resize before fill, then recompute all caps including pending orders |

Require independent golden examples per venue, side and leverage, plus property tests for conservation, nonnegative free reserves and deterministic restarts. Where authoritative terms are unavailable publish sensitivity ranges only. No qualified margin ranking until these gates pass.

### P3 — Experiments in priority order

Freeze a hypothesis card before each study. Include mechanism, universe, dates, known-at fields, policy, training and refit calendar, comparison, primary outcome, costs, power, stress veto, stopping rule and trial count.

| ID | Test | Control and reason to stop |
|---|---|---|
| E1 | Gold and simple diversified core, including smaller and staggered rebalances | Cash, equal risk and no rebalance. Stop if returns require missing instruments or fictitious sales. |
| E2 | XAUT local discount capture and PAXG cross-check | Same-session, volatility and liquidity controls. Measure future local liquidation bid against current ask. Reject convergence driven by a falling reference. |
| E3 | Slow downside and breadth risk management | Compare with constant lower exposure and volatility targeting. Include missed rebounds and re-entry. Keep reserved breadth evidence sealed. |
| E4 | Spot versus margin on common BTC, ETH and XAUT opportunities | Compare spot long/flat, margin long at matched exposure, short hedge and long/short at ≤1× gross. Isolate financing, hedge basis and avoided drawdown. |
| E5 | Rank liquid assets by funding, change in open interest and volatility | Compare against trend, beta, size and liquidity controls. Use only historically eligible assets. Stop if incremental value depends on unavailable shorts or previously seen labels. |
| E6 | Wallex commodity margin and local fund discounts | Compare smaller spot orders on both venues. Stop if spread, rollover, unavailable exits or wrong reference explain the effect. |
| E7 | Genuine lead/lag and execution timing | Require clock-qualified overlapping feeds. Reverse leader direction, impose realistic delays and remove reconnections. Reject feed-order effects. |
| E8 | Conditional leverage sensitivity | Run surviving rules unchanged at 1×, 1.5× and 2× where permitted. Compare equal-risk alternatives and tail losses. Reject gains explained solely by scaling exposure. |

Keep issuer, NAV multiplier, corporate actions, tracking error, USDT basis and underlying trading hours explicit. A closed-market reference is an uncertain estimate. Never assume a transfer or simultaneous hedge. The prior 1.5% discount idea faces indicative Wallex fund costs around 1.64–2.02% at 500 before additional uncertainty.

**Statistical release criteria**

- Estimate independent episode count and minimum detectable effect before training. Use chronological expanding or rolling outer folds, fit all transforms inside training, purge overlapping outcomes and respect model availability. Preserve one evolving account across evaluation folds. Use embargoed combinatorial splits as sensitivity checks.
- Track every attempted venue, threshold, strategy, cost choice and model. Keep a separate genuinely untouched confirmation period. Never represent an already examined interval as fresh. Repeat selection within mechanism-preserving null tests or evaluate a frozen winner independently. Resample synchronized time blocks and adjust for multiple comparisons and repeated looks.
- Retain the existing checkpoint conditions including 500 path-preserving placebos, p below 0.05, PBO below 0.50, DSR at least 0.95 and causal perturbation. Require the actual trial census and dispersion. The [checker](../gym-core/scripts/instant_gate_check.py#L670) explicitly labels its output exploratory. Do not extend its 21-trial assumption to the new search.
- For return-seeking portfolios require net improvement over cash and the executable baseline with a selection-aware lower confidence bound above the predeclared economic hurdle. Evaluate hedges by downside improvement with bounded return sacrifice. Test losing regimes, best contributor removed, worse fees, reduced depth, delayed execution, venue outage and stablecoin impairment.
- If the upper plausible benefit is below the hurdle, retire that version. If uncertainty crosses it, record insufficient evidence and the additional independent observations needed. Passing advances to PAPER evaluation only. Never convert a negative local result to a positive global result by changing fee assumptions.

### P4 — Conditional forecasting and construction

For the [daily 14-day volatility alert comparison](../evidence/h2a-studies/sequence-review.md), keep persistence, range EWMA and penalized logistic regression as controls. Use one small GRU for recurrent research. Test the causal CNN-GRU with a frozen logistic offset for probability ranking. Retain LSTM for timing and paired comparisons. Require separate venue and horizon evidence before adopting a stack or connecting any forecast to sizing.

Start with fixed controls and ridge in horizon-consistent return units. Compare one boosted-tree challenger, then a compact causal sequence model only for a documented temporal hypothesis with enough independent episodes. Score calibration, coverage and drift alongside net returns. Reuse [market models](../gym-core/docs/market-models.md). A low rank correlation alone cannot reject a valuable risk overlay.

Use the [convex optimizer](../gym-core/src/gym/domain/convex_optimizer.py) for supported constraints and retain an independent post-rounding verifier. Verify signed-position support before any short allocation. Add separate venue cash, collateral, issuer, underlying, leverage, turnover, liquidity and exit constraints. Model linear costs plus calibrated impact and financing. Check actual discrete orders through the ledger. Solver failure defaults to no increase and a separately tested risk-reduction path.

Run simple signal/simple allocator, new signal/simple allocator, simple signal/new allocator and both together. Report each increment and interaction at equal capital, dates and risk. The earlier [capacity study](../evidence/studies/portfolio-execution/REPORT.md#L74) reversed from improvement at 1,000 to +2.03% versus −5.58% at 10,000. Require evidence at intended size. Defer RL for both execution and allocation until credible savings on eligible turnover exceed engineering cost and logged decisions support counterfactual evaluation.

### P5–P6 — Autonomous PAPER, then independent review

1. Freeze a cohort containing data contracts, model, code digest, fees, risk rules, decisions and comparator. Run the same decision path for replay and scheduled PAPER. Journal inputs, reasons for abstention, order intentions, reservations, fills, valuation quality and state transitions. No order transport in the research process.
2. On restart recover from durable events, reconcile balances, pending orders and debt, and block increases on disagreement. Exercise duplicate delivery, torn writes, clock rollback, stale marks, market halt, host sleep, storage exhaustion, drawdown stop and unavailable exits. Confirm manual STOP and disarmed startup. A missing open-order client ID alone cannot establish failed submission.
3. Track expected versus observed slots, data age, decisions, independent events, fill bounds, predicted versus observed book movement, rejected orders, residual debt and operational incidents. Require zero unexplained ledger differences, zero unauthorized actions, identical deterministic replay and explicit disposition of every missed slot. Paper cannot establish actual queue priority, personal fees or realized market impact.
4. Review operational health daily and evidence completeness weekly. Never retune a running cohort. Use prespecified statistical looks. Elapsed weeks alone confer no qualification. Publish an evidence packet for each venue and product, including failed and inconclusive arms.
5. On February 8 apply [G1–G4](2027-02-08-checkpoint-protocol.md) exactly as frozen. Missing conditions pause funded work. Even success allows only the specified installed-host qualification stage. Any new venue, margin authority, custody adapter, signed build or funded loss budget needs separate assessment and explicit authorization. There is no automatic 500 live probe.

## 3. First implementation handoff

The first reviewable change should contain the storage compatibility diagnosis, fixture and restore test, plus a verified capacity budget. In parallel prepare the clock regression and frozen-period inventory. Next land normalization and public-feed fixtures, then the coverage report. The first financial deliverable is a matched BTC/ETH/XAUT report at 10,000 with cash, holdings, rejected slots and actual cost assumptions for both exchanges. Add margin results only as each contract qualifies.

Keep UI expansion, new custody transports, broad deep-learning sweeps and RL outside this sequence. Reprioritize against the first failed gate. A valid final report may recommend no deployment.
