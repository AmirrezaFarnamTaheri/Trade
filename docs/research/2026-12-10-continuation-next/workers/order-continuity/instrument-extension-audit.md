# Native OMS and staged instrument extension audit

Audit source: `fa052d447fbc057517cd88b0b2dd98f192cd12ba`. The subsequent order
continuity implementation starts from combined source
`62bf4c720612502ac493c76bd2c2a7a0f9ad6df1`. Broader currency work is deferred
until the explicit native order lifecycle is coherent; this is a dependency map,
not an implementation or qualification claim.

## Native order behavior already available

`domain/accounting/order_attempt.py` separates order lifecycle, cancellation,
economic fills and settlement. Unknown send/cancel does not permit blind resend.
A known NOT_SENT permits one bounded retry. Cancellation ACK retains the
remaining hold, late fills can follow terminal reporting up to its stated total,
and SETTLED requires exact agreement of terminal and observed filled quantities.
`services/trading/workflow_oms.py` uses native typed admission, fill and residual
posting templates. `tests/test_workflow_oms.py` demonstrates cancellation unknown
through restart, late fills, exact residual release, invalid-observation
quarantine, limit enforcement and settled-sale funding proof.

Before this slice, `services/decision_workflow_simulation.py::_continue_account`
rejects every non-CLOSED order and every unrelated reservation, clearing,
transit or suspense balance. Both supported simulations end fully settled inside
one private replay. `services/persistent_paper_decisions.py` explicitly labels
recovery as `ATOMIC_PRIVATE_PAPER_REPLAY_NOT_EXTERNAL_ORDER_SAGA`. Existing
native machinery is reusable; a persistent cross-revision action interface was
the missing part.

## Broader crypto dependencies

| Current dependency | Exact source | Required extension |
|---|---|---|
| BTCUSDT/ETHUSDT whitelist, USDT6, base8 | `domain/decision_workflow.py` | Bounded explicit instrument contracts, distinct asset scales and metadata identity |
| Opening scope and positions | `domain/persistent_paper.py`, `services/persistent_paper_snapshots.py` | Freeze permitted account instruments/denominations without changing historical openings |
| Base inferred by stripping four characters | `services/decision_workflow_simulation.py`, snapshots | Read the explicit base/quote contract instead |
| Synthetic tick/lot and quote-fee rules | `services/decision_workflow_simulation.py` | Use pinned native `VenueInstrumentRules` and supported fee convention |
| Held assets mapped by adding USDT | `persistent_paper_decisions.py`, `paper_controller_policy.py` | Resolve account instruments; require marks for every held asset |
| Two controller signals and bridge evidence mappings | `domain/paper_controller.py`, `domain/autonomous_paper_bridge.py` | Bounded count follows the declared instrument set |
| USDT treasury and principal budget | Treasury domains/services; controller policy | Common quote can remain USDT for the first stage; different quote requires a separate coherent denomination change |

The repository already has a suitable instrument-reality contract:
`domain/instruments/reality.py::InstrumentRealityBundle`,
`adapters/market_vintages.py::record_instrument_reality` and
`instrument_reality_as_of`, plus
`adapters/instrument_timeline.py::InstrumentRealityTimeline`. These bind
instrument, account tier, status, denomination epoch, base/quote scales,
effective-time and knowledge-time, source reference, and either pinned rules or
an explicitly declared public spot policy. `services/trading/market_workflows.py`
uses them with committed books. `domain/instruments/public_spot.py` checks
published scale/lot/tick/minimum/fee fields against the declared bundle.
`market-paper-terms` in `commands/account_maintenance.py` is currently explicitly
Wallex scoped. `domain/registry.py` is the strategy catalog, not an instrument
registry; `services/rules.py` owns regulation rules rather than asset scales.

The smallest coherent first stage is a bounded set of additional USDT-quoted
spot instruments with explicit pinned scale/rule contracts. Reuse existing
native ledger, OMS, risk and lot machinery. Preserve the legacy BTC/ETH contract
for old states and retries. New account/decision schemas or a versioned immutable
account instrument declaration must bind the contract before using new assets.
Merely enlarging the symbol whitelist would still silently assume base8 and
synthetic tick/lot/fee terms and is insufficient.

Acceptance dependencies include at least a third asset with different base
precision, minimum size/notional and tick; exact buy and partial sell/FIFO;
shared treasury/risk/budget accounting; missing/halted/expired/ambiguous contract
rejection; source revision isolation; and unchanged historical exact retries.

## USDT/TMN stage

`FinancialStore`, `SpotOrderTerms`, `VenueInstrumentRules`, asset scales and
native gross-risk marks are denomination aware already. `AccountDigitalTwin`
supports supplied valuation marks in IRR, TMN, USDT and USD. That capability does
not itself provide a persistent multi-quote execution policy.

The smallest follow-on is a separately declared TMN-quoted PAPER account with
USDTTMN as a native spot instrument, explicit TMN precision and explicit fee
convention. It requires generalizing opening cash, treasury reserve/liabilities,
controller principal budget and reporting to the account's frozen quote asset.
Do not silently treat IRR and TMN as interchangeable. Executing multiple quote
currencies within one USDT-numeraire account requires additional causal FX marks,
cross-quote sizing and risk conversion, fees/rounding and lot-basis attribution;
it is a larger stage.

`tests/test_frozen_spot_settlement.py` covers historical FX batch replay via
`scripts/replay_spot_intents.py` and the older `CashBook`. Those tests are useful
arithmetic precedent, but they do not prove canonical `FinancialStore` FX
continuity. Native USDTTMN should use the existing typed spot admission/fill/
settlement legs, with no second currency ledger. The current liquidity ladder
projects asset-specific accounts and dated transfers read-only; it does not
execute FX or create destination funds.
