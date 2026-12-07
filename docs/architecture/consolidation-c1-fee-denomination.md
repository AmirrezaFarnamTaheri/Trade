# C1 follow-up: one fee denomination for the paper pilot

Status: **implemented and measured in this checkout.** Scope: `domain/venue_contracts.py`,
`commands/paper_pilot.py`, three test files, this note. No statement contract was redefined and no
fallback numbers were kept. The two things this note used to list as open — a complete fee figure on
a venue that debits the base, and the two test files that still pinned the pre-C1 arithmetic — are
both done and measured below.

## The disagreement

`domain/venue_contracts.py:27` documents `fee_in_received_asset` as *"True on Wallex spot (base
debited on BUY, quote debited on SELL)"* and both Wallex `FeeSchedule` constructors set it to `True`
(`:169`, `:205`). `domain/execution/feasibility.py` already had the vocabulary —
`rules.fee_mode in {"quote", "received", "third_asset"}` (`:173`) with the `"received"` branch for a
BUY (`:216`, `:314`) — and the replay arm honours it
(`HistoricalPortfolioLedger(..., fee_in_received_asset=True)`).

The pilot ignored its own contract: `commands/paper_pilot.py` hardcoded `fee_mode="quote"` when
building `VenueInstrumentRules` (before this change: `:177-179`), computed the fee as a quote amount
over the notional (`:119` as it then stood, `ceil_fraction(notional * taker_fee_rate)`) and declared
`SpotFill(..., QUOTE, fee)` (`:120`). A Wallex BUY therefore took its fee out of the wrong asset,
and `run_receipt`'s reconciliation (`:193-200`) could not have noticed: it summed only QUOTE
`EXPENSE_FEE`, so the two sides agreed by construction.

## What changed

| Path | Change |
|---|---|
| `domain/venue_contracts.py` | new `venue_fee_mode(venue, *, quote_asset="USDT")` (`:216`). It reads the **declared** schedule (`_DECLARED_FEE_SCHEDULES = {"wallex": wallex_l1_fee_schedule}`, `:213`) and returns `"received"` when that schedule's `fee_in_received_asset` is true. A venue with no declared schedule returns `"quote"`, and the docstring says that is the conservative default of the existing contract, **not** a claim about the venue. No second boolean was introduced. |
| `commands/paper_pilot.py` | `run_receipt` derives `fee_mode = venue_fee_mode(venue, quote_asset=QUOTE.asset)` (`:207`) and passes it into `VenueInstrumentRules` (`:208-210`). `_order` charges a BUY whose `fee_mode == "received"` in **base**: `ceil_fraction(Fraction(qty) * taker_fee_rate)` per fill, `fee_scale = BASE` (`:121-133`); every other case stays a quote amount over the notional. The synthetic balance the reconciliation compares against is split per asset (`:149-156`). |
| `commands/paper_pilot.py` | reconciliation is per asset: `_posted_fees(snapshot, scale)` (`:250`) is consulted once for QUOTE (`:229`) and once for BASE (`:230`), and each is compared only with the summed fee in that same asset (`:224-234`). Order rows expose `fee_asset`, `fee_quanta`, `fee_quote_quanta`, `fee_base_quanta`; non-settling outcomes carry the same keys with zero (`_no_fee()`, `:164`). |
| `commands/paper_pilot.py` | **new** `FEE_VALUATION_RULE` (`:62-66`) and `_fee_valuation(...)` (`:256`), returned as `result["fees"]` (`:246`). Adds `posted_fees_quote`, `posted_fees_base_quanta`, `posted_fees_base_asset`, `posted_fees_base_quote_quanta`, `posted_fees_total_quote`, `valuation_mark_quote`, `valuation_rule`. `statement(...)` is untouched. |
| `tests/test_paper_fee_denomination.py` | 6 tests (was 5): the fee block is pinned on the Wallex, undeclared-venue and zero-rate cases, plus one new test where the rounding rule actually bites. |
| `tests/test_paper_pilot_completion.py` | the CLI and the interrupted-retry cases now also pin `fees.posted_fees_total_quote` / `fees.posted_fees_base_quanta`. |
| `tests/test_replay_forward_fill_parity.py` | re-pinned as a **MATCH** on denomination, cash, holdings and fee value; the cross-path table is completed (no row deleted) and the fee total is now asserted against the replay ledger's own quote-equivalent total. |

