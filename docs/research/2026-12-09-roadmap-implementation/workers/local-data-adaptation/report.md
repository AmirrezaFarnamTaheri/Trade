# Pinned local data adaptation and dated venue scenarios

## Delivered scope

`gym.services.local_data_adaptation.adapt_local_data(request, *, output_root)` reads explicitly supplied, SHA-256-pinned local data and a retained venue study. It writes one immutable research bundle to the explicit output directory. `load_adapted_local_data(manifest_path, manifest_sha256)` checks the external byte pin, internal row hashes, source identity and clock policies, declared calibration terms, and deterministic quote derivation without requiring the original input files to remain available.

The bundle contains `manifest`, `bars`, `calibration`, and `quotes`. Its filename is the SHA-256 of its canonical bytes. The returned receipt names the absolute `manifest_path`, `manifest_sha256`, row/scenario/quote counts, exclusions, and eligibility flags. No new journal, source authority, dependency, production fetch, installed service, account access, or native market database is created. The consuming coordinator owns any explicitly modeled native replay projection.

This increment supplies a reproducible research input path for multi-asset paper work. It does not complete live autonomous trading, certify a venue/account, create historical L2 from candles, establish fill success, or qualify investment performance.

## Input contract

The request schema is `tradinggym-local-data-adaptation/1`. It has exactly these fields:

| Field | Contract |
| --- | --- |
| `datasets` | One through eight explicit descriptors, one per canonical symbol. |
| `study` | Pinned retained study path, format and declared `known_at`. |
| `scenarios` | One through 32 identified, symbol-specific venue scenarios; every input symbol must have a matching study scenario. |
| `synthetic_quotes` | Explicit boolean opt-in. False produces research bars and calibration only. |
| `calibration_application` | `CAUSAL_FROM_KNOWN_AT` or `RETROSPECTIVE_SCENARIO`. |
| `purpose` | `RESEARCH_ONLY` or `PAPER_EXECUTION_SCENARIO`; live executable claims are refused. |

All amount/rate inputs are exact decimal strings. A fee of `0.0013` means 13 basis points; `participation_rate="0.1"` means ten percent. Times include a zone and retain native microsecond precision. A nonzero finer fraction is refused rather than silently truncated. Input prices/volumes are finite and nonnegative; all OHLC prices are positive and form a valid range. Original files are read only and must match their supplied byte pins.

### CSV OHLCV

`OHLCV_CSV_V1` requires `path`, `sha256`, `format`, `source_venue`, `symbol`, `base`, `quote`, `source_price_unit`, `volume_unit`, `period_seconds`, `columns`, `time_format`, and `availability`.

`columns` maps exactly `start`, `open`, `high`, `low`, `close`, `volume`, `received_at`, and `available_at` to distinct source columns. The last two are null when no actual source clocks are provided. `time_format` is `ISO8601`, `UNIX_SECONDS`, or `UNIX_MILLISECONDS` for the period start; receipt clocks are zoned ISO text. `availability` has `mode` and `lag_seconds`:

| Mode | Meaning |
| --- | --- |
| `SOURCE_RECEIPTS` | Both source clock columns are required; closed period end ≤ receipt ≤ availability. The output says `SOURCE_DECLARED_RECEIPT`, which authenticates neither the author nor external transport. Lag must be zero. |
| `UNKNOWN` | Both clocks stay null. No executable quote projection is possible. Lag must be zero. |
| `MODELED_PERIOD_END` | Availability is period end plus the explicit 0–86,400-second lag. Receipt stays null. This is a declared timing assumption. |

Canonical quotes are USDT or TMN. Input unit `IRT` is refused because the label has incompatible venue conventions. An explicit Nobitex `IRR` or `RLS` source can be converted to TMN using the existing adapter's ten-rials-per-toman constant. Prices and **quote-denominated** volume divide by ten; **base-denominated** volume does not. No USDT/USD or USDT/TMN exchange rate is invented. The unused volume denomination stays null.

### Native candle vintages

`NATIVE_CANDLE_VINTAGES_SQLITE` uses the common path/identity/unit/period fields plus `resolution`, `start`, `end`, and `through`; it does not accept CSV columns or a modeled clock policy. It requires the physical `candle_vintages` table and the native canonical UTC timestamp encoding. The existing `reference_candle_vintages` reader supplies every revision in the bounded query, followed by parsed period/knowledge checks. Forming revisions fetched before period close are counted and excluded. Closed revisions retain their actual stored `fetched_at` as receipt and availability.

