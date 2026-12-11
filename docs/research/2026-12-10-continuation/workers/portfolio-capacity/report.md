# Existing portfolios and shared paper execution capacity

## Supported increment

Autonomous research schema `tradinggym-autonomous-paper-research/2` retains the native strategy, portfolio policy, treasury ladder and simulated market-order engine, while supporting explicit opening inventory and one shared execution budget across the declared accounts. Schema `/1` remains the cash-only independent-scenario contract. Existing `/1` records are not relabeled as jointly executable results.

The `/2` request adds this exact field:

```json
"capacity": {
  "mode": "SHARED_BEST_LEVEL_V1",
  "max_participation": "0.5",
  "allocation": "ACCOUNT_SCOPE_PRIORITY_V1"
}
```

The global participation fraction bounds combined gross filled base quantity from every account at each best bid or ask receipt. Each account's existing individual participation cap also applies. The second account receives the original global capacity minus previous gross fills; the residual is not multiplied by participation again. BUY and SELL budgets are separate, as are different venues and symbols. Filled received-asset fees remain in each account's own book and do not replenish gross execution capacity.

All account engines close due bars before any engine sees a new quote. Settlement uses ascending `(venue, account_id, quote_asset)` priority. That choice is deterministic and disclosed; it does not claim fairness and can favor earlier account identities. Source account-array order does not change the simulated account results. Accounts that cannot trade retain their cash/inventory and consume no execution capacity.

This bounded `/2` path permits one quote-currency sleeve per unique venue/account identity. Repeating the same physical account under another quote currency is refused, so opening base inventory cannot be credited twice through duplicate account sleeves. Joint multi-currency/FX account allocation remains a separate integration.

## Opening holdings and valuation

An opening holding is keyed by its base asset and declares `quantity`, `entry_price`, `acquired_at`, `known_at` and `evidence_ref`. Quantity and price are positive exact decimal strings, with at most eighteen fractional places. Acquisition must precede knowledge, and both must be no later than the research start. The selected native market must uniquely identify that base asset in the account's venue and quote currency.

Opening valuation uses the latest qualified book strictly before the start, within the unchanged 120-second freshness boundary. It does not fall back past a bad latest receipt. Missing opening marks produce a specific no-trade result with initial assets retained and valuation unavailable. Missing instrument terms prevent execution. Actual cash remains `start_cash`; `start_equity` separately includes the opening inventory marked at the recorded bid. No synthetic BUY, opening turnover or opening fee is created.

FIFO begins from the declared existing lot. Exact rational cost allocation preserves repeating fractions during partial disposals. Reports retain exact rational cost/PnL fields and disclose any rounding residual in rendered Decimal components. Window PnL subtracts the opening marked equity; the declared historic entry basis and opening unrealized component remain visible. Accounting is still native booked-notional paper accounting, not canonical financial-quanta settlement.

Inherited holdings can be outside the declared weight or cash-buffer policy. Such positions are retained and can reduce, but new BUY exposure is refused while the portfolio is outside those limits. Dated liabilities and the explicit treasury cash buffer are still reserved from quote cash before the trading book is initialized. Existing holdings do not fund liabilities by an assumed sale. An account with zero free quote cash and funded obligations can sell its actual inventory; another account cannot subsidize it.

## Receipt identity and model limits

Within the native archive, duplicate availability timestamps for a selected market are refused as ambiguous. Shared capacity also recognizes provider sequence/connection epoch, or a proven event timestamp when a provider sequence is absent. Re-delivery of one identified receipt cannot renew its consumed budget; conflicting contents under one identity are refused. When neither identity exists, a distinct stored availability snapshot renews the *modeled* budget. This is a declared scenario assumption, not evidence that real market liquidity replenished. The result explicitly records that actual replenishment is unverified.

The shared path supports immediate best-level spot market execution with the existing received-asset fee assumption. It does not claim historical L2 reconstruction, counterfactual price impact, queue priority, live execution, account-wide external-order recovery, leverage, transfers or implicit FX. The native source snapshot and causal adapted source both retain their prior provenance limits. Bounded replay still starts strategies from their native warm-up behavior; opening inventory does not invent past indicator observations.

## Runnable example

`shared-opening-example.json` reuses the already committed minute CSV adaptation example. The prices and opening account facts are explicitly synthetic. Historical Wallex spread/depth files remain calibration inputs; they do not establish current account fee tiers or live fills. From the repository root, create the adapted bundle using `gymctl workbench adapt-local-data` with the earlier `workers/autonomous-paper/examples/adaptation-request.json`, then invoke `gymctl workbench autonomous-paper RUN_ROOT shared-opening-example.json --adapted-manifest BUNDLE --adapted-manifest-sha256 HASH --store demo` using the exact returned bundle path/hash. The new example begins two minutes into the tape so a strictly prior opening mark exists.

## Verification and recoverability

Focused tests cover existing inventory, exact opening basis and partial FIFO disposals, no-trade preservation, zero-cash inventory sales, inherited exposure limits, same-book combined consumption, distinct sides/venues, different individual participation caps, receipt aliases, deterministic account priority and exact result retry. A fault after joint simulated fills is retried against the original frozen snapshot and yields one terminal registration/result pair. Original files may disappear after registration without changing that frozen run.

Every per-account native run identity includes the complete frozen group source digest as well as the full group request. Thus changes in another account's market inputs cannot hide behind an unchanged local market hash. The corrected example was executed on clean source commit `17bd1976ecd17db05414621b43ed1ce0e8e93785`, with twelve and eleven fills across two accounts and thirty-three recorded capacity decisions. Its complete `example-report.json` and source-bound `example-receipt.json` preserve the evidence; every observed gross capacity bound and both account conservation checks passed.

Independent review of the first inventory commit found and reproduced precision, malformed-input and unknown-terms defects. Those have dedicated regressions and were repaired rather than relabeled as acceptance limitations. `checkpoint.md` retains the increment history and observed test commands/results. Root integration owns the autonomous response-schema readback and recoverable job runner; the public response must identify the retained request schema, including `/2`.

This delivery closes finite opening-inventory and modeled shared-capacity software gaps. It does not close the original roadmap's prospective efficacy, private dataset/account facts, installed-host qualification or live financial authority gates, and does not change the frozen RL no-adoption decision or protected 8 February 2027 checkpoint.
