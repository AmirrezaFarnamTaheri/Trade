# Final actual-clock public CLI integration

## Observed result

The integrated public CLI successfully initialized a fresh canonical PAPER account, executed a new allocation-bridge decision, returned exact retry/readback results, preserved the advanced account on an initialization retry, and recorded a fresh read-only treasury reassessment. Its exact reassessment retry matched, and the canonical financial events and account readback remained unchanged.

The retained capture completed on **2026-12-10 at 03:58:39 Asia/Tehran**. All **10 subprocesses exited 0**: the fixed synthetic generator plus nine invocations of the actual installed `gymctl` entry script. No clock monkeypatch, historical-input retimestamping, external order or transfer was used. The dated native autonomous source database, its frozen artifact bytes and all native registry records remained unchanged.

This is actual execution of an explicitly synthetic scenario. The books, account opening, evidence and changed treasury facts are declared fixtures. It does not establish authentic venue prices, account ownership, data entitlement, strategy efficacy or funded authority.

## Exact source and runtime

| Identity | Value |
| --- | --- |
| Integrated runtime base | `21b64c7d9c103107937532878344675d3a3f78ce` |
| Fixed example source commit | `ed6065fe0edcac0880770e4e4146845719893cdb` |
| Isolated checkout used | `5a6302da871deed1729bc78e1d287152e5529db7` |
| Isolated checkout tree | `60ebb05db1ede1a445b8877b1dab31fc2b0434c2` |
| Python | 3.11.18, using the existing locked interpreter without environment changes |
| Bridge runtime manifest | `dff414a6ee03e35c7cdcc04eac3ee634c277c7438226eb92b2ddbb7d6fc3e07f` |
| Treasury runtime manifest | `8e37765b0282470702d840f595303720b226a701a38f3eec67185f329169374f` |

