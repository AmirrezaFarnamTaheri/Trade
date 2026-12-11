# Independent autonomous paper coordinator review

## Scored result

**9/9 finite contract checks demonstrated at final clean worker pin `4cf08f22135be7aa5cdb3807e1e064fb29fa5be0`, containing corrected implementation `e0970aea6cdd8c5ca1ee12468a495da75b61495c`; no remaining blocking specification or adapted-data bridge defect found.** The CI review's frozen-reader substitution and native clock-cutoff findings are corrected with meaningful regressions. This remains a bounded historical PAPER research coordinator, not completion of the broader autonomous trading goal. Final worker documentation and example request hashes were read and checked at that clean pin.

The coordinator freezes explicit strategy, account, cost and data identities before replay. Existing native strategies generate intents and portfolio targets; treasury liabilities and buffers reduce the trading allocation first. The bridge preserves synthetic quote status, unknown event/quote receipt clocks, source-price age and calibration knowledge. It refuses retrospective/ambiguous scenarios and mismatched taker fees. Exact retry uses the frozen source, with one published terminal result even after an uncertain commit acknowledgement.

| Finite check | Result |
| --- | --- |
| Strict bounded native strategy/account/window contract | PASS |
| Autonomous multi-asset intents, targets and native paper fills | PASS |
| Treasury liabilities and minimum buffer reserved before trading allocation | PASS |
| Venue/account/currency separation; no implicit FX or receivable spending | PASS |
| Received-asset fees and exact balance conservation | PASS |
| Explicit adapted provenance, knowledge clocks, source age and no future influence | PASS |
| Frozen source identity, original-source independence and conflicting retry refusal | PASS after captured-byte correction |
| Interrupted replay/uncertain commit recovery without duplicate terminal result | PASS |
| Truthful no-trade outcomes and absence of funded/owner/efficacy authority | PASS |

**Final validation:** **31 tests passed in 13.41 seconds** at `e0970ae`: 29 repository tests plus two independent witnesses. The subsequent `4cf08f2` changes worker documentation/example artifacts only. Earlier source results are superseded for the two corrected integrity issues. The additional witnesses reconstruct BUY/base and SELL/quote fee arithmetic and balances with independent rational sums, and test treasury isolation between accounts sharing the same venue and quote currency.

The final report explicitly limits execution accounting to native decimal booked research, rather than financial quanta, and limits cross-account capacity to independent replay scenarios. Nonempty opening holdings, persistent account continuation, joint depth allocation, installed continuous operation, empirical strategy efficacy and live execution remain outside this acceptance.

## Scope and independence

The reviewer authored the separate local-data adapter, but did not author the autonomous coordinator under review. Scope: strict frozen strategy/mandate contract, adapted-data projection and source/model labels, treasury conservation, venue/account/currency separation, source freeze and retry identity, actual native fee handling, and the finite paper acceptance boundary. Live funded integration and persistence of a shared trading account are outside the declared acceptance.

No implementation files are being edited by this reviewer. Findings will be sent to the coordinator implementer and root with reproducible evidence.

## Initial inventory

- Coordinator: `services/autonomous_paper.py`, `autonomous_paper_sources.py`, `autonomous_paper_replay.py`, `autonomous_paper_treasury.py`, `autonomous_paper_adaptation.py`.
- Contract: `domain/autonomous_paper.py`.
- Repository tests: `test_autonomous_paper.py`, `test_autonomous_paper_adaptation.py`.
- Adapter dependency: reviewed service commit `38467134cc778fdb14dc83ab3e7f6cc829fb41f1`, clean reviewed pin `7e515f3cb1030d87c303452adba9308d03e1516f`; 36 independent adapter tests passed. That result does not verify this coordinator integration.

## Independent witnesses

File: `/workspace/scratch/ccc213fb78bf/autonomous_paper_spec_witnesses.py`.

1. **Independent exact fee and balance reconstruction.** A separately changed synthetic triangle price path causes both native BUY and SELL fills. For every fill, the witness checks `BUY fee = gross base quantity × 0.0013`, charged in the base asset, or `SELL fee = gross base quantity × price × 0.0013`, charged in USDT. It reconstructs all portfolio balances solely from the reported orders using `Fraction`, starting from the 700-USDT trading partition. The independently computed balances equal native reported balances exactly, and the reported combined treasury/trading quote balance adds the preserved 100-USDT buffer. Synthetic execution-evidence flags remain false.

2. **Same-venue/currency account isolation.** Two Wallex/USDT accounts share the same frozen price scenarios but have different identities and cash. The 1,000-USDT account reserves 200 of liabilities plus a 100 buffer and trades with 700. The 250-USDT account cannot cover the same declared reserve, receives zero trading cash and a truthful no-trade reason. It cannot consume the first account's cash; both conservation reports are exact. This complements the repository's separate-venue/TMN-versus-USDT case.

Executed from `Trade-autonomous/gym-core` using the shared venv, `PYTHONPATH=src:.`, and `TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp`:

```text
python -m pytest -q tests/test_autonomous_paper.py tests/test_autonomous_paper_adaptation.py \
  /workspace/scratch/ccc213fb78bf/autonomous_paper_spec_witnesses.py
31 passed in 13.41s
```

These are synthetic software witnesses. They do not measure market fills, performance, current venue permissions or account fee entitlements.

## Cross-review finding: frozen reader consumes verified bytes

