# Research workspace

The Research page and `gymctl research` share
[`research_actions.py`](../src/gym/services/research_actions.py). Its action registry
and handlers own the exact request schemas. This page explains the workflows and
their evidence boundaries; [capabilities](capabilities.md) records supported scope.

## Common request contract

Use `gymctl --data DATA research ACTION INPUT.json` for object inputs. The browser
uses token-protected `POST /api/research/action` with exactly
`{"action": ACTION, "value": INPUT}`. Live/demo stores remain separate; `live`
means recorded feed data. Research actions grant paper authority only.

Amounts are exact decimal strings and times have zones; end bounds are exclusive.
Duplicate/nonfinite JSON is rejected. Object input is at most 64 KiB, delivered
JSON at most 2 MiB. Per-action read, time and work limits apply independently.
Actions use the actual clock and reject `--at` overrides.

## Persistent account workspace

The **Persistent paper accounts** panel in Research → Workbench reads selected
canonical accounts from the configured research root. Enter the declared owner,
mandate and one to eight account IDs. The panel verifies account ancestry and
financial snapshots, then shows exact balances by asset and balance class,
unfinished decisions, current treasury state, open lots, the last five account
revisions and the latest dated treasury assessment. Its detail disclosure retains
the exact state, report and financial journal references.

Available amounts, reserves, in-transit cash and unsettled balances remain
separate. The view does not add different assets into a portfolio value without
fresh marks. An assessment from another account revision or an expired declared
time window is labeled historical. A failed refresh or changed account selection
clears the old result. English/Persian switching preserves the entered account
selection and any in-flight request identity.

The same bounded service is available as `paper-workspace` in the advanced console,
the token-protected research API and the research CLI:

```text
gymctl --data DATA research paper-workspace workspace.json --demo
```

For that command, initialize the accounts under `DATA/demo`. Without `--demo`,
the configured root is `DATA/live`; this namespace still provides PAPER accounts.
The strict request contains `owner_id`, `mandate_id`, `account_ids` and
`history_limit` (1..25). The view returns one coherent journal snapshot and appends
no account or assessment events. Owner/mandate matching checks declared scope;
it does not authenticate ownership.

## Paper premium, lag, TWAP and future comparison

| Action | Purpose |
| --- | --- |
| `premium-research` | Align BTCTMN, BTCUSDT and USDTTMN quotes strictly before closed-bar cutoffs; retain missing/stale/skew exclusions and hypothetical three-leg costs. |
| `lead-lag-research` | Pair the leader's preceding adjacent return with the follower's next return; retain insufficient overlap and zero variance. |
| `twap-preview` | Attempt fixed-time slices at the first eligible received quote, bounded by displayed size, funds and market minimums; expire residuals. |
| `prospective-register` | Freeze two to four configurations, costs, cash, engine and a future disjoint window. |
| `prospective-status` | Inspect the returned 64-character ID without consuming it. |
| `prospective-evaluate` | Consume that ID once, after its window ends, including failed attempts. |

Use the guided frozen-comparison form for common registrations or the advanced
JSON workbench for the full schema. After uncertain delivery, inspect the saved ID
before another mutation. A completed calculation does not establish transferability,
settlement, real fills, independent evaluation custody or prospective profitability.

The guided prospective form freezes a one-line hypothesis and minimum net uplift in bps against the same quote-cash position. A completed comparison reports whether each candidate met that modeled threshold only if its terminal valuation is current. Earlier registrations without a threshold keep their original report format.

### Offline factor diagnostics

Run `gymctl research factor-ic-lab packet.json`. The packet has a `seed` and an `observations` array. Each row supplies `at` and `label_end` as ISO timestamps, with symbol-keyed numeric `factors` and `forward_returns`. The command rejects unfinished labels, retains disjoint intervals in snapshot order, and reports the retained intervals and seeded shuffle result. The result does not register a trial.

## Compare a saved run with holding USDT

Open a saved run to see its net result next to holding USDT over the same window.
The bars share a zero line. Runs quoted in another currency use the saved USDT
conversion for both values. If either value is missing, no bars appear. Open
**All comparisons and exchange rates** for the other benchmarks and any saved
conversion details.

## Paper-run sizing estimate

The Runs page reports a simple Kelly estimate from average gains and losses in
quote currency. Break-even closes count in the displayed win rate, but not in
this estimate. The estimate needs at least 20 closes with a gain or loss and at
least one of each. Older reports without the sample count do not show it. This
statistic does not set order size or replace the fractional-sizing diagnostic.

## Entry risk and fractional sizing

`entry_risk_bps` is 0..200 and requires a positive `exit_stop_bps` when enabled.
Exact fees, precision, minimums, existing exposure and working reservations consume
the modeled stop budget. Cash floors and loss latches still apply. Gaps and
slippage can exceed it. `exit_venue_stop=1` uses received trade ticks to trigger a
paper market exit; waiting stops do not reserve inventory. See
[paper costs and stops](paper-costs-and-stops.md).

