# Autonomous strategy, portfolio and treasury research coordinator

## Current supported outcome

The selected workflow now has a bounded autonomous research entry point. It takes an explicit frozen native strategy, owner-declared mandate, separate account cash and liabilities, and either a native local market archive or a verified local adaptation bundle. The existing native strategy generates its own intents. The existing portfolio engine applies its policy and simulates execution after an exact native treasury ladder has ring-fenced every declared obligation and the minimum cash buffer.

The entry point is `gym.services.autonomous_paper.autonomous_paper_research`. It is historical PAPER research, with `environment="paper"` required. `store="live"` selects a research namespace; it grants no funded execution authority. No provider, exchange, transfer, email or other external action is called.

Source pin for the implementation reviewed here: `e0970aea6cdd8c5ca1ee12468a495da75b61495c`. The native strategy/snapshot/treasury implementation is in the `autonomous_paper*` service modules and `domain/autonomous_paper.py`. Adaptation is the separate `local_data_*` capability described in the adjacent worker report. The broad original roadmap acceptance remains false; this is a current supported-scope amendment, not a replacement of the frozen historical crosswalk.

## Accounting and capacity scope

The accounting label is **`NATIVE_PORTFOLIO_BOOKED_NOTIONAL_V1`**. The reused native portfolio cash book retains exact Decimal booked-notional entries, which can have more fractional digits than the treasury currency's declared atomic exponent. Its result is checked against an independent Fraction-based posting and balance calculation. This is not the canonical FinancialStore/WorkflowOMS journal used by the earlier bounded `paper-workflow` scenario. The explicit `execution_rounding` field states `NATIVE_DECIMAL_BOOKED_NOTIONAL_NOT_FINANCIAL_QUANTA`.

Treasury opening cash, buffer and liabilities must be whole declared quanta. Their partition and the existing liquidity-ladder calculation are exact. A native portfolio receives only the resulting investable cash. The combined receipt verifies, for each account/currency independently:

`opening cash - modeled liability payments + native trading quote postings = combined closing quote cash`

It also verifies every native asset's posting sum against its ending balance, and refuses negative intermediate asset balances. Modeled liability payments remain an analytical timeline; no actual obligation is paid and no canonical financial reservation is created.

Each account runs an independent portfolio replay. Account cash cannot be lent, pooled or translated to another venue or currency. **Displayed tape capacity is not allocated jointly across account replays.** Two account scenarios can consume the same modeled book in their independent runs. The receipt explicitly labels this `INDEPENDENT_REPLAY_SCENARIOS_NOT_SHARED_MARKET_CAPACITY`; its aggregate fills must not be presented as jointly executable venue capacity.

## Inputs and deliberate bounds

The exact top-level request fields are `schema`, `request_id`, `environment`, `from`, `to`, `resolution`, `strategy`, `mandate`, and `accounts`. Schema is `tradinggym-autonomous-paper-research/1`. `from < to` must be a historical interval of at most 31 days; the chosen fixed bar resolution and total symbols must imply at most 100,000 instrument/bar cutoffs. The request is at most 256 KiB.

The native strategy registry owns configuration validation. Supported IDs are `ema-trend`, `sma-cross`, `sma-reversion`, `donchian-breakout`, and `slow-s1-trend`. The complete explicit strategy configuration and every strategy/symbol hypothesis are registered, retaining account and venue associations even when a native hypothesis identity is shared. These registrations count declared research trials; they do not prove a pre-existing, prospectively frozen trading hypothesis.

The mandate records `owner_id` and `mandate_id`; it is a documentary declaration. Accounts enumerate the scope and allocation permitted for this experiment. There are one through four accounts, each with two through twenty symbols, at most 32 symbol slots altogether. Each account requires `account_id`, `venue`, `quote_asset`, `quote_exponent`, `opening_cash`, `opening_holdings`, `minimum_buffer`, `status`, `access_expires_at`, `symbols`, `liabilities`, `policy`, and `cost`.

Opening holdings must be explicitly `{}`. Nonempty holdings are refused because the native reused replay starts from cash. Native instruments must be stored as spot instruments in the declared venue and quote currency, with explicit quantity/minimum terms covering the whole requested window. Implicit FX valuation, conditional receivables, transfers, leverage, venue stops, and cross-currency funding are outside this request contract. Unsupported fields are refused rather than silently defaulted.