The checkout differs from the runtime base only in the documented example-helper fix. Runtime source and lockfiles were checked clean. The capture invoked the root Python interpreter with `PYTHONPATH` pointing explicitly at the isolated checkout, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONNOUSERSITE=1`, and the required workspace `TMPDIR`. It did not modify the root worktree or environment.

[runtime-manifests.json](runtime-manifests.json) contains the complete exact manifests stored in the committed bridge registration and treasury assessment. Their canonical hashes were checked against the returned reports. The fixed generator reported the same actual bridge manifest instead of claiming a hardcoded runtime commit. The executed capture script is retained and its byte hash is in [receipt.json](receipt.json). Scoped Ruff passed for that script.

## Public command sequence

[commands.json](commands.json) records every argument vector, working directory, start/end time, exit code, stderr, output hash and canonical JSON hash. The public calls use the actual `gymctl` script through the explicitly selected Python interpreter.

| Operation | Observation |
| --- | --- |
| Fixed generator | Created separate fresh synthetic evidence/books and preserved the original autonomous target clock. |
| `paper-account-init` | Created revision 1 in a different, fresh CLI account root. |
| `paper-account-bridge` | Executed a new canonical decision and committed revision 2 with two simulated buys. This was not only cached retrieval from the generator's separate account. |
| Identical bridge request | Returned exactly the committed revision-2 result. |
| `paper-account` | Verified and returned the same revision-2 account. |
| Identical initialization after continuation | Returned its original initialization receipt while preserving the latest account. |
| Account read after initialization retry | Still returned revision 2, with no reset or recapitalization. |
| `paper-treasury-reassess` | Recorded fresh changed obligations/buffer/access facts against actual revision 2. |
| Identical treasury request | Returned the same assessment receipt. |
| Account read after reassessment | Returned the unchanged revision-2 account. |

The bridge used source result `674b4fab9e6e72bc43c89a07f91847e99335eba0556b6a0f3d8196ef9dbe0def`, registration `eed9844a460e0dd40d292213ee589ed4e4e276b3a259bb725d394318de628d4a` and report hash `d055ef87f9cfadb040f13a6925f932879714677a9b41b1e700226f64cae0e8b2`. The selected target remained at **2026-11-30 00:31 UTC**, with exact hash `2ddb9d03e804c96818369e23031b57890f9948276f6832d07e06a9231b1b55e0` and 40% BTC / 40% ETH weights.

The request explicitly chose `POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS` and a 31-day maximum target age. The allocation is a declared portfolio-policy choice, not continuity with a strategy entry signal. The target will become ineligible for new decisions under that unchanged age bound. A later demonstration needs a separately dated source study; archived source timestamps must not be changed.

## Canonical account and changed-fact arithmetic

The CLI account declared **1,500 USDT plus 0.5 BTC with a 40-USDT basis**, with 300 USDT protected for the original buffer and liabilities. Historical native opening cash was 1,000 USDT and was not copied. Fresh synthetic BTC/ETH bid/ask books were 99/100 and 49/50, with a 0.001 quote-fee rate.

Full opening NAV at those supplied mids was 1,549.75 USDT. Allocation used **1,249.75 USDT of investable equity**, excluding protected quote cash. The new canonical buys were 4.52412060 BTC and 10.09898989 ETH. After fees, available quote was 241.681082 USDT and the protected reserve remained 300 USDT.

The fresh treasury scenario declared a **150-USDT minimum buffer**, one **650.000001-USDT liability** due one hour after its new cutoff, and **FROZEN access**. These were new synthetic scenario declarations created after the account result, with actual observation, knowledge and assessment clocks. No future clock override or wait was required.

| Quantity | Exact result in USDT |
| --- | ---: |
| Canonical available quote | 241.681082 |
| Protected canonical reserve | 300.000000 |
| Physical quote-cash backing | 541.681082 |
| Newly declared required reserve | 800.000001 |
| Physical cash-backing shortfall | 258.318919 |
| Additional reserve needed | 500.000001 |
| Currently accessible available cash under the declared freeze | 0.000000 |
| Additional-reservation accessibility gap | 500.000001 |

The assessment preserves factual cash despite the declared access freeze. It does not count BTC/ETH inventory as liability cash, release the protected reserve or claim payment. Its backing shortfall and accessibility gap are distinct. The required calculations were checked directly against integer quanta from the committed account balances.

Final canonical state ID: `8b77ef555e97abceba2a7bd135ecb228ad20f24ff47b56962fadbfc6a450309b`.

Final financial head: sequence **18**, SHA-256 `40c6c3f2f49b0c3c28cb082cb199454b3f08c277ee720e40db7f275b5d9d2f6e`.

Financial snapshot SHA-256: `6a4ea6580c0f55e24e73217543e5d506a9ee8cec6311a50b1acb505fe00d5743`.

The complete encoded canonical financial-event rows had the same hash before and after reassessment: `25b0b61fac2b57c173aa71b31425d7f2f3e1205faf9ddca2430963ed4205dd4a`. Exact account readback independently remained equal to the bridge result.

## Retained evidence and boundaries

This directory retains the full initialization, bridge and treasury requests; fresh synthetic evidence and native ingestion receipt; initial account, bridge result and treasury result; command receipts; complete runtime manifests; compact original-source identities; and the capture receipt. Duplicate retry/readback reports are represented by their recorded hashes and equality checks rather than redundant full copies. No raw SQLite database or large historical source report is committed.

The retained local demonstration account is `/workspace/scratch/ccc213fb78bf/final-integrated-cli-evidence-v2/cli-account`. Its fresh evidence store is `/workspace/scratch/ccc213fb78bf/final-integrated-cli-evidence-v2/generated/evidence`. The archived input clocks are historical; regenerate fresh scenario inputs for a new decision instead of changing an old request's timestamps.

The treasury command records diagnostics only. It does not change reserve policy, pause future trading, settle liabilities or install recurring monitoring. Any subsequent action remains a separate explicit operation with its own contract. Native balances and fills remain source provenance, not imported facts. This evidence establishes the integrated CLI behavior at the pinned runtime and does not replace full-suite, coverage or hosted checks owned by root integration.