`fractional-sizing` takes a verified EVALUATED protocol ID, fraction, cap, seed,
simulation count and block length. It needs 30..500 closed non-overlapping positions,
current end valuation and an observed loss. Partial/recycled/open-position samples
remain unavailable. Moving blocks report sample percentiles; the positive
multiplier is at most one half and the hard cap one quarter. These are declared
diagnostic bounds, with the lower percentile used before multiplier/cap.

## Experiment scorecards and process ownership

`experiment-scorecard` reads a regular strategy-trial experiment and up to four
verified shadow sessions. Matching configuration, cash, resolution and costs are
required. Missing, failed, stale, unready and no-trade outcomes remain visible.
Overlays use recorded clocks and bounded display samples; full artifacts retain
all marks. A heatmap neither selects a winner nor corrects for searched trials.

`campaign-status` reports instrumented process owners. ALIVE requires a held OS
lock and heartbeat within 20 seconds; PID text alone proves nothing. Presence
does not establish strategy progress or feed health.

## Expanding walk-forward selection

`walk-forward` freezes 2..8 configurations, 1..5 expanding training/disjoint test
folds, a 1..100-bar purge and a later final cutoff. At most 32 train/test slots;
each window is at most 31 days/5,000 periods. Training maximizes current-valued
net quote, including negative winners. Selection commits before its test. The
final window is not read. Each fold starts flat; zero fills or unfinished warmup
leave the report INCOMPLETE. This remains historical exploratory selection.

## Execution assumption evidence

`execution-calibration` summarizes bounded public event-to-receipt delays. A
candidate needs 20 nonnegative observations, no clock disagreement and a fresh
receipt. DEMO, stale or mixed-market samples do not propose latency. Public timing
is a lower-bound proxy for authenticated execution and is never applied automatically.

## Selection and path robustness

`robustness` compares 2..8 matching native runs with common clocks, cash, costs and
inputs. CSCV uses contiguous equal partitions and mean interval return; reports
trimming, selection/median ties and both rank conventions. Gaps, indistinguishable
configurations and insufficient intervals remain unavailable. Stationary return
blocks and fixed FIFO P/L permutations have different assumptions; neither
generates new fills or independently validates the searched sample.

## Coverage and recovery

`coverage` retains missing/degraded/stale buckets and warmup, with 31-day,
1,440-bucket and 100,000-observation bounds. Missing buckets reset readiness;
late downloads do not rewrite historical knowledge.

`job-recover` requires the exact `job_id`, `expected_due`, RETRY/SKIP and reason.
Retry clears the deadline; skip advances one window and retains its failure.
`job-catch-up` processes at most ten eligible windows. An unavailable frozen
engine remains HYPOTHESIS_VERSION_UNAVAILABLE; restore that revision or register
a separate hypothesis. Clock regression aborts a live session and preserves its
last processed time and observed finish clock.

## Decision replay

`replay` pages a verified saved run by offset/limit (1..200). Version 8 and later
retain decision-time balances, bars and rules; older missing details stay unknown.
Later order outcomes are separate. The chart selects actual decision indexes by
mouse or keyboard, breaks continuity gaps and preserves exact textual values.

## Recorded-market screening

`market-screen` compares 1..20 explicit same-quote symbols, using momentum,
relative momentum, SMA distance, spread, top liquidity or unannualized volatility.
`market-breadth` counts advances/declines among supplied disjoint groups.
Both retain exclusions; a supplied universe/group is not a historical listing census.

## Target rebalance preview

`rebalance` accepts exact supplied cash/reservations/fees and 1..100 same-quote
positions. Sales exclude reserved quantities; buys share remaining cash, use asks
and round down. Unknown minimums block the leg. Purchases funded by modeled sales
remain conditional on settlement. Inputs do not authenticate holdings or prices.

## Experiments and robustness

`experiment-run` freezes hypothesis/configuration, chronological windows and
fee/latency/outage scenarios before reading markets; at most 32 attempted runs.
`experiment-list` and `experiment-status ID` read the append-only journal.
Failures and RESULT_PENDING survive crashes. Matched baselines share the native
cost model; final links require matching frozen inputs and do not consume a final
evaluation. `final-register`/`final-run` retain their separate consume-once rules.

## Execution-quality comparison

`execution-quality` compares a verified run with at most 500 supplied fills.
It retains unmatched references/nonfills and aggregates partial quantities,
VWAP, price/fee differences and first-fill latency. Fees keep their currency;
base fees get a disclosed quote-equivalent calculation. Missing observations
remain unknown, and supplied fills remain unauthenticated.

## Causality and prehistory diagnostics

`strategy-audit` independently truncates native replays to compare decision prefixes
and recorded features, excluding later outcomes. Different legitimate holdings
are not convergence errors. `return-bootstrap` resamples stationary blocks of
strictly chronological positive-equity returns, breaks gaps and reports its
finite-sample null fraction. Neither diagnostic corrects for selecting trials.

## Durable scheduled attempt ownership

The scheduler commits RUNNING plus a unique claim before replay and releases its
write lock during calculation. Publication and clock advance recheck the claim
inside one transaction. Unexpected failures leave RUNNING/UNKNOWN.
`job-interrupt` requires the exact due time, claim and reason; it fences publication,
but does not kill the process. Elapsed time never silently expires a claim.

