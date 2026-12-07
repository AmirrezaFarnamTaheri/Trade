# C1 step 1 — one account per comparison arm

Plan line: `tradinggym-consolidation-and-profitability-plan.md:133` —
"Give each comparison arm its own account. Within each account every strategy shares cash and
inventory."

This note records what was true before the change, what changed, and every number that moved.
**Nothing moved: all four promoted arms produce bit-identical economics before and after.**

## 1. What was true before

Each arm already got its own *object*, but no arm had an *identity*, and nothing stopped two arms
from landing in one book.

- `_simulate_reference_arm` constructed a fresh ledger on every call
  (`promoted_portfolio.py:189-193` before this change; `:216-223` now). `run_promoted_reference_portfolio`
  calls it once per arm (`ref_band` :483, `ref_raw` :488, `slow_40` :493, `ref_v3_gated` :498, plus the
  optional challenger arms), so each arm's `cash` and `units` were distinct Python objects.
- The account itself carried no identity. `SelfFinancingLedger.__init__`
  (`domain/paper_ledger.py:26-44`) builds `cash`, `units`, `fills`, `total_fees_quote_equiv` and
  `cumulative_turnover_quote` and nothing else; `HistoricalPortfolioLedger`
  (`portfolio_engine.py:72`) added no name either. Measured directly: every arm's ledger reported
  `account_id = None` before the change (`getattr(ledger, "account_id", None)` is `None`).
- The journal-backed adapters keyed their account to a **module constant shared by every arm**, not
  to the arm: `reference_v2.py:67` `LedgerScope(BACKTEST, "wallex", "reference-spot-v2")` and
  `reference_audit.py:41` `LedgerScope(BACKTEST, "wallex", "reference-spot-audit")`. Two arms run
  into one journal store would have shared that account silently.
- `ledger_factory` was handed out unchecked wherever the seam is stitched
  (`promoted_portfolio.py` → `test_replay_forward_fill_parity.py:156-158`, `reference_v2.py:495`,
  `reference_audit.py:251`). A factory returning an already-open ledger would have put a second arm
  inside the first arm's cash and inventory with no error.

So: separation of arms existed, but as an accident of allocation, and the "within one account every
strategy shares cash and inventory" half of the sentence had no owner, no identity and no guard.

## 2. What changed

Two files, both inside the C1 write boundary. No economics, no output shape, no RNG, no ordering.

1. `gym/services/trading/portfolio_engine.py:72-85` — `HistoricalPortfolioLedger` now carries an
   account identity: class default `account_id = "REFERENCE_ACCOUNT_UNASSIGNED"` (:78) and
   `__init__(*args, account_id=None, **kwargs)` (:80-85) which sets `self.account_id` when an owner
   supplies one and rejects an empty or non-string identity. A ledger built directly (audits, unit
   tests, the parity harness) keeps the unassigned sentinel, so nothing silently claims an account.
2. `gym/services/trading/promoted_portfolio.py` —
   - `ACCOUNT_PREFIX = "reference-arm"` (:55) and `arm_account_id(arm_name)` (:58-62): the account
     identity is *derived from the arm name* (`reference-arm:<ARM_NAME>`), so a reader can name the
     account behind an arm's cash, inventory and NAV without a new field in the arm record.
   - `_claim_account(ledger, arm_name, account_id, starting_cash)` (:65-77): refuses an account whose
     identity belongs to another arm, and refuses an account that is already funded or has fills.
     That is the enforcement of "own account" — it fails loudly instead of sharing a book.
   - `_simulate_reference_arm` now derives `account_id` (:216), passes it to the ledger constructor
     (:217-222) and claims the account before any decision (:223).

Deliberately **not** changed, all outside this change's boundary and all still open:

- The arm record shape (`ending_nav`, `fills`, `fees_usdt`, …) is untouched — no `account_id` key was
  added, so CLI output, JSON snapshots and downstream comparisons keep their schema.
- `reference_v2.py:67` and `reference_audit.py:41` still use one fixed journal account constant per
  module. Each run opens its own journal file (`reference_audit.py:239-252`), so no cross-arm bleed
  is reachable there today, but the account key is still not per-arm.
- `domain/paper_ledger.py` still has no account identity; the identity lives on
  `HistoricalPortfolioLedger`, which is what the reference arms use.
- `evidence/tradinggym-returns/replay-results.json` pins `source_sha256` for both touched files
  (and four others) at checkout `58f0e02`. Those hashes now mismatch. That file is a historical
  snapshot, not a check; `reproduce-replay.py:28-32` only records hashes and its economics should be
  unchanged, but it needs `data/live/market.db` and was not re-run here.

## 3. Measured before / after

Fixture: a synthetic daily panel, 12 decisions, `BTCUSDT` opens
`100,110,90,120,80,130,95,105,85,115,100,100`, `ETHUSDT` opens `50,55,45,60,40,65,48,52,42,58,50,50`,
targets `0.5/0.3` → `0.2/0.5` → `0.6/0.2`, `SlowCorePolicy()` defaults, `starting_cash = 1000`.
Each arm was run through `_simulate_reference_arm` with a capturing `ledger_factory`, once before the
change and once after, on the same tree.

