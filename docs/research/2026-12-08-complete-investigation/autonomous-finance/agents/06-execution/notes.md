# Research notes

Independent Phase A. Project and earlier reports UNINSPECTED.

## Phase B observations

- Main and repairs hashes verified and clean. Main cancellation state explicitly separates acknowledgment from terminal/fill/settlement; pure admission advice always has funded_authority=false. Preserve this authority boundary.
- Main simulator already has per-currency balances, received-asset fees, latency receipt selection, depth options, rules, capacity and shared receipts. Passive model uses a displayed queue proxy and scenario assumptions; it is not private queue observation. Its optional crossing non-post-only branch fills full requested size at touch without an explicit depth cap.
- Separate repairs change CashBook.post to finite/nonnegative validation before commit; main still mutates first. Do not mark repairs merged.
- Prior 1.221.0 fee convention mismatch is not intrinsically an engine error: both conventions can be internally conserving, but an adapter must match intended venue semantics. Existing frozen native source hash matches reconstruction; current repair source differs as documented.
- Current Nautilus /latest docs show newer Rust/Python v2 context; repo notes stable Python line1.x. Develop Cargo0.70.0 is a Rust workspace declaration, not a Python release. Licensing declarations also differ by pinned component (older wheel LGPL-3.0-or-later; current develop LGPL-3.0-only; optional HyperSync MPL-2.0).
- Hummingbot legacy paper-trade docs do not imply V2 controllers accept paper connectors; current quickstart says unsupported. Older Gateway page and newer connector page describe different migration stages.
- Freqtrade candle fills without slippage and LEAN pre-built complete fill assumptions are explicitly documented, so neither should certify queue/partial-fill execution.
- A broker FAQ still returns obsolete three-business-day settlement wording. Excluded from settlement evidence; used SEC current scoped T+1 guidance instead.
