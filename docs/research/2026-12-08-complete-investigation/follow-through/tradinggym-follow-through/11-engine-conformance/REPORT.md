# X11/R22 — bounded spot engine conformance

## Decision

**Do not adopt the tested component unchanged as a replacement for TradingGYM execution.** This is a completed negative conformance experiment, not a rejection of NautilusTrader in general. It applies only to **NautilusTrader 1.221.0, L2_MBP snapshots, the built-in MakerTakerFeeModel, explicit 500 ms insertion/cancellation delays, queued messages, and the six frozen synthetic cases**. It does not characterize other releases, data clocks, fill models, fee models, configurations or live venues. [trace.json; comparison.json]

The immediate fill prices, gross quantities, next-receipt times and partial IOC residual agree in the small common cases. The accounting policies differ; the selected native atomic component has no equivalent resting-order cancellation lifecycle; one external cancellation trace does not meet the frozen timing policy; neither reset nor the tested in-process continuation establishes durable crash recovery. These are sufficient reasons to stop unmodified adoption under the predeclared criteria. No production dependency, broker adapter, account or funded operation was added. [freeze.json; expected.json; comparison.json]

## Scope and provenance

The version was deliberately pinned to a published wheel supporting the existing Python 3.11 environment. PyPI and installed metadata identify Python >=3.11,<3.14 and LGPL-3.0-or-later. The published release predates the current documentation: newer documentation describes some controls absent from the pinned API. Installed 1.221.0 source and docstrings govern this experiment. The package license and selected binary/source hashes, complete dependency pins and environment metadata are recorded. Publisher attestations were not verified, and this technical experiment is not a legal compatibility determination. [sources.json N01–N06; environment.json; requirements-lock.txt]

The native path is the actual `SharedMarketReceipt.execute -> market_order -> CashBook` implementation. A small harness keeps the submitted parent intent between data receipts; that harness is not represented as a native queued-order journal or process-recovery system. The first receipt is before the configured latency and returns a real `NO_QUALIFIED_QUOTE`; the next receipt executes through the actual component. The component itself supplies sizing, received-asset fees, postings, balances and immediate residual cancellation. [native_adapter.py; native-sim-frozen.py; adapter-notes.md]

The trace, independent Decimal oracle, expected results, source fingerprints and adoption criteria were frozen at **2026-12-08 15:54:34 UTC**, before implementation output was observed. The oracle imports neither implementation. It assumes an initial 1,000 USDT and zero BTC, one gross BTC order, 0.1% received-asset fees, three-decimal order quantities, two-decimal prices and next-qualified-receipt execution after 500 ms. There are no market-data downloads or stochastic fill choices. [freeze.json; trace.json; oracle.py; expected.json]

## Results

| Case | Native component | Pinned external component | Meaning |
|---|---|---|---|
| Next-receipt timing | 1 BTC gross at 102, 1,000 ms; 898 USDT + 0.999 BTC | Same gross fill and time; 897.898 USDT + 1 BTC | Timing matches; received-asset and quote-asset accounting differ |
| Received-asset commission | 1 BTC gross at 100; fee 0.001 BTC; 900 USDT + 0.999 BTC | Fee 0.1 USDT; 899.9 USDT + 1 BTC | Exact fee currency and terminal inventory are incompatible |
| Partial IOC | 0.4 BTC gross at 100; 0.6 canceled; 960 USDT + 0.3996 BTC | Same gross fill and canceled residual; 959.96 USDT + 0.4 BTC | Displayed-size restriction agrees in this trace; fee policy differs |
| Cancel before crossing | Unsupported at the selected atomic receipt boundary | Fills 1 BTC at 99 at 2,000 ms, then rejects cancellation | Does not meet the frozen effective-cancel-before-cross policy |
| Streaming continuation | Atomic outcome matches; parent-intent continuation is harness state | In-process streaming result exactly matches uninterrupted result | Useful limited continuation evidence, not crash recovery |
| Reset versus recovery | A fresh CashBook restores the initial balances | Reset restores 1,000 USDT / zero BTC; a new replay repeats the trade | Reset is a new backtest, not restored durable account/order state |