| Arm | ending NAV | ret % | ann Sharpe | max DD % | fills | fees USDT |
|---|---|---|---|---|---|---|
| `REFERENCE_SPOT_V1` (band on) | 948.75 | -5.13 | 1.413 | 27.21 | 8 | 2.97 |
| `PROMOTED_SLOW_S1_S5_COST_AWARE` | 948.75 | -5.13 | 1.413 | 27.21 | 8 | 2.97 |
| `SLOW_S1_S5_IMMEDIATE_CONTROL` | 982.41 | -1.76 | 1.668 | 26.73 | 20 | 3.35 |
| `SLOW_40PCT_PLUS_CASH_CONTROL` | 1011.0 | 1.1 | 0.969 | 11.4 | 9 | 1.46 |
| `DRAIN` (fee 0.05, no band) | 880.57 | -11.94 | 0.923 | 28.54 | 18 | 104.59 |

Every figure in that table is **identical before and after**. A full JSON diff of the before/after
runs shows exactly one kind of difference, the new identity, and no economic line:

```
-        "account_id": null                                   (before, every arm)
+        "account_id": "reference-arm:REFERENCE_SPOT_V1"       (after, per arm)
```

Full-precision ledger state, unchanged (`REFERENCE_SPOT_V1`, band on):

```
cash                    165.12459983106816658999200
units BTCUSDT           5.8597340608730073783152
units ETHUSDT           3.9529951997952827560704
total_fees_quote_equiv  2.97132813739765364084320
turnover_quote          1857.0800858735335255270
fills                   8
```

Isolation probe: arm `SOLE` run alone and arm `SOLE` re-run after a differently-configured arm
produced identical cash, units, fees and NAV both before and after — arms were isolated already; the
change makes that isolation *claimed and enforced* rather than incidental.

The out-of-boundary tests that pin replay numbers were run and did not move:
`tests/test_replay_forward_fill_parity.py`, `tests/test_paper_pilot_completion.py`,
`tests/test_causality_and_journal_invariants.py` — all pass, so no re-pinning is needed centrally.

## 4. What proves it

`gym-core/tests/test_reference_arm_accounts.py` (9 tests, no database, ~0.2 s):

| Requirement | Test |
|---|---|
| (a) arms have distinct account identities | `test_each_arm_owns_a_distinct_account`, `test_an_account_identity_is_only_claimed_by_its_own_arm`, `test_an_arm_refuses_an_account_another_arm_already_opened`, `test_an_arm_refuses_an_account_that_has_already_traded` |
| (b) a drain in one arm leaves the other arm's cash and holdings untouched | `test_a_drain_in_one_arm_leaves_the_other_arms_cash_and_holdings_untouched` |
| (c) two strategies in one account observe the same cash and inventory | `test_two_strategies_in_one_account_see_the_same_cash_and_inventory`, with `test_a_strategy_in_its_own_account_sees_a_different_book` as the control |
| (d) the single-arm replay economics are unchanged | `test_the_reference_arm_economics_are_unchanged_by_owning_an_account`, `test_the_reference_arm_ledger_state_is_unchanged` (pins the table above) |

How "shares within" is actually proven rather than asserted: `_ObservedAccount` (a
`HistoricalPortfolioLedger` subclass) records the `AccountHoldings` the planner is handed at every
decision and the state left after settlement. Strategy A decides days 0-5, strategy B decides days
6-11, both inside one arm's account. The test asserts that `opening[i]` equals `closing[i-1]` for
every day, that B's first decision is handed exactly A's last settled cash and inventory dict, and
that this state is *not* the opening cash. The control run gives B its own account and shows B then
starts from a whole 1000 with an empty book — so the sharing in the first run is what changed the
book B traded against, not an artefact of the harness.

"Own account" is proven the same way: four arms, four distinct `account_id`s derived from the arm
names, four distinct ledger objects, and a `ledger_factory` that hands one open account to a second
arm raises `ValueError` instead of merging books.

## 5. Verification run

```
python -m pytest tests/test_reference_arm_accounts.py                      -> 9 passed
python -m pytest tests/test_promoted_strategies.py tests/test_financial_engine.py
                 tests/test_single_engine_parity.py
                 tests/test_replay_forward_fill_parity.py
                 tests/test_paper_pilot_completion.py
                 tests/test_causality_and_journal_invariants.py           -> 64 passed
python -m pytest tests/test_architecture.py tests/test_import_boundaries.py
                 tests/test_portfolio.py tests/test_reference_ledger_audit.py
                 tests/test_reference_v2_reality.py tests/test_quant_v3_and_hardening.py
                 tests/test_leader_attribution_and_causal_execution.py
                 tests/test_ensemble_and_meta_gateway.py                  -> 48 passed, 1 failed
python -m ruff check (the three touched files)                           -> All checks passed
```

The single failure is `tests/test_architecture.py::test_runtime_distribution_has_four_direct_dependencies`,
which asserts `optional-dependencies == {"kernel"}` while `gym-core/pyproject.toml` now also declares
`market-history`. It is unrelated to these files and untouched by this change.
