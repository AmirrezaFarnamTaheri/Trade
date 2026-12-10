# Opening portfolios and shared capacity — implementation checkpoint

Base: `559e7028f59c6a532f9088ca4ccf4a2e898b22a3` (the approved evidence tree).

The next finite implementation has two increments. First, the existing native portfolio replay receives explicit initial inventory with declared entry basis and evidence clocks. Opening equity must use fresh strictly prior venue marks; inventory is not cash and initial holdings are not fabricated fills. Second, autonomous schema `/2` coordinates native account engines on one chronological quote stream and debits a shared per-receipt, per-side venue capacity budget. Schema `/1` keeps its cash-only, independent-account behavior.

Account books, fees, treasury reserves and account-access decisions remain separate. Priority is a declared deterministic ordering of venue/account/currency scope, not a fairness claim. No source establishes current venue capacity, private balances, live orders, installation or prospective efficacy.

First increment implemented: `portfolio(..., opening_holdings=...)` accepts up to twenty declared base-asset lots with quantity, entry price, acquisition time, knowledge time and evidence reference. It requires the latest fresh strictly prior qualified book mark, seeds the actual account inventory and strategy position context, and retains economic dust. Explicit `start_equity` includes the marked opening inventory while `start_cash` remains cash. FIFO accounting starts with an opening lot, not an invented BUY; window attribution subtracts the opening marked value and separates the opening unrealized basis.

Validation: 117 focused opening-inventory, portfolio, performance, policy, canonical-audit and existing autonomous tests passed in 9.52 seconds on Python 3.12.16 with the unchanged locked dependencies. Changed-source Ruff passed; the repository complexity ratchet reported zero functions above twenty and zero problems. The tests include inventory-only sales, no-trade dust preservation, causal/no-fallback opening marks, false/future basis inputs and unchanged existing autonomous behavior. The first run exposed scientific notation in a small internal cost; fixed by serializing that exact internal amount as a plain decimal.

Next: coordinate autonomous `/2` account engines on one shared chronological tape with actual aggregate fill-capacity consumption; `/1` remains unchanged. This first increment does not yet claim cross-account execution sharing or expose nonempty holdings through the autonomous request validator.
