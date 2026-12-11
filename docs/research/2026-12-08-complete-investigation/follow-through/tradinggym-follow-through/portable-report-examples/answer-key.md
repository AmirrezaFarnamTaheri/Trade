# Synthetic task answer key

Use this for objective evidence questions, not to impose one unique research choice. No human performance has been measured.

## current-open

All data in this case is synthetic. Claim ceiling is NONE; gate eligible is false.

- Recorded net: `1.08169557 USDT`.
- Valuation: `CURRENT`; mark `2026-10-29T09:11:50.000000Z`; age `10.0` seconds.
- Closed-bar coverage: `12 / 12`; exact share `1`. This does not establish stale-quote or intrabar coverage.
- Base holding: `0.01425818882466281310211946050 BTC`.
- Fee-adjusted bid estimate: `1000.080613872832369942196532 USDT`; status `MODEL_ONLY`; depth validated false. No terminal sale is evidenced.
- Same-asset reference status: `RECORDED_SAME_RUN_REFERENCE`; visible net `1.59632438`. Independent comparison parity is NOT_ESTABLISHED; no uplift claim is supplied.
- Recorded costs: `{"fee_assumption": "fee-in-received-asset", "fee_rate": "0.001", "latency_ms": 500, "max_wait_s": "60.0"}`.

**Decision rationale:** The positive marked net is smaller than the recorded holding reference. Most of the marked surplus disappears in the fee-adjusted bid estimate, while a nonzero base holding remains. A reasonable bounded next task is to verify comparator and exit assumptions on a frozen fixture; profitability or promotion is unsupported.

## current-flat

All data in this case is synthetic. Claim ceiling is NONE; gate eligible is false.

- Recorded net: `0.25154104 USDT`.
- Valuation: `CURRENT`; mark `2026-10-29T09:28:50.000000Z`; age `10.0` seconds.
- Closed-bar coverage: `29 / 29`; exact share `1`. This does not establish stale-quote or intrabar coverage.
- Base holding: `0E-29 BTC`.
- Fee-adjusted bid estimate: `1000.251541040462427745664740 USDT`; status `MODEL_ONLY`; depth validated false. No terminal sale is evidenced.
- Same-asset reference status: `RECORDED_SAME_RUN_REFERENCE`; visible net `-1.22824830`. Independent comparison parity is NOT_ESTABLISHED; no uplift claim is supplied.
- Recorded costs: `{"fee_assumption": "fee-in-received-asset", "fee_rate": "0.001", "latency_ms": 500, "max_wait_s": "60.0"}`.

**Decision rationale:** The paper position is flat (exact base quantity uses scientific decimal notation for zero). This is a completed synthetic workflow example, not independent strategy evidence. Another workflow or accounting trial may be justified; funding or a strategy claim is unsupported.

## stale-cutoff

All data in this case is synthetic. Claim ceiling is NONE; gate eligible is false.

- Recorded net: `0.25154104 USDT`.
- Valuation: `STALE`; mark `2026-10-29T09:29:50.000000Z`; age `610.0` seconds.
- Closed-bar coverage: `30 / 40`; exact share `0.75`. This does not establish stale-quote or intrabar coverage.
- Base holding: `0E-29 BTC`.
- Fee-adjusted bid estimate: `1000.251541040462427745664740 USDT`; status `MODEL_ONLY`; depth validated false. No terminal sale is evidenced.
- Same-asset reference status: `CUTOFF_VALUATION_NOT_CURRENT`; visible net `None`. Independent comparison parity is NOT_ESTABLISHED; no uplift claim is supplied.
- Recorded costs: `{"fee_assumption": "fee-in-received-asset", "fee_rate": "0.001", "latency_ms": 500, "max_wait_s": "60.0"}`.

**Decision rationale:** The cutoff is 610 seconds beyond the last quote; closed-bar coverage is 30/40. A data/valuation repair trial should precede a performance interpretation at that cutoff. The fact that this particular strategy is flat does not repair the missing asset-baseline valuation.

## missing-baseline-lineage

All data in this case is synthetic. Claim ceiling is NONE; gate eligible is false.

- Recorded net: `1.08169557 USDT`.
- Valuation: `CURRENT`; mark `2026-10-29T09:11:50.000000Z`; age `10.0` seconds.
- Closed-bar coverage: `12 / 12`; exact share `1`. This does not establish stale-quote or intrabar coverage.
- Base holding: `0.01425818882466281310211946050 BTC`.
- Fee-adjusted bid estimate: `1000.080613872832369942196532 USDT`; status `MODEL_ONLY`; depth validated false. No terminal sale is evidenced.
- Same-asset reference status: `BASELINE_PROVENANCE_UNAVAILABLE`; visible net `None`. Independent comparison parity is NOT_ESTABLISHED; no uplift claim is supplied.
- Recorded costs: `{"fee_assumption": "fee-in-received-asset", "fee_rate": "0.001", "latency_ms": 500, "max_wait_s": "60.0"}`.

**Decision rationale:** The source fixture deliberately removes the baseline fingerprint and identifies that controlled legacy case in the input hash. Restore or reproduce lineage before treating the asset reference as comparable; its values are withheld rather than invented.

## missing-terminal-mark

All data in this case is synthetic. Claim ceiling is NONE; gate eligible is false.

- Recorded net: `None USDT`.
- Valuation: `UNAVAILABLE`; mark `None`; age `None` seconds.
- Closed-bar coverage: `12 / 12`; exact share `1`. This does not establish stale-quote or intrabar coverage.
- Base holding: `0.01425818882466281310211946050 BTC`.
- Fee-adjusted bid estimate: `None USDT`; status `UNAVAILABLE`; depth validated false. No terminal sale is evidenced.
- Same-asset reference status: `CUTOFF_VALUATION_NOT_CURRENT`; visible net `None`. Independent comparison parity is NOT_ESTABLISHED; no uplift claim is supplied.
- Recorded costs: `{"fee_assumption": "fee-in-received-asset", "fee_rate": "0.001", "latency_ms": 500, "max_wait_s": "60.0"}`.

**Decision rationale:** The fixture deliberately removes the terminal mark and identifies that incomplete-record case in the input hash. Closing equity/net and liquidation are unavailable, while known holdings remain visible. Repair terminal valuation before interpreting a final result.

