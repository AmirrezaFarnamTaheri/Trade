# Recurring canonical PAPER controller

Base: `f3f5fefdf7c093f0b9199f065af21ec8450255c4`.

Implementation in progress. The controller will acquire new immutable local producer envelopes, retain their original clocks and native evidence references, and continue the existing canonical account. The selected source is an explicit local inbox, suitable for an independently permitted provider or data-adapter process. No network trading or venue credential is introduced.

Each cycle will retain its exact input, native expected revision, decision identity and terminal receipt. Account-wide rolling principal-notional and decision budgets will include existing manual/bridge decisions. Atomic native promotion remains the financial authority. A declared entry/exit mode will preserve existing positions on HOLD and repeated ENTRY; EXIT is an explicit zero target. These declarations do not establish strategy efficacy or venue qualification.

Recovery tests will inject interruption before and after the canonical commit and delivery. The original 128-account-revision ceiling, freshness checks, ledger guards and protected roadmap qualification decisions remain active.
