# Independent local-data adaptation review

## Scope and status

**Final result: PASS_SCOPED.** The reviewed clean source pin is `7e515f3cb1030d87c303452adba9308d03e1516f` in `/workspace/scratch/ccc213fb78bf/Trade-monitor-watch`, branch `feat/local-data-adaptation`, based on `569466c17afe4981d5878fb053eb30f742ae5f22`. Implementation commit: `38467134cc778fdb14dc83ab3e7f6cc829fb41f1`. The reviewer independently observed **36 passing tests in 0.28 seconds** against that clean pin. All three initial reproducible findings below were corrected and have meaningful committed regressions. No remaining blocking defect was found in the bounded adapter scope.

Reviewed in full: `gym-core/src/gym/services/local_data_files.py`, `local_data_inputs.py`, `local_data_calibration.py`, `local_data_adaptation.py`, `local_data_adaptation_example.py`, `gym-core/tests/test_local_data_adaptation.py`, and the local-data-adaptation report/example receipt. Relevant existing timestamp, native candle-reader, cost and lot contracts were also inspected. No implementation files or captured evidence were modified by the reviewer.

A subsequent documentation-only commit, `f0c20eec8519a8b891f4c8a10c12b25ddb91ba10`, records this scoped result. Its two documentation changes were inspected; all five implementation/example modules and the test file remain byte-identical to the tested pin. Exact source SHA-256 values, test command and example readback are recorded in `/workspace/scratch/ccc213fb78bf/local-data-adaptation-review-receipt.json`.

## Finding 1 — parsed native clocks need their own cutoff check

**Confirmed in the initial WIP.** `local_data_inputs._native_bars` obtains rows through `reference_candle_vintages`, whose filtering compares SQLite timestamp text. It then parses those timestamps to UTC without independently checking the parsed bounds. A valid zoned ISO timestamp can sort inside the string cutoff while being chronologically later than that cutoff.

Independent witness: an offline SQLite table containing a `wallex:BTCUSDT` 1-hour candle for `2026-01-01T00:00:00.000000Z`, with `fetched_at='2026-01-01T23:59:00-10:00'`, was accepted by `load_dataset` with `through='2026-01-02T00:00:00Z'`. The returned bar carried `received_at='2026-01-02T09:59:00.000000Z'` and `availability_basis='RETAINED_NATIVE_FETCH_RECEIPT'`: nearly ten hours past the requested knowledge cutoff. The witness used an isolated temporary database, not a retained source artifact.

Required correction: reject noncanonical native timestamps before relying on SQL ordering, or independently check parsed `start <= period_start < end` and `received_at <= through` (and retain period-end/receipt validation). A regression should cover the timezone-offset receipt witness and a period-start boundary witness. This is an input-boundary/knowledge-cutoff issue, not a claim that the existing collector writes such timestamps.

**Closed at the final pin.** The implementer added parsed period and `through` checks inside `_native_bars`; the original witness was independently rerun and rejected. The final implementation additionally requires canonical UTC native timestamp text before relying on SQL ordering. `test_native_sql_text_filter_cannot_admit_future_offset_receipt` passes in the independently observed pinned suite. Captured bytes are read through a disposable private immutable SQLite snapshot, which also handles a checkpointed file retaining its WAL-mode header. Originals are never opened through a writable SQLite connection, and sidecars are refused.

## Finding 2 — precision alone does not isolate Decimal execution

**Confirmed in the initial main-module WIP.** `adapt_local_data` and bundle rederivation use `localcontext()` followed by `context.prec = 80`. That still inherits caller rounding, exponent limits, and traps. An independent public-entrypoint witness used one valid CSV bar (close `101.17`), a pinned aggregate calibration, a 20-USDT scenario cap and eight quantity decimals. Normal execution produced one quote. Repeating the identical request with only the caller's `Inexact` trap enabled raised `decimal.Inexact` during routine nonterminating capacity/price arithmetic.

Required correction: use a fully specified fresh Decimal context for both build and rederivation. A meaningful regression should vary ambient precision, rounding, exponent limits and `Inexact`/`Rounded` traps, require identical output identity, and verify that the caller context remains unchanged.

**Closed at the final pin.** The implementer replaced inherited contexts with a fully specified private context, with final precision 120, explicit half-even rounding, exponent range, empty flags and selected error traps. The same public-entrypoint witness was independently rerun with the caller's `Inexact` trap enabled and produced the identical manifest pin. `test_ambient_decimal_context_and_traps_cannot_change_artifact` also exercises low caller precision, different rounding/exponent limits and both Inexact/Rounded traps; it passes in the pinned suite.

## Finding 3 — byte integrity does not check request/calibration consistency

**Confirmed in the WIP loader.** The loader checked row hashes and rederived quotes but did not rederive a calibration's `cost_model` from the request's declared fee and participation terms. An independent witness created a valid bundle with taker fee `0.0013`, changed only `calibration.cost_model.fee_rate` to `0`, recomputed the calibration and dependent quote hashes, and published the resulting bytes under their correct new pin. `load_adapted_local_data` accepted the new artifact with request fee `0.0013` and loaded model fee `0`.

