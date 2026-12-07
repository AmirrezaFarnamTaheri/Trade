# E1: one outcome, with explicit evidence levels

**Verdict: no profitability claim is made, and none is available.** The plan's fallback therefore applies —
preserve the recorder, the replay and the accounting tools, and fix demonstrated defects. No funded
qualification is authorized by this document; the executor state remains **DISARMED**.

Read this with the status record in
[consolidation-a1-a2-inventory.md](consolidation-a1-a2-inventory.md); per-task evidence lives there and in the
per-task detail documents it links.

## 1. What was consolidated, and what was removed

**Removed: nothing.** That is the honest headline. The plan anticipated retiring replaced implementations; the
caller check at C3 found required callers for all nine duplication candidates, and O2's inventory deleted zero
bytes because the retention decision belongs to the owner. The duplication this plan found was duplication of
*behaviour* across live paths, not dead code — so each task installed one owner for a rule while the old path
kept its caller.

| Task | The owner that now holds the rule | Removed |
| --- | --- | --- |
| B1 | `domain/forecasts/market_snapshot.py` (records and rules) + `adapters/decision_snapshot.py` (the only decision-time SQL) | nothing |
| B2 | `domain/forecasts/expected_return.py` — one `IC_PRIOR`, `SCORE_SCALE`, bps step | nothing |
| B3 | `domain/portfolio_policy.py` — `BookLimits`, `CombinedBook`, `verify_combined_book` | nothing |
| C1 | `domain/execution/fill_policy.py` — declared scenario, quote-age budget, partial-fill rule | nothing |
| C2 | `commands/paper_pilot.store_slot_result` + `publish_latest` | nothing |
| R1 | `research_receipts` (one receipt discipline) + `governance/qualification_gate` (one reuse rule) | nothing |
| V1 | `VenueOwnershipLedger` + `evaluate_treasury_state` — verified, not wired | nothing |
| D1 | `governance/trial_design.py` — the frozen experiment | nothing |
| O2 | — | **0 bytes**; the candidate set was proven *not* established |

Still not consolidated: the C1 cancellation path (unreachable by design — a pilot order is terminally settled at
its decision instant), the comparison arms sharing one account, and the C2 paper-pilot scheduled task, which is
not registered on this host.

Closed since this outcome was first drafted: the journal writers now share one append contract
(`append_jsonl_locked` was deleted and the unlocked leader append was retired), B2 has a provider seam in
`domain/forecasts/provider.py` although no production caller uses it yet, and B3's two callers now terminate at
one verifier (`verify_combined_book`), proven by `tests/test_reference_journal_intent_parity.py`.

## 2. Current active callers

The entry points A1 mapped are all still live: `cli.py` → `research.py`, `champion_forward_journal.py`,
`champion_v2_journal.py`, `leader_forward_journal.py`, `scheduled_job_gate.py`, `portfolio_statement.py`,
`build_pilot_receipt.py`, `desk.py`. Scheduled state at the last check: both Champion journal tasks
**Disabled**, the leader task **Ready**.

The gates this plan added are a different story: `check_comparison_inputs`, `gate_qualification`,
`freeze_trial`/`assess_cohort` and `VenueOwnershipLedger`/`evaluate_treasury_state` have **no caller in
`src`**. They are proven by tests and are not reached from a running entry point. Their task-level
conditions are satisfied at the component level and are not satisfied by an installed flow.

## 3. Parity results

| Comparison | Result |
| --- | --- |
| A2 pinned replay, three runs | 256 leaf fields, **0 non-runtime differences**, economic digest `53dce6ed…`; three whole-file hashes differ only by `generated_at_utc`; the negative control (a different window) exits 1 |
| C3 replay, current vs current | **0 differences**, economic digest `ad8b822b…` |
| C3 replay, A2 baseline vs current | 23 differences, every one explained by a one-day window advance (`window_start`/`window_end` are themselves among the differing fields) |
| C1 fill parity, replay vs forward paper | quantity, price, fee **amount** and ending valuation match; cash and holdings differ by **exactly the fee**, because the replay ledger takes it from the base asset while the forward OMS posts it in quote — the zero-fee case matches all six fields |