Only a self-contained offline SQLite snapshot is accepted. A `-wal`, `-shm`, or `-journal` sidecar is refused. The pinned bytes are read through a disposable private immutable snapshot, which supports a checkpointed file that retains its WAL-mode header without opening or modifying the original database. This avoids silently omitting sidecar data or treating revised candles as known at their historical close. Files larger than 64 MiB are outside this bounded adapter; export a suitably bounded frozen snapshot first.

## Study evidence and its limits

Two retained formats are supported, each with explicit `path`, `sha256`, `format`, and `known_at`:

| Format | Retained evidence |
| --- | --- |
| `VENUE_ROUTING_BOOKS_CSV` | `docs/architecture/astra-review/market-extension/venue_routing_books.csv`, pin `2e87d746f2c1cf50803258561f67169157b393047c15f8c1f8e01af1306e276f`. Only strict rows count; receipt-only alternatives are views of the same observations. |
| `VENUE_EXECUTION_COST_JSON` | `evidence/studies/execution-and-venues/venue-execution-cost.json`, pin `c8b3b547b48aba4538bd9d6ff0ce8037859aca0d3531e04e6e878c99a8f5a438`. Uses per-symbol spread and depth aggregates, sample counts and generation time. |

The routing CSV has 16 scheduled slots per symbol/venue, spanning November 24 at 12:00 UTC through November 28 at 06:00 UTC. Its strict view retains 131 Wallex and 13 Nobitex valid observations across 13 symbols. The loader checks top alignment, ordered unique positive levels, recorded spread, and side-depth sums, allowing only the small stated tolerance needed for retained float serialization. It computes separate per-symbol/venue medians, preserves sample counts and receipt/study clocks, and never pools the two venues or repeats receipt-only alternatives. The CSV lacks original raw-frame attestation. Wallex's retained event/receipt aliases remain explicitly unproven.

The earlier JSON aggregate was generated November 24 at 13:51:53.225578 UTC and covers about 5.4 hours. Its BTC, ETH, SOL, USDTTMN and XRP spread/depth fields can seed named stress scenarios. It cannot reconstruct snapshot histories or side-specific depth; applying its single median depth to both sides is identified as a symmetric scenario assumption. **Its all-in cost, savings and assumed 30% Nobitex discount fields are excluded.** They do not establish an account's current fees.

Input pinning proves which retained file was used. It does not authenticate missing raw transport evidence or make a dated sample current. The historical reports are supporting context: `VENUE_ROUTING_AND_PILOT.md`, `CAPACITY_REVIEW.md`, and `QUOTE_CAPACITY_REVIEW.md` in the same architecture study directory. Their measured volume/capacity limitations remain applicable.

## Scenario contract and quote semantics

Each scenario has `scenario_id`, `venue`, `symbol`, `spread_multiplier`, `depth_multiplier`, `participation_rate`, `max_order_quote`, `max_price_age_seconds`, `volume_cap`, `fee`, and `specification`.

`spread_multiplier` is positive and at most 20; the resulting spread must remain within native quote-quality bounds. `depth_multiplier` is between zero and one; `participation_rate` is positive and at most one. `max_order_quote` is an explicit positive cap in the instrument's quote currency. `volume_cap` is `NONE` or `COMPLETED_BAR_PROXY`. In the latter case, reported quote volume or a clearly identified base-volume-times-close notional proxy adds a participation cap; base volume also bounds gross base quantity directly. This uses the already completed bar as a declared liquidity proxy, not a contemporaneous displayed book or future fill guarantee.

`fee` contains exact `maker_rate`, `taker_rate`, `known_at`, and `basis="DECLARED_SCENARIO"`. Native `CostModel` validates the fee and participation terms. The bundle preserves those terms only; order latency, waiting time, queue behavior, discounts, borrow, transfer and residual-exposure costs are not calibrated by this adapter. Fee debit convention is the explicit received-asset scenario convention. No authenticated account tier is inferred.

`specification` is null for bars-only research, or contains `price_decimals`, `qty_decimals`, `min_qty`, `min_notional`, `known_at`, and `basis="DECLARED_SCENARIO"`. Native `LotRule` validates the quantity/minimum terms. Every synthetic quote scenario requires a complete specification. These declarations do not establish venue permission or historical lot legality; separate native bitemporal instrument evidence remains the route for such claims.

