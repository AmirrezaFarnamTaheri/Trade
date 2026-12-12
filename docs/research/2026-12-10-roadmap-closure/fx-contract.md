# W07: explicit multi-currency liquidity scenarios

This increment extends the existing read-only dated liquidity ladder, not the
native PAPER financial journal. It closes the scenario gap for explicitly quoted
currency conversions between denomination nodes of one owner and scoped account.

`tradinggym-liquidity-ladder/1` retains its existing request and response shape.
`tradinggym-liquidity-ladder/2` accepts the optional `conversions` array, in addition
to the original accounts, liabilities, receivables and transfers. Each conversion
has a unique `conversion_id`, source/destination node and exact scale, declared
owner, source principal and fee quanta, destination fee quanta, positive integer
`rate_numerator` and `rate_denominator` (destination units per source unit),
`max_source_quanta`, quote observation/knowledge/expiry times, send/arrival time,
rights expiry, and separate quote/rights evidence references. Both amount scales
are bounded to 0..18 decimals; integer terms and positive net proceeds are bounded.

The result uses exact integer arithmetic: destination gross quanta are
`floor(source_quanta * rate_numerator * 10**destination_exponent /
(rate_denominator * 10**source_exponent))`. Destination fee is subtracted; source
fee is added to the debit. No implicit inverted quote, mark-to-cash conversion,
third-party owner pooling, cross-venue movement or reuse of one finite quote is
allowed. A quote known after the scenario cutoff is rejected before projection.
Expired rights/quote, inadequate accessible cash, quote capacity, or unavailable
source/destination access leave both balances unchanged. Credits arrive only at the
declared settlement time. Due obligations and minimum buffers take priority over
outgoing movements; simultaneous outgoing conversions and transfers are sorted by
unique movement identity. A later credit cannot erase a missed deadline.

The no-movement baseline never applies conversions. The conditional scenarios
report explicit applied/withheld conversion outcomes and both fee denominations.
The original conditional settlement caveats remain. The service never fetches a
quote, executes an FX trade, mutates a financial journal or attests real rights,
settlement, executable capacity or independently authenticated facts. The current
USDT canonical PAPER account remains unchanged. This is not completion of W07's
canonical multi-currency settlement, cross-venue netting, or broader financial
qualification gates.

## Validation

- `fx-red.log`: new contract did not exist on the starting source.
- `fx-green.log`: 17 tests passed, including original timezone/order witnesses.
- The full existing `test_liquidity_ladder.py` could not collect in this runtime
  because its native OMS fixture imports the missing locked `zstandard` package.
- No dependency or CI gate was weakened.
