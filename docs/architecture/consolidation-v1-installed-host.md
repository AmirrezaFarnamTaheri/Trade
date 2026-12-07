# V1: multi-venue invariants and the installed-host status

**Status: design checks done, installed host blocked, no running entry point yet.** V1 keeps qualification
open because the protected paths have no installed-host receipt and the owning components are not wired
into a live caller.

## 1. Register rows this task owns

The plan's consolidation register assigns three rows to V1:

| Register row | What it asks for |
| --- | --- |
| Allocator budgets, treasury projections, venue constraints, existing order reservations | Test competing proposals and conflicting snapshots |
| Multi-venue transfers, reservations, treasury, ownership records | Test duplicates, delayed credit, currencies, aborted transfer, fees once, and attempted spend before settlement |
| Python paper authority, Rust submit/cancel/STOP, broker settlement and credentials | Trace the installed process and verify actual protected behavior under the applicable protocol |

## 2. Invariants exercised

`tests/test_multi_venue_invariants.py` — **7 passed** — goes through `VenueOwnershipLedger` and
`evaluate_treasury_state`, the components that own each rule.

| Invariant | Test | What it proves |
| --- | --- | --- |
| Similar names stay distinct | `test_similar_venue_and_account_names_stay_distinct` | `wallex` vs `wallex2` / `wallex-2` / `walle` / `Wallex` hold separate balances; a stranger venue can neither spend nor sell, and the treasury reports a zero spendable key rather than merging the two |
| Headroom is consumed once | `test_one_transfer_consumes_source_headroom_once` | A second transfer of the same size is rejected for insufficient source; replaying the same transfer identity raises `TRANSFER_ALREADY_RECORDED` instead of debiting twice |
| Funds in transit are spendable nowhere | `test_funds_in_transit_are_spendable_nowhere` | The source is debited, the destination cannot sell against an unsettled credit, and the venue total is unchanged across settlement |
| Competing proposals cannot spend one unit twice | `test_treasury_never_plans_more_than_the_source_surplus` | Two deficits competing for one surplus plan exactly 2,000,000 quanta including both fees; the unfundable remainder appears in `unmet_needs` instead of being invented |
| Frozen and in-transit balances stay out of spendable | `test_treasury_keeps_in_transit_and_frozen_balances_out_of_spendable` | A `FROZEN` status and an `ASSET_IN_TRANSIT` row both land in `restricted_by_status` with a zero spendable budget; only the locally reducible venue is closable |
| Currencies do not cross-fund | `test_a_deficit_in_one_currency_is_never_funded_from_another` | A USDT surplus plans no transfer for a USDC deficit; the need is recorded as unmet with one budget request |
| Fees and scale conversions reconcile per asset | `test_fees_and_scale_conversions_reconcile_in_each_asset` | Two atomic exponents (USDT at 6, USDC at 2) each lose exactly their own fee, and the total holds across settlement |

`tests/test_paper_pilot_statement_and_venue_ownership.py` already covers the remaining cases in the same
register row: a sale cannot consume inventory held at another venue, a rejected transfer returns home, two
orders cannot reserve the last unit, and a venue scope is reported per asset and venue.

## 3. What is not established

1. **No running caller.** `grep` over `src` finds `begin_transfer`, `settle_transfer`,
   `reject_transfer`, `VenueOwnershipLedger(` and `evaluate_treasury_state(` **only as definitions** —
   nothing in the running system invokes them yet. The invariants are exercised through the code that
   owns the rule, but that code is not on a live path, so this is a design check rather than an
   installed behaviour.
2. **The native build cannot be recorded.** `cargo` and `rustc` are **not installed** on this host, so the
   pinned native binary cannot be built and no build, toolchain or fixture result can be stated.
3. **The installed paths are untraced.** Submit, cancel, settlement, restart and emergency STOP on a real
   host need the owner-supervised protocol. Paper tests, native unit tests and an executor service status
   are explicitly **not** an installed-host pass.

## 4. Retirement decisions

- **Multi-venue transfers and ownership (register row 40):** there is one implementation of each rule in
  `src`. Nothing is retireable, and no retirement record is invented here.
- **Treasury projections (register row 37):** `evaluate_treasury_state` is the only planner; the paper
  reservation path remains the authority for spendable state, as the register requires.
- **Protected execution (register row 47):** unchanged. Python still hands off at the executor contract;
  nothing here moves that boundary.

## 5. Blocked subcheck, stated exactly

`V1.2 — installed submit, cancel, settlement, restart and STOP`: **blocked**, missing the Rust toolchain
(`cargo` not found on PATH) and the owner-supervised installed-host protocol. A valid receipt for this
subcheck cannot be produced from this checkout.