Synthetic quotes place the stressed spread around the closed source price, round bid down and ask up to declared price precision, and round capacity down to declared quantity precision. Side capacity is bounded by stressed displayed depth × participation, the declared quote cap, and the optional completed-bar cap. Below-minimum lots produce zero size. The result is a **modeled one-level capacity envelope**, not a fabricated historical ladder. Every quote has `synthetic=true`, `observed=false`, `SYNTHETIC_SCENARIO` and `EVENT_CLOCK_UNPROVEN` flags, null event/quote receipt clocks, the separate source receipt, original price reference, availability basis, and source/bar/calibration hashes.

`CAUSAL_FROM_KNOWN_AT` excludes any price whose availability predates study, fee or specification knowledge; the diagnostic counts those exclusions. It does not shift an old price to the study date. Both modes also exclude any row whose availability is more than the explicitly declared `max_price_age_seconds` (0–3,600) after its price reference. `RETROSPECTIVE_SCENARIO` preserves the modeled historical timeline, retains the later knowledge clocks, and carries a noncausal calibration flag. A causal autonomous coordinator must refuse that mode. Paper-purpose requests with no usable quotes for any declared scenario fail before publication.

## Determinism, bounds and recovery

The work is bounded to 64 MiB per source, 50,000 combined bars, 32 scenarios, 100,000 synthetic quotes and a 32 MiB published bundle. SQLite reads have a finite VM instruction budget. Symlink/reparse paths and parent traversal are refused, files must be regular, and opened identities and exact hashes are checked. These checks do not claim protection against an administrator replacing directory mounts during execution.

All numerical derivation uses a fully specified private Decimal context, independent of caller precision, rounding, exponent limits or traps. Publication writes and fsyncs a private temporary file, creates the final content-addressed file exclusively, and syncs its directory where supported. Exact repeats verify the existing bytes without changing their timestamp. Conflicting/corrupt existing bytes fail closed. An interrupted or failed prepublication write leaves the original inputs unchanged; retry rebuilds the same artifact. An acknowledged final bundle can be loaded after original files are moved or unavailable.

The loader verifies more than hashes: source subjects, units and clock policies must match the request; calibration fee/specification/cost terms are rederived from declared scenarios and retained study summaries; quotes are rederived from the pinned bars and calibrations. A self-consistent newly hashed bundle cannot silently change its native fee model while retaining a different declared fee. Retained study summaries are still explicitly unattested, and the external manifest pin remains the caller's trust anchor for the artifact itself.

## Runnable demonstration

From the repository root, with `gym-core/src` on `PYTHONPATH`, run:

```python
from gym.services.local_data_adaptation import adapt_local_data
from gym.services.local_data_adaptation_example import create_local_data_example

example = create_local_data_example(
    "/explicit/output/local-data-example",
    study_path="evidence/studies/execution-and-venues/venue-execution-cost.json",
)
receipt = adapt_local_data(
    example["request"], output_root="/explicit/output/adapted-research"
)
print(receipt)
```

The helper writes 30 hourly bars each for BTC and ETH and an `adaptation-request.json`. **Every example price and volume is synthetic**, explicitly named and marked; only the retained study bytes are real historical study evidence. It requires no unavailable original-machine database. The example uses explicit period-end availability, dated declared fees/lot terms, a 1.5× spread multiplier, 0.5× depth multiplier, 25% participation and a 100-USDT cap. It produces 60 bars and 60 modeled quotes. Native execution timing remains a separate coordinator declaration; the sparse demonstration can use zero modeled latency and a 60-second wait when explicitly requested.

## Validation status

The focused suite contains 36 passing tests, including the actual retained aggregate and routing CSV, offline WAL-header snapshots, precision/clock regressions, missing-contract refusals, malformed input, denomination preservation, zero-liquidity scenarios, exact retry, interrupted publication, tamper detection and the runnable two-asset example. Ruff and the repository's complexity ceiling of 20 pass for the new service files. Independent review verified clean pin `7e515f3cb1030d87c303452adba9308d03e1516f` and observed **36 passing tests in 0.28 seconds**. All three original findings—native offset-clock cutoff, inherited Decimal context, and loader request/calibration consistency—are fixed with regressions. No blocking defect remained in the scoped adapter review. Native coordinator projection and CLI integration are separate verification gates, not implied by this service-level result.
