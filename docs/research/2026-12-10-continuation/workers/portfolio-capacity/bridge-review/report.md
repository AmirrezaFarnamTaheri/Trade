# Independent allocation bridge capital review

## Decision

No new production defect or blocker was found in the declared allocation-to-canonical-paper mapping on the reviewed tree. The bridge preserves actual persistent capital, holds the declared treasury reserve, executes reductions with zero available quote cash, and retains exact historical results without rolling back a later account revision.

This finding applies to **policy allocation weights**, explicitly labeled `POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS`. It does not qualify strategy entry/exit signal continuity, persistent external orders, funded trading, or prospective benefit. The other independent reviewer covers target availability, source provenance and treasury identity. This review complements those checks with financial and account continuity witnesses.

## Reviewed source and ownership

The isolated review worktree was based on root integration commit `d904441a53ffb7634211f842dbd0a096b18a2fc3`, which already contains the versioned opening-portfolio and shared-capacity implementation and the root-owned response/runner integration. These author commits were then cherry-picked without conflict:

| Author commit | Review-worktree equivalent | Scope |
| --- | --- | --- |
| `ad117bff4547eb6dddf9e9c3b3b6f0cb3b9b71bf` | `f10cd31` | Canonical treasury hold |
| `4b3edc72846224742f29f35f2b993e30a52b5e7e` | `33e703e` | Explicit autonomous allocation bridge |
| `9502eed0e1cf64f72e6dc62a512029379c2e6f5f` | `9fdcaf069d839953bdee60c1455fc2ab4ac9d588` | Unfinished replay receipt-cutoff guard |

The tested source head is `9fdcaf069d839953bdee60c1455fc2ab4ac9d588`. This review changes only files in this evidence directory. It does not change author-owned source, root-owned integration files, dependency locks, coverage thresholds, complexity gates or remote branches.

## Validation

The centrally restored locked environment reported Python **3.12.16**. Explicit `PYTHONPATH` selected the isolated review worktree, and `TMPDIR` selected the shared test volume so the existing storage guard remained in force.

| Check | Observed result |
| --- | --- |
| Existing `gym-core/tests/test_autonomous_paper_bridge.py` | 11 passed in 10.32 seconds |
| New independent `test_bridge_capital_witnesses.py` | 7 passed in 13.79 seconds |
| Ruff on the independent witness file | All checks passed |

The counts are separate runs and do not claim a new full-package acceptance run. Root owns final integrated validation.

The seven independent cases are:

1. Native `/1` allocation, full supplied-book fill, nonempty canonical holdings and zero available quote cash.
2. The same account with the partial/late-fill scenario and independent per-fill fee ceilings.
3. Native `/2` allocation with a different native opening position, full canonical fill.
4. The same `/2` mapping with partial/late canonical fills.
5. A new decision rejects the old expected revision without appending an event; the next valid revision uses settled capital; retrying the original request still returns its original result while latest account state remains the new revision.
6. Missing evidence yields `ABSTAIN`, preserving the complete account projection, lot bases, financial snapshot and treasury hold.
7. Interruption immediately after a private inventory-sale fill commit leaves the authoritative account unchanged; the exact registered retry uses frozen evidence and promotes one result.

The `/2` cases check bridge compatibility with the shared-capacity schema and an explicit native opening position. They do not repeat or replace the earlier multi-account shared-capacity review.

## Independent accounting oracle

The fixture factories provide synthetic native research data and ordinary request structure. The accounting assertions do not call production fill-sizing, rounding, valuation or lot-accounting helpers. They use Python `Fraction`, supplied bid/ask values, initial balances, and each individual reported canonical fill to reconstruct:

- Available USDT and base-asset balances after every buy or sale.
- Cumulative quote principal: ceiling for buys, floor for sales.
- Each fill's fee ceiling in the explicitly mapped USDT fee asset.
- The remaining 300,000,000 USDT reserve quanta, separately from spendable cash.
- Opening and closing NAV from the same supplied marks, including protected cash in account NAV.
- Remaining BTC and ETH quantities, preserved ETH cost basis, and realized BTC P&L against removed canonical cost basis.