The coordinator supports explicit Wallex or Nobitex market archives. It does not impose a two-asset universe: any supported declared spot symbols with matching native instrument and point-in-time lot terms can be replayed within the bounds. Native snapshots are at most 512 MiB, the selected observation workload at most 200,000 rows and the whole-archive ordering-clock validation for requested markets and rule events at most 2,000,000 non-null values. Generated intents are bounded at 4,096 per account and the final immutable report at 16 MiB. A larger local archive should first be reduced to an explicit bounded adaptation or native research input.

Each liability has `liability_id`, exact positive `amount`, `due_at`, `priority`, and `evidence_ref`. There are at most 32 per account, all due by the replay end. Past-due or unfunded obligations block investment. The conservative reserve policy holds all declared obligations and the buffer for the entire replay, without reinvesting their eventual release. Frozen/unconfirmed accounts and access expiry that fails to cover the replay also block investment.

Cost fields are exact `fee_rate`, `latency_ms`, `max_wait_s`, `max_participation`, and `fee_assumption`. Received-asset fees are mandatory: buys charge base quantity and sells charge quote proceeds, using the native engine. The fee rate is at most 10%, latency at most 60,000 milliseconds, wait 1–600 seconds and participation greater than zero and at most one. These are declared simulation costs and bounds, not measured current account terms.

## Frozen source and recovery

A read-only SQLite backup captures a native market archive, including committed WAL content. The copy is closed, checked, switched to a self-contained journal mode, hashed and published under its content address. Every read captures the bounded artifact bytes, verifies those exact bytes and deserializes them into a private, query-only in-memory SQLite instance implementing the native MarketDB read API. Replacing the artifact path after capture cannot change the consumed source. Source input is frozen before ExperimentRegistry registration and before strategy execution. The registration binds request, source location, source snapshot, strategy/hypothesis mapping, storage namespace and the transitive code/runtime identity.

Before SQL availability or as-of filtering, requested native instrument-spec intervals, quote availability/clock fields and the rule-event ordering timestamps must use the native canonical fixed-width UTC encoding. An alternative timezone string that sorts before its real instant is refused. Recorded receipts and proven event times cannot follow availability. Unknown event clocks remain unknown; this validation does not authenticate source assertions.

An unfinished retry uses that frozen copy and requires the original registered code/runtime identity. It never silently refreshes the original market file or adaptation bundle. Native immutable run-store output can survive an interrupted attempt; recomputing from the same frozen inputs yields the same immutable output. A completed retry returns the committed result. Reusing the request ID for different inputs is refused. Missing or modified frozen snapshot bytes are refused, including on result readback.

The final result and its request/source/report digests are atomically appended to the existing ExperimentRegistry. If a durable result commit succeeds but its acknowledgement is lost, failure handling reads the terminal record before appending anything: it does not claim that a committed result was discarded. This is private deterministic research replay plus one publication. It is not persistent working-account recovery, an OMS saga, a resumable live account, or an installed recurring decision service.

## Adapted local data and causal limits

The independent adaptation loader verifies the out-of-band bundle hash and its derivation. The coordinator accepts only explicit `PAPER_EXECUTION_SCENARIO` bundles with synthetic quotes and `CAUSAL_FROM_KNOWN_AT` calibration. Retrospective calibration, ambiguous alternative scenarios for one venue/symbol, colliding quote availability identities and incomplete account coverage are refused. Requested native taker fees must exactly match the pinned scenario; the coordinator never changes the request's cost to make it fit.

The entire verified bundle, including original research bars and derivation metadata, is retained inside the frozen SQLite artifact. The native read API receives an explicitly labeled synthetic one-level capacity envelope. Each quote keeps `SYNTHETIC_SCENARIO` and `EVENT_CLOCK_UNPROVEN`; quote event and receipt fields remain null. Source receipt clocks remain separately available in the retained bundle. The report states that features are synthetic quote-mid bars, not direct historical L2 or observed order-book evidence.

