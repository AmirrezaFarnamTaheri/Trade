# Instant Checkpoint Engineering Replay

**Evaluated (UTC):** `2026-12-04T10:27:08.165559+00:00` · **Mode:** Strictly Causal Next-Bar Open + Real Order-Book Adversarial Replay · **Executor:** `DISARMED` (`$0` funded budget).

## Gate Summary

| Gate | Instant Counterpart | Status | Key Evidence |
| --- | --- | --- | --- |
| **G1-Instant** | Live `/api/health` + L2 depth5 + Nobitex recorder | **FAIL** | `connected=False`, `40` mkts / `2` shards, `lag=5862.7s`, `depth5=26688750`, `nobitex=105382` |
| **G2-Instant** | Independent performance evidence | **NOT_MET** | Registered historical window is classified `BEAR_STRESS_REPLAY_SEEN`. Engineering checks passed=`False`. |
| **G3-Instant** | Safety/authority boundaries & `DISARMED` invariant | **UNKNOWN** | No fresh typed G3 safety-suite receipt provided (never assumed PASS) |
| **G4** | Explicit owner sign-off | **OPEN** | Never auto-armed |

## Candidate A — Dual Check (Causal Next-Bar Hourly + Tick-Level Order-Book Adversarial)

### A1. 22-Month Causal Next-Bar Open Hourly Replay (Fees & Spread Deducted Inside Sharpe/DSR)

- **Aligned Hours:** `0` · **Dev Trades:** `None` · **Holdout Trades:** `None` · **Holdout Placebo p:** `None`
- **Declared Sample:** dev `None`..`None` (`None` days), holdout `None`..`None` (`None` days)
- **Interval attribution (H1):** trade/day reconciliation residual `None bps` (returns are charged to the position that owned each open-to-open interval)
- **Dev (`<= 2025-11-23`):** Wallex Net `None bps`, Ann. Sharpe `None`, DSR `None`
- **Seen stress window (2025-11-24 through 2026-11-23):** Wallex Net `None bps`, Nobitex `-30%` Net `None bps`, Ann. Sharpe `None`, DSR `None`

### A2. Real Order-Book + Trades Replay (`duplicate_print_mode='adversarial_lower_bound'`, `post_only=True`)

- **Lookback:** `72h` · **Signals:** `0` · **Filled Entries:** `0` · **5m Markout Cov.:** `0.0`
- **Net Proceeds After Compulsory Unwind (USDT):** **`0.0`** · **Order-Book Pass:** **`False`**

## Candidate B — 4-Year Convex L1 Allocation (365-Day Seen Stress Window + Purged CPCV/PBO)