This does not bypass an existing out-of-band pin; that pin correctly identifies the altered bytes. The issue is that an interchange bundle can be internally contradictory while the loader reports its derivations verified. Since downstream replay consumes the model, load should rederive each calibration from its request scenario and retained study summary, and compare the entire derived object. The stored source summary can remain explicitly unattested; missing originals do not need to be reopened for this consistency check.

**Closed at the final pin.** The loader now rederives each calibration from its matching declared scenario and retained study summary, including fees, native CostModel, specification and knowledge clock, then compares the complete object. `test_loader_binds_native_cost_model_and_specification_to_declared_request` reproduces the rehashed zero-fee contradiction and passes by rejecting it. Source-bar subject, denomination, source pin, clock policy, period bounds and duplicate-vintage checks also run during loading. A separate rehashed clock-policy regression passes. Retained study summaries remain explicitly unattested and are not represented as recovered raw data.

## Other reviewed behavior

- The retained routing CSV loader checks both ladders, top alignment, positive ordered unique prices and side notionals within a declared tolerance for retained float serialization. Its depth-mismatch rejection regression passes.
- Old price references are distinct from later source availability. Each scenario declares `max_price_age_seconds`; stale references are excluded and counted rather than shifted to calibration time. A paper-purpose scenario with no usable quotes fails before publication. Source receipts never become observed synthetic quote receipts. The coordinator implementer has separately added a native 120-second stale-price boundary; integrated verification of that consumer remains separate.
- Nobitex Rial-to-Toman normalization divides prices and quote volume by ten while preserving base volume. Unknown volume denominations are not invented. Ambiguous IRT input, malformed OHLC/volume/time, unsupported claim fields and missing contracts fail closed.
- Synthetic quote creation requires explicit opt-in and remains visibly synthetic. Prices, side capacity, participation, lot rounding and minimums are derived from declared scenarios and historical summaries. Actual fills, historical L2, account discounts and permissions are not inferred. Base-volume scenarios also cap gross base quantity directly.
- Original files are pinned and read only; missing/linked/traversal paths and corrupted pins are rejected. Published bundles are content-addressed, written through a flushed private temporary file and an exclusive final link, and verified on repeat. Sequential exact retry leaves existing output timestamps unchanged. An injected prepublication failure leaves no final output and preserves the original input; retry succeeds.
- The loader works after originals become unavailable, using the external bundle pin, validated source declarations, internal hashes and deterministic derivation. This is artifact integrity and model consistency, not independent authentication of the source author or historical facts.

## Independent retained-data check

The updated depth-validation loader was run directly against the unmodified retained `docs/architecture/astra-review/market-extension/venue_routing_books.csv`, SHA-256 `2e87d746f2c1cf50803258561f67169157b393047c15f8c1f8e01af1306e276f`. It accepted 26 venue/symbol summaries, representing 131 strict-valid Wallex rows and 13 strict-valid Nobitex rows, matching the independent venue review. Receipt-only alternatives were not counted again.

For BTCUSDT, the returned Wallex median spread was `9.6761656573506095` bp over 10 valid observations in 16 scheduled slots; its median bid/ask depth was `1002.9243114490499` / `816.5215186807` USDT. Nobitex had only one valid BTC observation, at `2026-11-28T00:00:00Z`, with spread `8.635523793272567` bp and bid/ask depth `4165.61458276` / `3995.82425453` USDT. These are symbol-specific retained summaries, not the cross-symbol medians in the separate venue report. The output correctly retained `raw_frame_attested=false` and marked the Wallex event/receipt alias as unproven.

## Pinned validation and example readback

From `/workspace/scratch/ccc213fb78bf/Trade-monitor-watch/gym-core`, the reviewer ran:

```text
PYTHONPATH=src /workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest tests/test_local_data_adaptation.py -q --basetemp=/workspace/scratch/ccc213fb78bf/ci-review-adaptation-pinned
36 passed in 0.28s
```

The saved example bundle was independently loaded using its out-of-band pin `dbf9b1c4f4930fce750bfe88615a046369358eab80d40c26dcedb7c0faafcfae`. Readback contains 60 bars, two scenarios and 60 quotes. Every bar's source venue is `synthetic`; every quote is synthetic and unobserved. All live/funded/promotion/fill-evidence/historical-L2 eligibility flags are false. Only the retained spread/depth study bytes are historical evidence. The test suite also independently creates and verifies the runnable example in temporary storage.

## Residual scope and integration gates

This review covers bounded offline adaptation: at most eight source datasets, 50,000 combined bars, 32 scenarios, 100,000 modeled quotes, 64 MiB per source and a 32 MiB bundle. Canonical quotes are USDT or TMN. Original-host market archives are still absent here; current fee tiers, actual execution/transfer latency and prospective strategy performance remain unmeasured. Dated aggregate depth is a scenario input, not a reconstruction of past executable liquidity.

The new coordinator's native-market projection was inspected in WIP for scenario ambiguity, causal clocks, explicit synthetic status, unknown receipt/event clocks and native stale-price flags. That inspection is not an end-to-end approval of the coordinator, CLI, canonical financial/treasury integration or full repository suite. Those require their own final source pins and observed tests. No network market fetch, financial action, source-data mutation, remote publication or permission grant was performed by this review.