The CI reviewer reproduced an ABA substitution in `frozen_market`: the old reader hashed frozen artifact A, opened that pathname separately, and could consume valid database B before A was restored. Their witness used A with 360 books and B with zero books. The originally executed tests did not exercise this concurrent path substitution. The correction at `16b2ec5` captures bounded bytes, validates their digest and reads those same bytes through an isolated SQLite connection while preserving the native `MarketDB` read API. The new regression replaces the path after byte capture, confirms that the reader still consumes A's 360 books, and verifies that the in-memory connection refuses mutation. This regression passed in the final 31-test run. This is a corrected source-integrity defect, not merely a documentation limit.

A second CI finding involved an offset timestamp that sorts before its real UTC instant, allowing a future native specification at a historical cutoff. Correction `e0970ae` validates native fixed-width UTC ordering keys before SQL filtering for requested instrument terms, quote clocks and regime events, with a two-million-value bound. It also checks native receipt/proven-event availability relationships. The final run includes three noncanonical-clock refusal cases and two contradictory-clock cases, all before registration. Unknown event clocks remain unknown.

## Current-source evidence

- `domain/autonomous_paper.py`: strict schema; historical window ≤31 days; one through four account scopes; two through twenty markets per account; global asset/workload bounds; supported fixed native strategies; rejects nonempty opening holdings, implicit FX policy and undeclared receivable fields.
- `services/autonomous_paper_treasury.py`: native exact liquidity ladder, per-scope balances and dated liabilities; inaccessible/underfunded/expired account scopes get no trading cash. Reserves are a research opening-cash partition, not an actual financial reservation.
- `services/autonomous_paper_replay.py`: native `portfolio()` and booked accounting, captured generated intents, independent `Fraction` reconciliation of postings/balances, separate combined treasury quote identity, explicit no-trade outcomes, false funded/promotion/submission/account-update flags.
- `services/autonomous_paper_adaptation.py`: verified bundle loading; one scenario per venue/symbol; received-asset convention; account taker-fee equality; causal spec/quote clocks; retained null event/quote receipt times and synthetic flags; native 120-second source-price freshness; entire original bundle embedded in the private SQLite snapshot.
- `services/autonomous_paper_sources.py`: original native database backup includes its committed WAL view; content-addressed frozen snapshot with integrity and hash verification; per-account spot/quote matching and instrument-term coverage; bounded source rows and diagnostic prior-quote freshness.
- `services/autonomous_paper.py`: registration before computation; request/location/store identity; pinned source and engine identity; immutable result/report digest; retry reads saved results; a committed result suppresses an erroneous failed-attempt record after a lost commit acknowledgement.

Repository bridge cases additionally demonstrate that minute-spaced explicit synthetic quotes can trade, hourly sparse quotes retain targets but correctly report no fresh prior quote, 180-second source-age quotes cannot trade through the 120-second native gate, and changing prices after a cutoff leaves prior portfolio results and intents unchanged. No interpolation or relaxed gate is needed for the positive case.

## Clarified limits and review boundaries

One scope point was raised during review and made explicit by the implementer: multiple accounts replay independently and may reuse the same venue book. `cross_account_capacity=INDEPENDENT_REPLAY_SCENARIOS_NOT_SHARED_MARKET_CAPACITY` prevents treating their sum as jointly executable capacity. The added `execution_rounding=NATIVE_DECIMAL_BOOKED_NOTIONAL_NOT_FINANCIAL_QUANTA` likewise distinguishes this native research route from the separate canonical financial OMS workflow. Both additions are report clarifications, with no changed native financial behavior.

This review covers the finite specification and adapted-data bridge. The CI reviewer independently owns deeper native snapshot/persistence/treasury semantic review. Neither review substitutes for root's integrated CLI and full-suite checks. The reviewer made no implementation edits.

## Final documentation and command sanity

Final worker report, checkpoint, example receipt, and both example requests were inspected at `4cf08f2`. The two committed synthetic minute CSVs and real retained study match the adaptation request's pins. The report accurately explains native decimal accounting, independent account capacity, historical paper-only operation and the remaining broader work. Its commands match root's CLI parser: `workbench adapt-local-data INPUT --output-root DIR`, then `workbench autonomous-paper ROOT INPUT` with either a native market root or an adapted manifest plus its explicit SHA-256. Repository-relative example paths are documented to run from the repository root.

Subsequent independent actual CLI execution at root `f52198957e0321f5f27e8a3433c0e69e4a3510be` passed the committed minute adaptation → autonomous run → exact retry chain. It retained 60 bars/quotes, 30 targets, seven intents/fills, exact 1,000/200/100/700-USDT treasury partition, byte-identical retry output, one registration/result, and unchanged original fixture bytes/timestamps. Full commands, inputs, results and the scoped receipt are under `/workspace/scratch/ccc213fb78bf/final-autonomous-cli-example/`; receipt SHA-256 is `31be0ecc72163b792a1ddbe6cbab13b1cd8a6c1f4495d037f93a7b52fda25358`. Final all-source and hosted results remain root's separate receipts.

### Reviewed source hashes at `e0970ae` / `4cf08f2`

| File | SHA-256 |
| --- | --- |
| `services/autonomous_paper_adaptation.py` | `3fc0bb9c1b6a0dfdad88eb0382c3891e37cfdc0c286e7965392cc44734e68a1e` |
| `services/autonomous_paper.py` | `3a5fd316ca46979aaf03b9dacc74e5111b253c80e43b35f9fd63ff88b660ff87` |
| `services/autonomous_paper_replay.py` | `07356753ce0b61c77e2b486984e946f09626aca18e3b2291a53f6d35c487fc17` |
| `services/autonomous_paper_sources.py` | `1a20f8f75f5b11d8feb80c195f0b50a0619ae8489aa9bd7faacb122e94eed81e` |
| `domain/autonomous_paper.py` | `1bc02c0ae40e9b2a1c4737fe4a7d7e14f3ad17ade3727b2d1f251d2e2eb80c52` |
