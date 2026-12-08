# Adapter scope and setup attempts

The trace, oracle and acceptance criteria were frozen before the first native/external execution. No frozen file was changed while implementing adapters.

- Native uses the real SharedMarketReceipt -> market_order -> CashBook path. The harness keeps the submitted parent intent between data receipts; that harness state is not a native persistent order journal. A pre-latency receipt produces a real NO_QUALIFIED_QUOTE attempt; the later receipt is evaluated by the same real component. Native asynchronous limit/cancel state is explicitly unsupported by this selected atomic component.
- External uses NautilusTrader 1.221.0 BacktestEngine with actual L2 snapshot deltas, cash account, IOC market or GTC limit orders, built-in quote-currency MakerTakerFeeModel and explicit 500ms insertion/cancellation delays. There is no custom fill or fee model.
- First setup attempt failed before simulation because BookOrder was imported from model.book; the pinned source shows it belongs to model.data. Second attempt executed but output serialization incorrectly assumed is_filled; this was changed to the pinned OrderStatus.FILLED enum. Both failures are retained in raw/*-attempt*.log. Neither changed any trace, oracle, fee, timing or acceptance criterion.
- Reset is tested as a reset/replay, and streaming as in-process continuation. Neither is represented as a process-crash or durable recovery test.

Final driver permits GYM_PYTHON/GYM_SOURCE overrides for reproduction; defaults are the same paths used in the authoritative batch. This changes configuration plumbing only.