Price-reference age is enforced again at the native 120-second threshold. An adapter scenario can allow a longer source lag, but the coordinator marks such projected quotes `STALE` and `SOURCE_PRICE_STALE`, so they cannot become bars or fills. This prevents a much later fetch receipt from making an old price fresh. Native quote freshness at the decision clock is also preserved. Hourly source quotes can form targets but be too sparse to supply a fresh strictly prior decision quote; the tested result is `NO_FRESH_PRIOR_QUOTE_AT_BAR_CLOSE`.

Native participation is an additional cap on already capped scenario depth. Nothing reconstructs missing quotes, interpolates a live book, establishes queue placement, proves an empirical fill model, or authenticates fee/lot/venue permissions.

## Executed example and verification

The committed `examples/` files are invented one-minute BTC/ETH OHLCV, an explicit local adaptation request and an autonomous research request. Only the pinned retained November 24 spread/depth aggregate is empirical source material; it is not current market data or evidence of current account fees. All period-end availability, fee, lot, latency and capacity terms are declared scenario assumptions.

The saved `example-receipt.json` records 30 native target events, 7 generated intents and 7 simulated fills: four BTC and three ETH. Opening cash is 1,000 USDT, with 200 reserved for the declared liability, 100 held as a treasury buffer and 700 allocated to the native replay. Independent conservation verifies the ending quote and asset balances. An exact repeated request returned the same immutable result. These execution mechanics provide no profitability or prospective efficacy conclusion.

The focused coordinator suite has 29 passing cases at the implementation pin (12.08 seconds in the recorded run), plus Ruff and C901 maximum-complexity-20 checks. Meaningful regressions cover native WAL snapshots, source removal/change, path replacement after byte capture, conflicting request identity, interruption after native result saving, lost commit acknowledgement, noncanonical future-spec/book/rule clocks, contradictory receipt/proven-event clocks, per-symbol hypothesis census, exact treasury partition and conservation, separate venue/currency cash, hostile Decimal context, actual strategy-generated targets/orders, buy/sell received-asset fees, missing terms, insufficient history, frozen access, adapted fee mismatch, ambiguous/retrospective scenarios, source price staleness, sparse decision quotes, and unchanged earlier decisions when only post-cutoff prices change. Independent review identified the captured-byte and noncanonical-clock defects; both have explicit fixes and retained regressions. Root integration, final independent review and complete CI remain separate receipts.

## Runnable example

From the repository root with `gymctl` installed, first create the verified adaptation bundle:

```bash
gymctl workbench adapt-local-data \
  docs/research/2026-12-09-roadmap-implementation/workers/autonomous-paper/examples/adaptation-request.json \
  --output-root /absolute/path/to/autonomous-example/bundles
```

Pass the returned `manifest_path` and `manifest_sha256` explicitly:

```bash
gymctl workbench autonomous-paper /absolute/path/to/autonomous-example/workbench \
  docs/research/2026-12-09-roadmap-implementation/workers/autonomous-paper/examples/autonomous-request.json \
  --adapted-manifest /absolute/path/from/the/adaptation/receipt.json \
  --adapted-manifest-sha256 THE_RETURNED_SHA256 \
  --store demo
```

For native data, replace the two adapted-manifest flags with `--market-root /absolute/path/to/existing-native-store` and supply a request whose symbols, dates, native terms and cash declarations match that archive. The commands require explicit local inputs and can be used independently; the adaptation command does not need a mounted native market database.

## Remaining work and external qualification

This increment closes a finite strategy-generated, multi-asset, treasury-first research workflow. Broader software still includes persistent canonical paper-account continuation, a recurring decision/recovery service, shared cross-account capacity coordination, nonempty opening portfolios, general asset classes and derivative margin, explicit transfer/FX orchestration in this coordinator, multi-strategy arbitration, broader asset/horizon permissions, and any further operator-facing review workflow demanded by the original mandate. Existing lower-level capabilities are not automatically integrated by this entry point.

Separate factual gates remain: the user's actual local data path and calibration coverage, authentic current venue and account terms, a qualified deployed host, prospective strategy evidence, operational adoption, and explicit live financial authority. The selected owner use case and permission to use ordinary research providers/local adaptation are already resolved; those must not be relabeled as outstanding owner-choice gates. No frozen RL or external-engine adoption conclusion has changed.