## Aligned market returns and response bounds

`return-correlations` aligns exact adjacent return intervals for 2..8 same-quote
markets. Missing/gapped clocks, stale quotes, zero variance and insufficient
overlap remain explicit. Pairwise samples need not form a covariance matrix.
Oversized responses fail with HTTP 413, retaining the possible-commit warning;
delivery limits do not imply that a mutation was rolled back.

## Replay, registry and paper controls

`registry-page` freezes a sequence ceiling; reuse `through` and `next_after`.
`annotation-add/list` bind notes to run/output/decision identity and an idempotent
request ID. Notes never become economic evidence. `replay-checkpoint/resume`
reconstruct a verified prefix before continuing; changed source/data/rules fail.
`entry-lock-add/entry-locks` maintain expiring paper entry rules from verified
past fills/drawdown; exits and cancellation remain unrestricted.

## Observation and supplied-market extensions

Knowledge includes actual receipt, publication, revision and optional confirmation.
Components must sum exactly; unit conversions require matching explicit epochs and
units. `depth-audit` validates supplied sequenced snapshots/deltas, rejects gaps,
conflicting duplicates and crossed books, and requires a newer recovery snapshot.
Wallex's unsequenced snapshots are not relabeled as sequenced data. Market schema 3
retains immutable candle vintages for point-in-time reads.

## Shared local journal actions

`conversion-report`, `probe-stage`, `external-import`, `venue-fact-import`,
`evidence-report` and `evidence-decision` reuse `operator_actions.py`. Imported
facts remain supplied observations. These actions accept neither arbitrary
commands/paths nor provider completions or execution permission.

## Supervised calculation and recovery

Heavy calculations and scheduled ticks use fixed-entry disposable Python processes,
with a 120-second deadline and kill/reap before releasing the work lock. Browser
timeouts allow cleanup. HTTP 504, worker failures and validation failures retain
possible-commit, no-automatic-retry and actual termination evidence. Inspect saved
state first. These ordinary processes do not provide a security sandbox. The
retired MCP server and native AppContainer launcher are removed.

## Explicit public news retrieval

`news-fetch` accepts FED_PRESS and at most 20 items from the fixed official RSS
origin. Validated HTTPS has no redirects/proxy/credentials; XML, date and size
bounds apply. Immutable first receipt controls knowledge time. A feed receipt
does not authenticate interpretation or create a trading signal.

## Explicit paged account observations

The native helper maps explicit open/history pages (1..1000, size 1..100) to fixed
service GETs. `gymctl account` opts in; it does not infer complete account state,
absence or settlement. `order-page-import` validates/sanitizes a supplied page
without invoking the helper or authenticating the content. Imported sanitized fill
details are retained; later snapshots cannot replace known order terms or previously
reported fills, including across sparse observations. This is an observation
continuity check, not a proof of venue execution. Native source changes require
a reviewed matching protected installation before use.

### Compare recorded order and balance observations

Run `gymctl --data DATA research external-order-balance-check packet.json` with
`account_id`, `client_id`, `before_at`, `after_at`, `base_asset`, `quote_asset` and
`balance_basis`. Select two exact, unambiguous recorded observation times with
both the order detail and relevant asset balances present. Declare `VALUE_IS_TOTAL`
when value already includes locked funds, or `VALUE_PLUS_LOCKED` when the two
fields represent separate amounts. The report compares newly reported cumulative
fills against balance changes, including fees in other assets, and returns the
saved receipt hashes and per-asset residuals. Missing balance rows remain unknown.
For one interval containing multiple orders, replace `client_id`, `base_asset` and
`quote_asset` with an `orders` array of 1–64 distinct objects containing those three
fields. The report aggregates signed newly reported fills and fees before computing
residuals, preserving the before/after receipt hashes. Every selected order needs
both observations and complete incremental fill evidence. Otherwise all aggregate
residuals are withheld. `collection_complete=false` means the selected set is not a
certified inventory of all account activity. The legacy single-order input and
report remain supported. For a sequence of observations, supply `checkpoints`
instead of `before_at` and `after_at`, together with the explicit `orders` array.
Select 2–33 strictly increasing, exact, unambiguous observation times. The report
retains each adjacent interval and the end-to-end comparison, including hashes,
residuals and counts of incomplete and unexplained intervals. Opposing unexplained
changes cannot cancel into a clean series result. Missing evidence in any interval
remains incomplete even if the endpoints match. The checks use one read-only
journal snapshot, not an authenticated or necessarily complete account history.
This compares supplied arithmetic, not the fill execution interval, exclusive
cause, authenticated account history or settlement. It never posts cash or grants
funded authority. Read-only checks do not initialize or migrate the journal.

For a separate nontrade movement scenario, add `declared_movements` to the
checkpoint-series input (including a series of just two checkpoints). Each of
1–128 distinct declarations has exactly these fields:

```json
{
  "movement_id": "deposit-1",
  "asset": "USDT",
  "kind": "DEPOSIT",
  "amount": "10.00",
  "effective_at": "2026-10-31T15:01:00Z",
  "evidence_ref": "deposit-receipt-1"
}
```