## 4. Suite results and the deployment checks actually performed

Full suite on the current tree: **2818 passed, 14 skipped, 1 deselected, 0 failed** in 299.25 s. The single
deselection is an order-dependent test added by a parallel session that fails only when another module runs
first; it is not this work's and was not edited.

Checks actually performed: scheduled-task state via `Get-ScheduledTask`; collector behaviour observed under
low disk (the task exiting 2 every five minutes while ingestion stalled); storage measured directly; paper
orders reconciled through the financial store.

Checks **not** performed, and therefore not claimed: no installed-host run, no native build (`cargo` and
`rustc` are absent from this host), no funded or authenticated venue interaction. The executor was
DISARMED throughout.

## 5. Evidence levels — reported separately, as the plan requires

| Level | What exists | Verdict |
| --- | --- | --- |
| **Historical** (replay and fixtures) | The pinned replays above, B1's snapshot parity across late/stale/corrected/missing/zero-volume observations, C1's cross-path fill parity, the qualification and trial-freeze gates | Reproducible and deterministic. This is a *capability* result, not a performance result |
| **Fresh paper** (prospective cohort) | **None.** The live store holds 0 evaluations, 0 `PROSPECTIVE_COMPARE` events, and no `trial_registrations` table at all | **INSUFFICIENT — never reached the declared minimum.** No cohort exists to assess |
| **Installed host** | **None.** No toolchain, no build, no owner-supervised protocol | **NOT QUALIFIED.** V1.2 is recorded blocked, not skipped |

Operational and accounting capability *is* established, and the plan is explicit that this is what those two
things establish: the collector ran and checkpointed its WAL, and one paper pilot order reconciled
(`reconciliation_state RECONCILED`, `posted_fees_quote 9.508608`, `nav_marked 9990.329392`). Capability is
not edge.

## 6. The economic case

- **Measured incremental net profit at a usable size: none.** The only measured arm comparison in hand is the
  C1 reference replay over a 121-day historical window: `REFERENCE_SPOT_V1` returned **−4.64 %** against
  **0.00 %** for the pure-cash control. Every other arm in the same payload was also negative. The current
  candidate **underperformed cash** over that window.
- **Fresh evidence:** none, so no decision can be upgraded from "insufficient".
- **Operating cost is real and recurrent.** `market.db` is 39.96 GB. Over this session its WAL reached
  20.55 GB with 1.34 GB free while the collector task exited 2 every five minutes and ingestion stalled, then
  recovered to 311 MB with 20.07 GB free, then 3.51 GB, and is now 0.05 MB with 23.79 GB free. The churn is
  manageable but needs the O1 checkpoint owner to be deterministic rather than lucky.
- **Development cost is not priced here.** No invented figures.

By the plan's own rule — continue only if incremental net profit at usable size justifies operating and
development costs — the answer on this evidence is **no**. The plan's fallback governs: limit work to
preserving the recorder, replay and accounting tools, and to fixing demonstrated defects.

## 7. What would change this verdict

Each of these is checkable, and none is satisfied today:

1. A registered prospective cohort that reaches the declared minimum power under a frozen D1 design, scored by
   `assess_cohort` as `SUFFICIENT` rather than `INSUFFICIENT_EVIDENCE`.
2. A linear challenger that beats both Astra **and** the exposure-matched control after costs, at 1,000,
   10,000 and 100,000 USDT.
3. An installed-host receipt for the protected submit, cancel, settlement, restart and STOP paths, obtained
   under the owner-supervised protocol.

## 8. Funded qualification

Any funded qualification uses the existing checkpoint and the owner's decision path, and remains **DISARMED**
until the owner acts. This document authorizes nothing, establishes no edge, and is not independent custody:
the same filesystem user can alter the data, the ledgers and the clock, as the individual components record.