Two semantics worth naming precisely:

- **`fee_quanta` on an order row is now the fee in its own `fee_asset`** (all fills of one order
  share one fee asset), not always a quote amount. The per-asset split is explicit
  (`fee_quote_quanta` / `fee_base_quanta`), so nothing adds base and quote quanta together. This is
  what keeps `tests/test_paper_fill_policy.py:114` ("the ledger's `EXPENSE_FEE` total equals the sum
  of the order fees") true, rather than quietly breaking it.
- **`statement(...)` is unchanged.** `posted_fees_quote` is still `QUOTE.amount(posted_quote)` with
  `posted_quote` the QUOTE `EXPENSE_FEE` total, so it **under-reports total cost on a venue whose BUY
  fee is debited in base**. That is now stated where a reader meets the number, instead of being a
  caveat in a design note: the complete figure lives beside it in `result["fees"]`, whose
  `posted_fees_quote` member is the *same* value, not a re-derivation.

## The complete fee figure (`result["fees"]`)

Reported per receipt, never per order, and never posted to the journal — valuation changes no
`EXPENSE_FEE` row, which is why the per-asset identity above stays exact:

| Field | Meaning |
|---|---|
| `posted_fees_quote` | The quote `EXPENSE_FEE` total, as a USDT string. Byte-identical to `statement["posted_fees_quote"]`. |
| `posted_fees_base_quanta` | The base `EXPENSE_FEE` total in **base quanta** (integer, 8 dp BTC here), unvalued. |
| `posted_fees_base_asset` | `"BTC"` — the asset those quanta are denominated in. |
| `posted_fees_base_quote_quanta` | That base fee valued in **quote quanta** (integer, 6 dp USDT). |
| `posted_fees_total_quote` | `posted_fees_quote + posted_fees_base_quote_quanta` as a USDT string. |
| `valuation_mark_quote` | The receipt's own `mark` — the price used for the valuation, and the same observation `nav_marked` uses. |
| `valuation_rule` | The rule below, so the number travels with its provenance. |

**The rounding rule, exactly.** The base fee is worth

```
posted_fees_base_quanta / 10**BASE.atomic_exponent * mark      (quote units)
```

and that product is rounded **up (ceiling)** to the quote asset's smallest quantum, `1e-6` USDT
(`QUOTE.atomic_exponent`). Concretely:
`base_value_quanta = ceil_fraction(Fraction(posted_base) * Fraction(mark) * Fraction(10**6, 10**8))`,
and the total is `QUOTE.amount(posted_quote + base_value_quanta)` — an exact integer count of quote
quanta, so the string has no lost digits.

Why up and not half-even or down: every fee this pilot charges is *already* ceiling-rounded to the
debited asset's quantum, per fill (`ceil_fraction` in `_order`). A cost figure that rounded the
valuation down could report a total smaller than one whose components the ledger really posted; the
ceiling can be wrong only in the direction that does not hide cost. The error is bounded by one quote
quantum (`0.000001` USDT) — four orders of magnitude below `build_statement`'s `0.01`
`reconciliation_tolerance_quote`, so it can never flip `reconciliation_state`.

Why the mark and not a fill price: the mark is the only price the receipt carries for the base asset,
and it is the same observation `nav_marked` values the holding with, so the fee and the book it was
taken from agree. It is not invented — `_price(payload["mark"])` rejects a missing, non-finite or
non-positive mark, so **no case exists here in which a valuation would have to be refused**. The base
quanta are exposed unvalued anyway, so a reader with a better price (a fill price at the fee's own
instant, a later mark) never has to use this one and is never blocked by its absence.

## Measured before and after

Same commands, same fixtures, current working tree (`run_receipt` called directly, fresh ledger per
case, fee rate 0.001, `EXECUTABLE_BID_ASK` default policy, observation == receipt time).

**Wallex demo fixture** (`_demo` declares no `venue`, so it resolves to the pilot's scope venue,
`wallex`; BUY 2 BTC @100, SELL 1 BTC @110, mark 110). The first three rows are the C1 change; the
last block is this follow-up:

| Field | Before C1 | After C1 | After this follow-up |
|---|---|---|---|
| BUY fee | `200000` quanta **USDT** (0.2 USDT) | `200000` quanta **BTC** (0.002 BTC) | unchanged |
| SELL fee | `110000` quanta USDT (0.11 USDT) | `110000` quanta USDT | unchanged |
| ledger `EXPENSE_FEE` | `{USDT: 310000}` | `{BTC: 200000, USDT: 110000}` | unchanged (valuation posts nothing) |
| `cash_quote` | `909.690000` | `909.890000` | unchanged |
| BTC units | `1` | `0.998` | unchanged |
| `nav_marked` | `1019.69000000` | `1019.67000000` | unchanged |
| `statement["posted_fees_quote"]` | `0.310000` | `0.110000` | `0.110000`, byte-identical to `fees.posted_fees_quote` |
| `fees.posted_fees_base_quanta` | — (did not exist) | — (not reported) | `200000` |
| `fees.posted_fees_base_quote_quanta` | — | — | `220000` (0.002 BTC × 110, already a whole quantum) |
| `fees.posted_fees_total_quote` | — | — | `0.330000` |
| reconciliation | `RECONCILED` | `RECONCILED` (per asset) | `RECONCILED`, per asset, unchanged |

The C1 move is fully accounted for: cash rises by the 0.20 USDT the BUY no longer pays, holdings
fall by 0.002 BTC (0.22 USDT at the 110 mark), and the 0.02 difference in marked NAV is exactly
`0.002 * (110 - 100)` — the base fee priced on the fill, not on the notional.

The new total is **not** the pre-C1 `posted_fees_quote` and should not be read as one: `0.33` vs
`0.31`, and the `0.02` gap is that same `0.002 * (110 - 100)` — the old figure priced the fee on the
100-ask notional, the new one values the base fee at the 110 mark. The cross-check that the money is
the same: `0.002 BTC` left the wallet, worth `0.22` at the mark, and `0.11` in quote left on the
SELL; `0.33` is what the receipt cost at its own mark.

**The rounding rule, measured where it bites** (same fixture, `mark: "110.0000001"`): the exact
product is `220000.0002` quote quanta, so `fees.posted_fees_base_quote_quanta == 220001` and
`fees.posted_fees_total_quote == 0.330001`; the ledger still posts only `{BTC: 200000, USDT: 110000}`.
Pinned by `test_the_quote_total_rounds_the_base_fee_up_to_the_quote_quantum`, which also asserts
`exact <= total < exact + 1e-6`, i.e. the rule never understates and never overstates by a quantum.

**A venue with no declared schedule (`venue: "nobitex"` on the same fixture): unchanged**, because
`venue_fee_mode` returns `"quote"` for it: fees `[200000, 110000]` USDT, `cash_quote 909.690000`,
`nav_marked 1019.69000000`, `posted_fees_quote 0.310000`, and the new block collapses onto it —
`posted_fees_base_quanta 0`, `posted_fees_total_quote 0.310000`.

**Zero fee rate on the Wallex fixture: unchanged and clean** — `fee_quanta [0, 0]`, no `EXPENSE_FEE`
posting at all, `cash_quote 910.000000`, BTC `1`, `nav_marked 1020.00000000`,
`posted_fees_total_quote 0.000000`.

## The previously pinned pilot numbers

`docs/architecture/consolidation-a1-a2-inventory.md:133` pins the real C3 receipt at
`posted_fees_quote 9.508608`, `nav_marked 9990.329392`. **Re-measured again for this follow-up and
still unchanged.** The receipt's payload (`data/paper-pilot/inputs/2026-12-04.json`) was replayed
through the current `run_receipt` into a scratch directory (read only on `data/`):

| Field | Pinned / before | Now |
|---|---|---|
| `fees.posted_fees_quote` | `9.508608` | `9.508608` |
| `fees.posted_fees_base_quanta` | — | `0` |
| `fees.posted_fees_total_quote` | — | `9.508608` (no base leg, so the complete total is the quote total) |
| `cash_quote` | `481.883392` | `481.883392` |
| `posted_fees_quote` | `9.508608` | `9.508608` |
| `nav_marked` | `9990.329392000` | `9990.329392000` |
| reconciliation | `RECONCILED` | `RECONCILED` |

The ledger itself is untouched: the fresh replay's `ledger_postings` totals per account class/asset
and its transaction count are **identical** to the saved
`data/paper-pilot/slots/2026-12-04/ledger.sqlite3` (read via `mode=ro`): `EXPENSE_FEE USDT 9508608`,
`ASSET_AVAILABLE BTC 18000000`, `ASSET_AVAILABLE USDT 481883392`, `7` transactions.

The reason is the venue: that receipt is `"venue": "bybit"`
(`data/paper-pilot/inputs/2026-12-04.json:31`), and `venue_contracts.py` declares no bybit schedule,
so its fee mode stays `"quote"`. What changed for that slot is **additive only**: a re-run today
produces a `fees` block that the stored `result.json` does not contain (that file predates both the
fill-policy fields and the per-asset fee fields), and slot results are durable — `JobResults.deliver`
resumes the committed result rather than recomputing, so the stored file was *not* rewritten and
nothing under `data/` was written by this change.

Note for whoever repeats this: `data/live/slots` does not exist here, but the pilot's own cohort
does — `data/paper-pilot/slots/2026-12-04/` holds `ledger.sqlite3` and `result.json` with the pinned
statement, and the accepted payload is archived at `data/paper-pilot/inputs/2026-12-04.json`. Both
files were read only; all measurement runs wrote into scratch directories, never into `data/`.

## Tests re-pinned in this change

- `gym-core/tests/test_paper_fee_denomination.py` (new file from C1): the Wallex, undeclared-venue
  and zero-rate cases now also pin `result["fees"]`, and one new test pins the ceiling rule at a mark
  where the product is not a whole quote quantum. 6 tests, `6 passed`.
- `gym-core/tests/test_paper_pilot_completion.py`: the CLI case (`:45-46` / `:50`) and the interrupted
  retry (`:85`) were pinned to the pre-C1 arithmetic (`909.69` / `1019.69` / `0.31`); they now pin
  `909.89` / `1019.67` / `0.11` and also `fees.posted_fees_total_quote 0.33` (`:58`, `:88`) and
  `fees.posted_fees_base_quanta 200000`. 7 tests, `7 passed`.
- `gym-core/tests/test_replay_forward_fill_parity.py`: `:234-254` used to assert a divergence
  ("DIFFERS BY DESIGN") between a forward quote fee and a replay base fee. That divergence is
  **closed**, so the test now asserts the match and says why in its own words: both paths derive the
  fee asset from the venue contract, so the fee asset, the fee amount, the cash movement and the
  ending holding are equal, and the forward's new `posted_fees_total_quote` equals the replay
  ledger's `total_fees_quote_equiv` (0.2) because this fixture's mark and the replay's fill price are
  the same 100. The two remaining declared differences are the ones that are really there: the
  forward records `unfilled_quanta` and the replay clamp drops it, and only the forward declares its
  fill rule with a digest. The cross-path table in the module docstring was completed (a `fee asset`
  and a `fee in quote` row added, the closed rows marked closed); no row was deleted. In the
  cap/price-divergence test the forward's own total is pinned at `0.1` (0.001 BTC at the mark) and
  used in the cost reconciliation instead of a locally multiplied literal. 3 tests, `3 passed`.

## Verification

| Check | Result |
|---|---|
| `pytest tests/test_paper_fee_denomination.py` | `6 passed` (was 5) |
| `pytest tests/test_paper_pilot_completion.py` | `7 passed` (was `2 failed` before the re-pin) |
| `pytest tests/test_replay_forward_fill_parity.py` | `3 passed` (was `1 passed, 2 failed` before the re-pin) |
| `pytest tests/test_paper_fill_policy.py` | `13 passed` |
| `pytest tests/test_pilot_slot_publication.py` | `9 passed` |
| all five files together | `38 passed` (was 37; the extra test is the rounding-rule case) |
| `ruff check` on `paper_pilot.py` and the three test files | `All checks passed!` |
| read-only replay of `data/paper-pilot/inputs/2026-12-04.json` | pinned statement numbers and ledger postings identical (table above) |

The full suite was not run: other agents were editing `scripts/compare_replay_parity.py` and
`adapters/segments.py` in the same tree.

New test coverage:

| Test | Pins |
|---|---|
| `test_the_venue_contract_decides_the_fee_mode` | `wallex_l1_fee_schedule("USDT").fee_in_received_asset` → `"received"`; `WALLEX` too; undeclared venue → `"quote"`; empty → `"quote"` |
| `test_a_wallex_buy_charges_its_fee_in_base` | BUY `fee_asset BTC`, `fee_base_quanta 200000`, quote 0; SELL still USDT `110000`; ledger `{BTC: 200000, USDT: 110000}`; `cash_quote 909.89`, BTC `0.998`, `nav_marked 1019.67`, `posted_fees_quote 0.11`; and `fees`: quote `0.11` (identical to the statement), base `200000`, valued `220000` quanta, total `0.33`, mark `110`, rule present |
| `test_the_quote_total_rounds_the_base_fee_up_to_the_quote_quantum` | mark `110.0000001`: `220001` quote quanta, total `0.330001`; `exact <= total < exact + 1e-6`; ledger still posts nothing new |
| `test_a_venue_without_a_declared_schedule_charges_in_quote` | nobitex keeps `{USDT: 310000}`, `909.69 / 1019.69 / 0.31`; `fees` base 0 and total `== posted_fees_quote == 0.31` |
| `test_reconciliation_is_per_asset_and_exact` | reported quote/base fees equal the ledger's quote/base expense, the two totals differ, and `fees` re-derives nothing: total `== quote + base_quanta * 1e-6` |
| `test_a_zero_fee_rate_leaves_balances_unchanged` | no fee, no `EXPENSE_FEE` row, `910 / 1 BTC / 1020`; `fees` base 0 and total `0` |

## Follow-up

1. ~~**Give `posted_fees_quote` a declared base-fee valuation**~~ — **done in this change.**
   `result["fees"]` carries `posted_fees_base_quanta` (unvalued) and `posted_fees_total_quote`
   (quote leg + the base leg valued at the receipt's own mark, ceilinged to the quote quantum, rule
   in `FEE_VALUATION_RULE` and in `_fee_valuation`'s docstring), and `statement(...)` was not
   redefined. No case needed a refused valuation because a receipt without a usable mark is already
   rejected before the fee block is built; the unvalued quanta are reported regardless so no reader
   is forced onto this mark. What this deliberately does **not** do: change how the desk and the
   projections consume the figure (next item), and pretend the mark is a fee-instant fill price.
2. **Still open — sweep the readers that assume a quote-only fee.** Every consumer of
   `statement["posted_fees_quote"]` (e.g. `services/trading/desk_projections.py:366`) still sees the
   quote leg alone, and `run_receipt`'s `fees` block is not yet carried into `latest.json`'s desk
   projection (the desk reads `generation` + `statement`, not `fees`). Likewise every consumer of an
   order row's `fee_quanta` must know it is asset-local. Those files are outside this change's write
   boundary and were not touched; until they read `fees.posted_fees_total_quote`, a base-asset fee
   is under-reported exactly as before on those surfaces.
3. **Re-run the C1/A2/C3 fixtures** (`scripts/build_pilot_receipt.py --run`, the `astra-paper` C1
   replay) on a Wallex-venue receipt: the replay arm and the pilot now agree on denomination *and* on
   a quote-equivalent fee total when the mark and the fill price coincide, so the remaining parity
   question is quantity/price/cap, not the fee asset. The bybit C3 receipt was re-verified here.
4. **Declare real schedules for bybit/nobitex/abantether** (with an observed structured-fee vintage)
   before their fee mode can be claimed. `venue_fee_mode` is the one place to extend; it must not be
   duplicated as a hardcoded boolean at a call site. Until then those venues report `base 0` and a
   total equal to the quote leg — which is honest, but rests on the conservative default rather than
   on a declaration.
5. `venue_fee_mode` builds the schedule per call (it carries an `observed_at`), which is fine for the
   pilot's one call per receipt but is not a per-order hot path — cache it if a caller needs it there.
