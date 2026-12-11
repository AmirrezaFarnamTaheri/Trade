# Account-bound portfolio horizon scenarios

## Public interfaces

```python
from gym.services.portfolio_horizon_review import (
    assess_portfolio_horizons,
    read_portfolio_horizon_review,
    horizon_activity,
)

receipt = assess_portfolio_horizons(account_root, request, store="demo")
saved = read_portfolio_horizon_review(account_root, receipt["record_id"], store="demo")
```

`horizon_activity(registry, history, at)` is the read-only workspace integration seam. It uses the caller's existing registry and transaction without opening a writer or acquiring another journal lock. `history` contains verified native account records. `at` is a zoned datetime or ISO timestamp. It returns `None` when no review exists; otherwise it returns the verified latest summary with `matches_current_revision`, `freshness`, `fresh_at_inspection` and `observational_only`. Freshness means the saved declarations are within their own validity windows, not that a venue/source was freshly authenticated.

Schema identifier: **`tradinggym-portfolio-horizon-review/1`**. `request.example.json` is a synthetic historical request illustrating this schema. Its timestamps must be replaced by actual current declarations to request a new review. Historical example times are never retimestamped as evidence.

## Strict request schema

All listed fields are required; unrecognized fields fail. JSON integers are native quanta and must remain exact. Decimal strings must remain strings. The request is capped at 128 KiB.

| Field | Contract |
| --- | --- |
| `schema` | Exact schema identifier above. |
| `request_id` | Immutable operation identity within account/store. Conflicting reuse fails. |
| `owner_id`, `mandate_id`, `account_id` | Must match the verified canonical account declaration. They are not authenticated personal authority. |
| `expected_account_revision` | Exact current native revision for a new review; bounded by the shared persistent-account limit. |
| `as_of`, `expires_at` | Zoned timestamps, positive validity interval of at most one day. New cutoff/consumption cannot precede native account or preceding-review availability. |
| `max_mark_age_seconds` | Integer from 1 to 86,400; checked at cutoff and actual consumption. |
| `max_proposal_age_seconds` | Integer from 1 to 366 days in seconds; stale intent remains an explicit waiting item. |
| `minimum_cash_quanta` | Additional declared cash floor applied to native available USDT after native holds have already been excluded. |
| `max_entry_quote_quanta` | Fixed total ENTRY cost budget, including declared fees. |
| `max_gross_exposure_quote_quanta` | Fixed gross noncash exposure limit in USDT6. No model can alter this supplied limit inside a review. |
| `marks` | Zero through 16 unique noncash marks, in the structure below. |
| `objectives` | One through eight unique objective definitions. |
| `proposals` | Zero through 64 unique proposal IDs. |

Budget and quantity integers must be between zero and `10**30`, except ENTRY/EXIT quantity must be positive. Quanta in reports are decimal strings for consumers that cannot represent integers beyond JavaScript's exact integer range.

Each mark has `asset`, `bid_quote`, `ask_quote`, `observed_at`, `available_at`, `source_ref`. Prices are positive exact USDT decimal strings, at most one billion USDT and representable in USDT6; bid cannot exceed ask. Observation must precede availability, which must precede the cutoff. USDT cannot be marked as a noncash asset. Mark/source identities are declarations, not authenticated feed records.

Each objective has `objective_id`, `purpose`, `min_horizon_seconds`, `max_horizon_seconds`, `priority_rank`, `max_entry_quote_quanta`. Purpose is an existing `DecisionContext` purpose: STRATEGIC, TACTICAL, EXECUTION, PROTECTED_HEDGE, LIQUIDITY or RESEARCH. Horizons are elapsed seconds from one minute through 366 days. Each proposal selects one objective explicitly; overlapping objective horizons do not imply interchangeable purpose or netting rights. Priority is a declared rank from 1 through 6, not a native capability grant.

Each proposal has `proposal_id`, `strategy_id`, `objective_id`, `asset`, `signal`, `quantity_quanta`, `fee_quote_quanta`, `horizon_seconds`, `expected_net_wealth_quote`, `observed_at`, `available_at`, `basis`. Signal is ENTRY, HOLD or EXIT. HOLD has zero requested quantity and zero fee. `expected_net_wealth_quote` is a bounded signed decimal string; it is an unqualified scenario estimate. `basis` is a bounded descriptive identity; it does not attest a forecast or source. The caller cannot submit a `qualified`, `admitted`, `live` or financial-authority field.

