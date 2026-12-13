# Versioned canonical spot instruments

The account and decision `/2` schemas carry immutable declared instrument
contracts. They reuse `InstrumentRealityBundle`, `VenueInstrumentRules`, the
native feasibility engine, `FinancialStore`, `WorkflowOMS`, capital leases and
FIFO lot accounting. An account supports up to sixteen distinct USDT6-quoted
spot assets with their own base scales, lot steps, price ticks, minima, fees and
effective/knowledge windows. This is an explicit PAPER declaration; its source
reference is not evidence of an authenticated exchange fee tier.

Account `/1` and decision `/1` retain their original BTC/ETH behavior. Opening
and decision `/2` requests include the exact same `instruments` list; a new
operation cannot replace its account's instrument, scale, fee or source facts.
Halted, future, expired, ambiguous or missing contracts are rejected before
financial registration. Current quotes must use the contract's fee and quantity
precision. Availability is checked at the decision and native receipt clocks;
the bounded immediate simulation also requires terms through its settlement.
An admitted durable order retains its original terms for subsequent observations.

The existing `paper-account-init`, `paper-account-decision`, `paper-order-action`
and isolated paper workflow entrypoints accept the versioned requests. Verified
account responses carry the original `/2` declaration for inspection. Legacy
requests and stored historical retry results are unchanged.

Verification uses public account and order APIs with a six-decimal SOL fixture,
including exact buy/sell fees and cost basis, partial/late fills, cancellation,
settlement, treasury preservation, opening inventory, exact historical retries,
and invalid contract rejection. Synthetic fixtures explicitly label the rule
source. New tests first failed on the unsupported account contract before the
implementation. The independently worked round-trip loss for 4.02 units at a
100/99 book and 0.1% fees is 4.819980 USDT.

This increment does not implement multi-quote sizing, FX conversion, equities,
corporate actions, debt, derivatives, margin, DeFi settlement, or authenticated
venue execution. Native market-producer/controller schemas retain their original
instrument scope until their versioned producer contracts are extended and
validated. These remain separate software requirements.