All numbers above are exact recorded decimal values, with trailing zeros removed only for this table. Full precision, native postings, external order events, cancellation quantities and timestamps remain in the raw JSON. Each observed result conserves cash and base quantity under its **own reported fee currency**. That does not make the two policies interchangeable. No fee override was introduced to make the comparison pass. [raw/run-1/; comparison.json]

### Cancellation interpretation

The frozen policy expected a cancellation requested at 1,000 ms with 500 ms delay to become effective before the crossing book at 2,000 ms. In this exact pinned execution, the event trace records `OrderPendingCancel` at 1,000 ms, order acceptance at that data event, a fill at 2,000 ms, and then `OrderCancelRejected`. There was no cancellation acknowledgment before the fill. The source main loop processes book data through the exchange and data engine before draining queued exchange messages at that data timestamp. This explains the observed ordering and why a request timestamp plus a configured delay is not equivalent to an acknowledged cancellation in this sparse trace. It is not evidence that every Nautilus cancellation behaves this way. [raw/run-1/external-cancel-before-cross.json; pinned engine.pyx main loop, hash in source-fingerprints.json]

## Repeatability and source recovery

The authoritative batch contains **24 completed isolated processes**: six cases, two engines, two repeats. Exit zero means the process produced its receipt; it does not mean conformance passed. All twelve paired receipts are identical apart from measured component runtime, including raw event descriptions. External streaming continuation matches the corresponding uninterrupted normalized output. Frozen trace/oracle/expectation bytes remain unchanged. Artifact-script Ruff checks passed. [execution-log.json; comparison.json]

During final auditing, the shared worktree's CashBook method changed as part of separate remediation. To remove ambiguity, the exact earlier `sim.py` was reconstructed by restoring only that method from the pinned original. Its SHA-256 exactly matches the source hash frozen before execution. The native adapter then imports that isolated snapshot; no shared edit was reverted. The entire authoritative batch was rerun. Twelve receipts also match the earlier batch apart from timing. The earlier batch and setup failures remain retained, clearly separated. Two initial adapter mistakes involved an import location and an order-state serialization attribute; neither changed the trace or oracle. [source-churn-recovery.json; native-sim-frozen.py; raw/initial-run-1/; raw/initial-run-2/; adapter-notes.md]

## Costs and practical limits

The isolated environment installed fourteen pinned packages. The package manager recorded 10.60 seconds resolving, 2.95 seconds preparing and 1.14 seconds installing. The task checkpoint-to-receipt elapsed wall interval was approximately 570 seconds, including research, setup, adapter debugging, runs, source recovery and analysis; it is not a human labor estimate. Per-process wall time and component timings are retained. The timing boundaries differ between a backtest engine and an atomic native component, the host had concurrent work, and there is no warmup or scalability study. **No comparative speed or economic-value conclusion is drawn.** [install.log; effort-and-runtime.json]

This tiny trace covers long-only spot buys on one synthetic instrument. It does not establish order priority, market impact, venue queue position, sell-side parity, borrowing, margin, FX conversion, realistic order arrival, data quality, persistence, full native strategy behavior or superiority over another engine. It does not compare the latest Nautilus release. The licenses and dependency footprint are recorded for later review; no long-term maintenance measurement exists. [trace.json; environment.json; adapter-notes.md]

## Follow-through

Retain this isolated experiment as a reproducible semantic discrepancy report. Stop unmodified integration. If a separate bounded integration is later justified, its next proposal must explicitly choose a fee asset, an acknowledged-cancellation policy, a native lifecycle boundary, a durable state contract and a fresh conformance corpus. Such a proposal must preserve this negative result and freeze new criteria before observing outputs. The present task does not authorize or implement that follow-on work.