Supported kinds are `DEPOSIT`, `WITHDRAWAL`, `TRANSFER_IN`, `TRANSFER_OUT`,
`FINANCING_CREDIT`, `FINANCING_DEBIT` and `NONTRADE_FEE`. Amounts are positive
plain decimal strings; the kind determines the sign. Use only nontrade fees
here: order fill fees are already included in the original comparison. An empty
`orders` array is allowed only with an explicit nonempty movement scenario and
means no orders were selected, not that no orders occurred. Effective times
belong to `(before, after]`, so a movement at an intermediate checkpoint is
allocated once, to the preceding interval. Use zoned ISO timestamps with at
most six fractional second digits.

The original report and every fill-only residual remain unchanged. The separate
`movement_scenario` reports declared movement deltas, adjusted residuals,
interval counts and original snapshot hashes. Missing order or balance evidence
still prevents a complete comparison; movements cannot hide interval failures
behind an end-to-end match. Movement references are declarations, not verified
receipts. A scenario match is arithmetic only: it is not proof of venue
settlement, authenticated origin, complete collection or available funds. No
new journal schema, mutation, credential or financial permission is introduced.

### Financial statement reconciliation

The existing `gymctl workbench statements` review accepts `CASH_FLOW_COMPONENTS`
with bindings `change`, `operating`, `investing`, `financing` and `fx`. All five
facts must be explicitly selected from the supported FASB 2025 profile, with the
same entity, dimensions, period and money unit. The exchange-rate effect must be
the total inclusive concept, not a continuing-operations-only substitute (see
[XBRL US cash-flow guidance](https://xbrl.us/data-rule/guid-cashflowspr/)). Missing
facts do not default to zero. A zero residual is arithmetic agreement, not a
full taxonomy, accounting-semantic or source-authenticity review.

Two additional explicitly selected duration checks share this contract:
`GROSS_PROFIT_BRIDGE` binds `revenue` (Revenues), `gross_profit` (GrossProfit) and
`cost_of_revenue` (CostOfRevenue); `PROFIT_ATTRIBUTION` binds `profit_loss`
(ProfitLoss), `owner_income` (NetIncomeLoss) and `noncontrolling_income`
(NetIncomeLossAttributableToNoncontrollingInterest). Both subtract the latter two
signed facts from the first; no missing values, custom tags or inferred signs.

### Bank residual-income valuation

The existing `gymctl workbench thesis` accepts the explicit
`valuation_model` value `BANK_RESIDUAL_INCOME`. Replace `cashflow_reference` with
`book_equity_reference` to a monetary CommonEquityBookValue instant. The share
count and book equity must use the same reporting instant; all three facts
(including common-equity holder rights) must declare the same claim ID and the
`banking` sector. Existing source rights, freshness and invalidation checks still
apply. In each scenario replace `growth_rates` with matched annual
`return_on_equity` and `payout_ratios` arrays of 1–30 plain decimal strings.
`discount_rate` is the positive cost of equity; `terminal_multiple` multiplies the
last year's residual income, not book equity. The model rolls book equity forward
by earnings less dividends, adds discounted residual income to opening book,
and divides by fixed shares. Negative earnings require zero proportional payout;
nonpositive projected book equity is unsupported. Clean surplus, sector, payout
legality, capital adequacy and terminal economics are not independently verified.
The existing annual holder-cash-flow model is unchanged when this option is absent.

### Reciprocal transfer comparison

The existing `gymctl workbench liquidity` input schema
`tradinggym-liquidity-ladder/2` optionally accepts `netting_sets`: 1–64 objects
with `netting_id`, two `transfer_ids`, `agreement_evidence_ref` and
`agreement_expires_at`. Each pair must be disjoint, reciprocal, same-owner and
same-denomination with identical departure and settlement instants. Declared
rights and active access must extend through settlement. The diagnostic reports
exact gross principal, each-direction offset, net direction and unchanged gross
fees. It does not modify baseline or conditional cash feasibility, establish
legal offset rights, post a net transfer or infer cross-journal finality.


### Multilateral clearing scenarios

The same `gymctl workbench liquidity` command accepts schema
`tradinggym-liquidity-ladder/3`, with the /2 fields and a required
`clearing_sets` array of one to 64 declared sets. Each set contains
`netting_id`, `clearing_venue_id`, `participant_nodes`, `transfer_ids`,
`agreement_evidence_ref`, `agreement_observed_at`, `agreement_known_at`
and `agreement_expires_at`. Each includes three to eight explicit
participants and three to 32 distinct existing transfer obligations. The
participants must match all obligation endpoints exactly. Transfers cannot
belong to two multilateral sets, and a set identity cannot duplicate a
movement identity. All transfers share the same declared owner, cash
denomination, departure and arrival instants; the agreement must be known
at the snapshot cutoff and the declared rights cover the entire window.

The existing gross baseline and earliest/latest scenarios are unchanged.
The new `multilateral_clearing` object independently compares conditional
earliest and latest settlement of the declared sets, other transfers, FX,
receivables and liabilities on the same event clock. Participant positions
are calculated in exact denomination quanta. Net principal is prefunded
alongside every participant's original gross outgoing fees. Reserved cash,
protected buffers and future clearing credits are not available to fund
departure. Active access must cover the entire settlement window. A
shortfall or unavailable participant rejects the whole set, with no
partial debit, fee or credit and no inferred gross fallback. Credits are
released only at the declared arrival time. Due liabilities retain
priority, and competing same-time outgoing movements are ordered by
stable identity. No gross obligation is executed twice within a scenario.

The report includes the gross and net principal, original fee obligations,
per-participant net debit/credit and exact shortfalls. Constituent
transfers are explicitly labeled `NETTED_IN_SCENARIO` or
`CLEARING_REJECTED`, rather than falsely reporting each gross transfer as
settled. `all_clearing_sets_settled` reports simulated group completion
separately from liability deadline feasibility. If the optional /2
bilateral comparison is also supplied, it remains a separate diagnostic.

These scenarios model same-owner multilateral cash netting; they do not
establish legal novation, authenticated clearing rights, counterparty
performance, external venue reconciliation or settlement finality. They
are read-only and do not post any financial ledger events or confer
funded authority. The earliest/latest cases are conditional rather than
guaranteed settlement bounds.


### Native enrolled multilateral clearing preview

The read-only `gymctl workbench paper-clearing-plan ROOT INPUT --peer-root PEER`
command accepts `tradinggym-paper-clearing-plan/1` with `schema`,
`request_id`, `clearing_id`, `clearing_venue_id`, `owner_id`,
`mandate_id`, `asset`, `as_of`, `expires_at`,
`max_fact_age_seconds`, `participants`, `obligations`, `agreement`
and the existing `portfolio_guard`. Participant rows bind the
`account_id`, `expected_account_revision`, `expected_state_id` and
the usual declared treasury access `facts`. The first participant is in
the primary journal. Obligation rows bind a distinct `transfer_id`,
`source_account_id`, `destination_account_id`, exact decimal
`amount` and `fee`. The agreement uses `evidence_ref`, `observed_at`,
`known_at`, and `expires_at`. Only a supported cash denomination may
be selected. Three to eight participants and three to 32 obligations
are supported; the guard covers every enrolled member, including
verification-only peers.

The preview loads the complete reciprocal enrolled group under the
existing read-only journal locks. It verifies exact predecessor states,
fresh active access and agreement clocks, settled native orders/FX/
treasury movements, supported cash scales and account history capacity.
The common clearing position calculation is shared with the dated
liquidity scenarios. Native net principal and gross fees are projected
through the existing double-entry posting machinery, preserving reserve
contracts and independent prefunding. All projected cash effects are
assessed together using the registered stressed portfolio policy.

No receipt is registered and no ledger posting occurs. The returned
risk result is a preview, not execution authority, a reservation or
proof of external settlement. A persistent writer still needs durable
obligation-identity consumption, atomic N-party publication, reciprocal
completion and recovery verification.

## Recorded backup/restore status

Protected-console backup/restore commands append sanitized local receipts for the
Backups page. They omit paths, passphrases and credentials, retain hashes and
report past operations only. A failed receipt after a successful operation reports
`status_recorded=false`; it does not imply rollback or justify repeating it.
Off-machine backup scheduling and second-machine restore were canceled by the owner.

### Daily spot trend replay

Run `gymctl research trend-replay packet.json` to compare a long-only paper account with holding the same initial quote cash at zero interest. Supply `symbol`, `quote_currency` (USDT or TMN), `cash`, `quantity_step`, `minimum_quote`, `fee_rate`, `band`, and `observations`. Use plain decimal strings for amounts, rates and prices. Each observation contains a zoned `at`, `bid` and `ask`. Supply 258–4096 consecutive daily observations. The first 256 are warmup.

The three equally weighted 16/64, 32/128 and 64/256 forecasts use a fixed scalar of ten and a cap of twenty. Sizing uses 36 daily returns ending before the signal day, a 15% annual volatility target and a 100% spot allocation cap. The cost gate assumes six round trips per year and a budget of 10% of target volatility. The following day's supplied quote sets modeled fill prices. A zero target requests exit down to the executable lot. Buy fees reduce base received. Sell fees reduce quote proceeds. Terminal inventory is marked to bid. The output assumes sufficient displayed liquidity for planned lots. It includes modeled fees, turnover, daily decisions and excess terminal quote value. The command consumes no registration slot.

### Verify a replay input window

Run `gymctl --data DATA research raw-replay-audit packet.json` with fields `symbol`, `from` and `to` (zoned ISO timestamps). The read-only verifier examines every stored trade and book top received in the half-open interval. It refuses windows over 10,000 rows per source. Split larger intervals at receipt timestamps. It reads closed segments from the store's raw directory and checks the archive digest, frame sequence and raw payload hash before comparing the normalized trade or each side of the published book. Separate bid and ask frames are supported. The process returns nonzero for unsupported legacy references, modified rows, empty windows or missing archives.

Schema 7 records both side references on newly published book tops. Schema 6 remains readable and its historical rows retain unknown side references. A successful result establishes correspondence for stored rows in the named window. Feed completeness, market rules, fee vintages, forward outcomes and venue execution require their own evidence.

### Persistent multilateral clearing and statement reconciliation

Use `gymctl workbench paper-clearing ROOT INPUT --peer-root PEER` with
the complete enrolled group, including verification-only journals.
The request schema is `tradinggym-paper-clearing/1`. Its operations are:

| Operation | Exact additional fields |
|---|---|
| `INITIATE` | `plan` (the complete existing clearing-plan request, including portfolio guard), `settlement_due_at` |
| `RECONCILE` | `owner_id`, `mandate_id`, `clearing_id`, `request_id`, `as_of`, `expires_at`, `statement`, `signature` |
| `MARK_OVERDUE` | `owner_id`, `mandate_id`, `clearing_id`, `request_id`, `as_of`, `expires_at` |
| `READ` | `owner_id`, `mandate_id`, `clearing_id` |

For a new initiation supply `--trusted-venue-key FILE` containing exactly
32 raw bytes of an Ed25519 public key obtained independently from the
intended evidence source. The key is pinned into the original clearing
identity, not supplied by a reconciliation statement. It cannot be
substituted during recovery. The initiation consumes the clearing ID and
all constituent obligation IDs in each selected journal. Reuse by another
clearing, new paired transfer or new ordinary treasury movement is refused.
A group has at most one unresolved clearing. The complete declared enrolled
membership, cash marks, access and agreement clocks are checked before
publication; the bounded future settlement deadline must be covered by
the declared agreement and participant access. Native risk assessment
includes pending custody, successful settlement, return and full write-off.

All debtor net principal is moved from available cash to clearing-specific
in-transit custody; gross fees are charged individually and never refunded
by a return. Creditors receive no spendable principal before matching
settlement evidence. Each local participant revision and reciprocal receipt
is published within the existing durable attached-journal transaction. All
original journals participate, including those without a monetary effect.
The receipts chain exact obligation, request and predecessor identities,
pinned key, actual native financial effects and resulting member anchors.
New account operations and policy registration refuse unresolved clearing
or inconsistent surviving counterparts.

A reconciliation statement uses `tradinggym-paper-clearing-statement/1`
and contains exactly `schema`, `statement_id`, `clearing_sha256` (the
original identity returned by initiation), `venue_id`, `asset`,
`observed_at`, `known_at`, `status`, and `positions`. Every position
contains `account_id`, `paid_quanta`, `received_quanta` and
`fee_quanta`, all amounts exact nonnegative denomination integers. The
64-byte signature is lowercase hexadecimal of Ed25519 over ASCII JSON,
sorted keys, compact separators, no NaN. A matching terminal statement
requires every participant and exact amounts. Its venue, denomination,
identity and chronological evidence must match the pinned original.
Statement IDs are consumed per declared venue and cannot be reused.

- `PENDING`: prefunded custody, no creditor principal released.
- `SUSPENSE`: a signed mismatch, matched partial distribution, or local
  overdue quarantine; outstanding debtor principal is non-spendable
  suspense and any recognized partial credits remain locked. Local overdue
  is not evidence of default.
- `DEFAULTED`: signed default observation after the settlement deadline,
  with outstanding suspense and discrepancies retained.
- `SETTLED`: matched signed settlement; exact net payer/receiver flows,
  original fees retained.
- `RETURNED`: matched signed return of all outstanding principal, no
  creditor credit, fees retained.
- `WRITTEN_OFF`: matched signed write-off only after recorded default;
  outstanding payer principal becomes write-off expense, no creditor credit.

Exact retries return the original historical receipt and state, without
reapplying money; `READ` verifies the latest receipt for the selected
clearing under coherent read-only journal locks. Recovery can resolve an
outstanding obligation after the admission agreement or risk mandate
expires, but must keep every original counterpart and current custody
state. It cannot create new obligations, change the pinned key or reopen
a terminal result. A surviving counterpart detects independently restored
or inconsistent peers; recovery refuses the operation rather than
manufacturing missing history. ### Cumulative distributions

The additional statement schema `tradinggym-paper-clearing-statement/2`
has the same signed envelope and positions with two extra integer fields:
`returned_quanta` and `written_off_quanta`. Its statement statuses are
`PARTIAL`, `DEFAULTED` and `RESOLVED`. Every position and original fee must
match the original group, all cumulative values must be nondecreasing
and bounded by the initial net principal, and total paid principal must
equal total received principal. Partial settlement and returns are
recorded in native unsettled clearing custody, with only residual debtor
principal in suspense; nothing becomes spendable before terminal
resolution. A matched `RESOLVED` statement must dispose of all payer
principal through the exact mixture of paid, returned and written-off
amounts. Write-offs still require a preceding recorded default. A
nonmatching signed observation preserves the last accepted cumulative
distribution and records discrepancies, rather than fabricating a
distribution or resetting existing balances. Once a cumulative
distribution is accepted, a version 1 statement cannot overwrite it.
Version 1 historical receipts and their original full-settlement semantics
remain supported. Existing reciprocal publication, recovery revision
capacity, frozen admission scenarios and historical native posting
verification apply to cumulative transitions. All intermediate credit
is locked and terminal outcomes have at least the cash wealth of the
already assessed full write-off.

### Independently retained receipt anchor

Retain the latest group's returned `receipt_sha256` independently of
all selected journals, in a trusted separately protected store. Supply
`--expected-clearing-head DIGEST` (API `expected_group_head`) on subsequent
reads or writes. It is compared with the current reciprocal group receipt
under the journal locks before any operation, including historical retries.
A mismatch refuses the entire operation. This detects a simultaneous
rollback past the retained checkpoint and acts as a compare-and-swap
guard against intervening reconciliation. The operator must independently
retain and advance the checkpoint after a successful operation; local
receipts cannot detect rollback of the checkpoint itself, and an omitted
anchor does not prove that simultaneous rollback never occurred.

### Signed statement retrieval

For a read-only `READ` packet, add
`--statement-endpoint https://YOUR-CONFIGURED-HOST/statements`. The endpoint
is independently configured, not selected by the financial instruction
or response. The generic adapter sends only an HTTPS GET with
`clearing_sha256` as a query parameter and expects exactly
`{"statement": ..., "signature": ...}`. It verifies TLS, disallows
redirects, embedded credentials and ambient proxies, limits responses
to 128 KiB and uses a 12-second timeout. The API accepts a separately
preconfigured authenticated aiohttp session restricted to read-only access;
the CLI uses an unauthenticated session. No venue write is implemented.

The service verifies the signed evidence against the previously pinned
origin, rechecks the reciprocal receipt after network I/O and emits the
candidate `RECONCILE` packet, predicted reconciliation and
`expected_group_head`. It performs no ledger publication. Submit the
candidate explicitly with the returned head as the compare-and-swap
guard before its expiry. Transport errors and invalid signatures do not
establish settlement, absence or default.

This is bounded local PAPER accounting and offline or read-only
network reconciliation against an independently supplied signing key.
It does not establish the real-world identity of that key owner,
independently confirm actual external settlement finality, guarantee
distributed atomicity, or confer funded authority. The generic feed
contract requires a configured compatible authoritative venue or gateway,
independent key provenance and real-source operational qualification.
No live venue credentials or authoritative external evidence are assumed.

### Native investment income and financial-intelligence extensions

The existing financial store accepts typed `investment-income/1` events
for explicitly declared equity dividends, ETF distributions, bond coupons,
DeFi rewards and tokenized distributions in PAPER/BACKTEST scopes. The
`IncomeTerms` contract specifies exact settled security quanta, security and
cash scales, a rational distribution rate per security unit, a processing
fee in cash quanta, record/known/due times and declared terms/rights references.
An `IncomeEvent` adds a phase, evidence reference and availability clock.
Use `investment_income_transaction(scope, event)` with the native store's
atomic commit. Accrual at the record date checks the journal's settled
holding, books gross yield and processing fees and locks the net claim.
Payment or write-off at/after the due date must match the earlier terms
and exact outstanding claim. Both terminal phases share one closure key.
The native ledger reserves the typed event namespace, rejects reused
entitlement evidence and verifies these rules during semantic replay.
Declared events do not prove external entitlement, tax treatment or venue
payment. Persistent enrolled accounts may accrue only through the existing
revision-bound `paper-financial-action` with an explicit `portfolio_guard`
and every enrolled journal supplied. The same locked membership, policy,
current-state, settled-account and exact native cash-effect checks used for
FX admission apply; unsettled income is not spendable. New guarded
admissions remain blocked while an income claim is outstanding. Payment or
write-off closes the original claim without a new admission guard, even
after the risk policy expires. The historical accrual retains its original
guard and enrollment proof. This is native income accounting, not complete
instrument admission, derivative, maturity/redemption, staking/unbonding
or persistent portfolio product execution support.

Financial-statement review optionally accepts up to 16 ratio specifications
with exact selected numerator/denominator bindings: LIABILITIES_TO_ASSETS,
CASH_TO_ASSETS, CASH_TO_LIABILITIES, LIABILITIES_TO_EQUITY, GROSS_MARGIN,
NET_MARGIN, OPERATING_CASH_FLOW_MARGIN, OPERATING_CASH_FLOW_TO_NET_INCOME,
OPERATING_CASH_FLOW_TO_CAPEX, CAPEX_TO_REVENUE. Liabilities-to-equity requires
consolidated total equity, including noncontrolling interests; cash-to-liabilities
is not a current ratio. FREE_CASH_FLOW_MARGIN uses three explicit bindings
(operating_cash_flow, capex, revenue). CAPEX is a nonnegative payment magnitude
in all three CAPEX diagnostics, with rounding intervals bounded below by zero.
Reported and normalized
values remain separate; exact rational results include original fact
locators and a rounding interval under the nearest-reported-unit assumption.
Different periods, currencies and concepts are rejected. A denominator
interval touching or below zero yields an explicit undefined result.
Ratios do not establish completeness, external source authenticity or
accounting approval.

Prospective comparison inference may preregister a
`benchmark_candidate_index` referencing one of its frozen candidates,
rather than using zero-return quote cash. Exact matched per-period returns
are differenced against that control before floating statistical evaluation.
The control is excluded from challenger diagnostics but the registered trial
budget remains retained. Return panels require the exact distinct attempt
census, finite feasible returns and complete matched decision intervals.
Single-challenger SPA is explicitly not applicable. These are prospective
evaluation diagnostics, not independent final evidence, ML/RL promotion or
funded authority.


### Read-only portfolio membership discovery

Before initial enrollment, run
`gymctl workbench paper-portfolio-discover ROOT REQUEST.json --peer-root PEER`
(repeat peer roots in the desired journal index order). The request contains
exactly `schema: tradinggym-paper-portfolio-discovery/1`, `owner_id` and
`mandate_id`. The command derives the complete declared owner/mandate
census within each supplied existing journal and selected store, verifies
canonical state history, previously recorded peers and reciprocal settlement
receipts, and returns the exact `journal_refs` and `members` state anchors
for an explicit subsequent enrollment request. It refuses empty supplied
journals, duplicate account identities, missing known peers and groups
exceeding eight accounts. Account status surfaces recovery and reconciliation
requirements; candidate discovery is not policy approval. A single member is
reported as insufficient for multi-account enrollment. No journal or account
is created and no registration or financial instruction is submitted.
Existing enrolled groups use `paper-portfolio-status` instead.

The result proves membership only within the supplied local journals and
their verified recorded relationships. It cannot discover unknown journal
paths, authenticate owners or verify complete external custody. Enrollment
still independently validates its state anchors, policy and settled accounts.


### Explicit, bounded enrollment expansion

The existing `paper-portfolio-enroll` command supports an explicitly
authorized PAPER membership expansion when its request additionally includes
`previous_enrollment_sha256`: the current reciprocal enrollment digest from
`paper-portfolio-status`. Provide every original journal and member with its
current state anchor, plus pre-existing matching accounts in one or more
previously unenrolled journals. The successor policy must cover exactly the
expanded membership, name the previous policy in `terms.supersedes`, and
advance its validity clock without preceding the original publication.
A successful expansion is one atomic reciprocal enrollment publication;
ordinary renewals retain fixed membership and the old enrollment remains
available for verification of historical guarded instructions.

The eight-account/eight-journal limit and all original state, custody, policy,
recorded-member and counterpart checks still apply. No account can be removed
or moved, and no new account is created in an already enrolled journal.
Groups with existing multilateral clearing or FX batch receipts whose
membership cannot be verified in the expanded journal set are refused,
including closed receipts; their historical records are never rewritten or
fabricated. A later, separately qualified receipt-migration protocol is
required for such groups. Expansion does not authenticate owners, marks or
external custody and does not authorize funded execution.


### Deadline-aware portfolio recovery review

`paper-portfolio-status` returns a read-only `recovery_schedule` with
`next_review_at` and deterministic, account-scoped review entries. Pending
FX and income claims are resolved against their verified originating native
financial actions, preserving the original state and request identities and
declared arrival or due time. At the inclusive due boundary a review changes
from `WAIT_UNTIL_DUE` to `REVIEW_DUE`; settled claims disappear. Group
clearing is represented once by its verified reciprocal receipt; suspense or
default requires immediate reconciliation review. Unclassified registered
work, pending orders, treasury movements and reconciliation breaks are never
deferred merely because another obligation has a future due time.

The clock-dependent review queue does not change the durable state checkpoint
when no journal state has changed. A caller may use the earliest review time
as a scheduling hint, but must refresh and revalidate the checkpoint before
acting. No statement, payment observation, settlement result, execution
permission, authenticated source or automated closure is synthesized.


### Documentary evidence reconciliation

The evidence service compares explicitly supplied, distinct declared source
IDs within one database snapshot and one frozen consumption clock. Rights
expiry and supersession are assessed at that common instant. A single
available source is labeled `SINGLE_DECLARED_SOURCE`, not cross-source
agreement. The result discloses the declared source count, selected document
hash count and whether a selected document is shared by multiple sources.
Numeric agreement uses a deterministic decimal representation after existing
unit-scale normalization. These checks do not authenticate the document
bytes, prove independence or grant execution authority; source and rights
verification remain separate outstanding requirements.

### Coordinated automatic FX gap sizing

Automatic `paper-fx-plan` gap sizing preserves each original full-gap
candidate and, when feasible accounts compete for a source or destination
gap, offers smaller exact native alternatives bounded by their shares of
both aggregate gaps. Shares count distinct competing accounts, not quote
alternatives. Generated request identities bind their original request and
sized quote, and the sizing audit identifies their origin. All candidates
still undergo the existing custody, finite quote, native posting, marked-loss
and portfolio-risk checks. Selection remains exact over the bounded offered
set, not a continuous global optimum. If expansion would exceed the existing
candidate or combination budget, original candidates remain available and
the sizing audit reports `CANDIDATE_BOUND`. Planning remains read-only;
execution still requires current group state anchors and atomic admission.