The selected fee rate creates a concrete one-quantum difference between one fill and two fills. The witness requires that difference; it does not merely check a report's claim of reconciliation.

## Concrete sale witness

The native research account starts with 1,000 USDT. The `/2` variant additionally declares 0.25 native BTC at a separate historical basis. The canonical account deliberately starts with different assets:

| Canonical opening asset | Amount | Treatment |
| --- | ---: | --- |
| USDT | 300 | Entirely held: 100 minimum buffer plus 200 liability |
| BTC | 10.12345678 | Declared canonical cost basis 756.123456 USDT |
| ETH | 0.33333333 | Declared canonical cost basis 12.345678 USDT |

The fresh supplied BTC book is 99.123456 / 100.123457; the ETH book is 49.123455 / 50.123457. The BTC execution fee is 0.00371, distinct from the native research fee assumption. The complete request and returned reports are retained in `capital-witness-receipts.json`.

At these marks, total canonical opening NAV is **1,325.07490798654855 USDT**. Allocation sizing uses **1,025.07490798654855 USDT**, excluding the 300 protected cash. The 0.4 BTC allocation therefore produces a sale of **6.00765938 BTC**, leaving **4.11579740 BTC**. ETH stays at **0.33333333** because there is no available cash for a buy in that decision. The planner explicitly reports `CASH_OR_RESERVE`; sale proceeds are not reused before settlement.

| Canonical sale result | One fill | Two partial fills |
| --- | ---: | ---: |
| BTC sold | 6.00765938 | 6.00765938 |
| Gross USDT principal | 595.499960 | 595.499960 |
| Fee USDT | 2.209305 | 2.209306 |
| Available USDT after settlement | 593.290655 | 593.290654 |
| Protected USDT | 300.000000 | 300.000000 |
| Total closing NAV at supplied marks | 1,319.86177007630158 | 1,319.86176907630158 |

Both native schema versions produce the same canonical accounting for these declared inputs. Native balances, fill quantities and native lot cost bases are not imported. The later valid decision can buy ETH using the actual settled sale cash. A stale expected revision cannot register a new decision or change the account.

## Failure and retry result

The injected failure occurs after `WorkflowOMS.fill` has committed the first partial sale inside the private replay. The authoritative account remains byte-for-byte equivalent at the public response level to its initialized state, including the complete financial snapshot metadata, reserve and lots. The account registry records `ACCOUNT_STATE`, `DECISION`, `FAILED_ATTEMPT`. Recovery adds exactly one `ACCOUNT_STATE` at revision 2, and an exact subsequent retry returns that state. A guard in the witness fails the run if recovery tries to refresh native decision evidence.

The new expected-revision witness then advances a separate account to revision 3. Retrieving the old request returns revision 2, while `read_paper_account` continues to return revision 3. Historical receipt retrieval therefore does not reset current holdings, cash or the treasury hold.

## Artifacts and reproduction

- `test_bridge_capital_witnesses.py`: seven executable independent cases.
- `pytest-capital-witnesses.txt`: final captured pytest output.
- `verification.json`: source pin, runtime, commands and file hashes.
- `capital-witness-receipts.json`: actual controlled-run requests, registered automation context, account revisions, complete public reports and financial snapshot metadata. The encoded SQLite snapshot bytes are intentionally omitted from this compact receipt export; the tests exercised canonical restoration from the stored snapshots.

The receipt file is 385,809 bytes with SHA-256 `4180c280cbda037a5741061b58bc3b50e40d7a34248dde43efa1bcb356ba1587`.

From the reviewed checkout:

```bash
TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp \
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade-bridge-review/gym-core/src:/workspace/scratch/ccc213fb78bf/Trade-bridge-review/gym-core \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
docs/research/2026-12-10-continuation/workers/portfolio-capacity/bridge-review/test_bridge_capital_witnesses.py
```

All data and opening declarations here are synthetic test inputs. These tests establish bounded software behavior, not empirical venue execution, authenticated account ownership, data rights, forecast quality, trading profitability, treasury-payment execution, or external order recovery. The explicit policy-allocation interpretation must remain visible in any user-facing description of the bridge.