## Resource and conflict semantics

The service reuses `CapitalArbiter.rank`: declared priority first, then its exact regularized return per locked capital-time score, then deterministic proposal ID. It does not introduce another optimizer. Ranking is based on declared estimates and has no empirical optimality or prospective-value claim.

The available resource is canonical available USDT6 minus the additional declared cash floor. Treasury reserves, other reservations, transit and unsettled cash are excluded. All positive native noncash holdings, including reserved/transit/unsettled holdings, remain in gross exposure. Native treasury liabilities remain protected through their existing holds; liabilities do not offset gross asset exposure. Missing marks make affected exposure unknown and prevent new ENTRY scenarios.

ENTRY requests an initial position, not a target rebalance. If the asset is already held, the service preserves it and assigns no new cash. Repeated proposals for the same asset cannot each consume cash. Opposing or different-quantity intentions for one asset remain `WAIT_CONFLICTING_ASSET_INTENT`; a short-term EXIT cannot silently override a longer-term HOLD. This is an explicit unresolved conflict, not a claim that research priorities determine property or netting rights.

Selections are all-or-nothing scenarios. ENTRY principal is conservatively rounded upward from quantity times supplied ask into a whole quote quantum. Declared fees consume the same cash and entry budgets. Existing noncash holdings are marked at supplied bid, and selected ENTRY principal increases the gross-risk test; proposed EXITs never reduce that risk test. EXIT can reference only available native quantity. Its declared fee requires existing available quote cash. Hypothetical sale proceeds do not fund another proposal before actual native execution and settlement.

For account schema /2, base scales and quote-fee rules come from the frozen shared `InstrumentRealityBundle`/`VenueInstrumentRules` definitions. A six-decimal SOL quantum is not interpreted as BTC8. Expired, halted or unavailable instrument terms block a new movement scenario. A fee declaration below the existing native worst-case partial-fill fee envelope blocks selection. Schema /1 retains its explicitly supported BTC8/ETH8-USDT6 interpretation.

Selection does not establish order feasibility, minimum lot compliance, book depth, fill probability, calibrated impact or venue eligibility. Those remain separate native execution checks. A resource-feasible dust scenario, for example, can still fail actual instrument minimums. No orders, fills, leases or reservations are created.

Outstanding orders, treasury movements, unresolved native registrations, paired-transfer barriers on either account, access restrictions and reconciliation breaks block new movement scenarios. HOLD/repeated ENTRY preservation can still be described. The shared paired-transfer query now accepts an optional historical registry sequence; later settlement cannot erase the earlier barrier from an immutable review.

## Persistence and recovery

The research receipt uses the existing `ExperimentRegistry`; `FinancialStore` remains the only financial authority. It binds the verified account state ID/revision, immutable owner/mandate, exact native balances/treasury/instruments, source report hash and financial head. Publication occurs in a transaction and compares the account state again. An account advance aborts publication and requires a fresh request.

The receipt retains the registry sequence observed before publication and the preceding horizon-review ID. Readback verifies the exact canonical parent at that sequence, reconstructs pending registrations/transfers as they existed then, enforces predecessor chronology, and recomputes the deterministic scenario from the saved request and native account. Rehashing a fabricated allocation is insufficient to make it a valid receipt.

An exact completed request returns its historical result after expiry or later account revisions. It does not refresh its sources or imply current validity. Identical concurrent requests converge on one receipt. A failure after insertion but before commit rolls the receipt back and leaves the canonical account untouched. Read-only retrieval validates an existing journal; an empty/unsupported journal is refused without schema or file initialization.

History is bounded to 1,024 review receipts per account/store; a report is bounded to one MiB. Budget exhaustion preserves exact historical retrieval. No automatic deletion or archival is introduced. The separately delivered account-history migration is independent of this bounded observational history.

## Preserved qualification boundaries

All reports retain `financial_account_updated=False`, `order_submitted=False`, `funded_authority=False`, `strategy_qualification_granted=False`, `promotion_authority=False`, and `scenario_allocations_are_reservations=False`. Original STRAT-04 still requires independently validated streams before general runtime arbitration. RL0/RL1 NO_ADOPTION, external-engine NO_RUNTIME_REPLACEMENT, and the protected February 2027 checkpoint remain unchanged.
