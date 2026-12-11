# Frozen protocol: execution obligations and public-observation identifiability

## Research question
Can a small, deterministic execution record preserve actual inventory, cash and resource obligations through partial execution, fee-denomination changes, cancel/fill races and cross-venue partial completion, while refusing unsupported certainty about fills?

This is a synthetic conformance and structural identifiability study. It is not a venue simulator, a performance benchmark, an economic strategy backtest, or a profitability claim. No project imports, exchange calls, accounts, credentials or market data are used.

## Frozen population and units
`cases.json` is the complete case set. Seven families produce 17 supported outcomes: six FIFO queue cancellation histories, four depth/TIF cases, three fee cases, two cancel delivery orders, one cross-venue case and one triggered stop-limit case. Three explicitly unsupported requests are recorded separately. X is an abstract base asset; USD is an abstract quote accounting unit, without any real venue or asset eligibility implication. Price is USD/X. All monetary inputs are decimal strings, represented exactly for these terminating cases. Queue lots are 2 X. The illustrative rate 0.001 is not an actual venue fee tier. No randomness or statistical fitting occurs.

## Design
**Queue witness.** Five 2 X orders at 100 USD/X have ordering A, B, C, OUR, D. Exactly two of A/B/C/D cancel, followed by a 4 X aggressive sell. Enumerate all six cancellation sets. Public data includes only aggregate depth 10→6→2 and a 4 X trade at 100, excluding order identities and private fill reports. Ground-truth order identities are available only inside the synthetic fixture. Report every latent history and the hash of its public observation vector. Two different own fills compatible with one public observation vector disprove a unique exact fill inference. This does not assign probabilities to histories.

**Depth/TIF.** Request a 5 X buy limited to 101 with offers 2 X at 100 and 1 X at 101. Test IOC, GTC, FOK and crossing post-only. Define this synthetic contract explicitly: IOC cancels residual; GTC keeps residual at limit; FOK rejects insufficient immediate depth; crossing post-only rejects. No universal exchange claim is made. Reservations use the remaining maximum price plus nonnegative quote fee rate; positive base fees are deducted from received base.

**Fee denomination.** Execute 2 X at 100 with a 0.001 fee in quote or base and a -0.0002 quote rebate. Compare gross traded quantity, net base, actual quote balance and signed fee quantities. A base fee changes received inventory even if a reporting-numeraire fee valuation looks similar. Rebates are recognized only upon the fill.

**Cancel/fill race.** The 5 X order fills 2 X at 100, receives a cancel request, and ultimately has a terminal cumulative fill of 3 X, including a 1 X fill at 101. Deliver that second fill either before or after the cancel acknowledgment. A cancel request changes no external contractual obligation. If the terminal acknowledgment reports 3 X cumulative but only 2 X is booked locally, retain a conservative 1 X maximum-cost obligation until the missing unique fill is booked. Duplicate final fill deliveries must be economically idempotent. Record each event prefix, reserve, available quote, booked cumulative fill and notified cumulative fill.

**Cross-venue residual.** Preposition A with 1000 quote and B with 3 base. Buy 3 X on A at 100 but sell only 2 X on B at 101, with quote fees 0.001. Record each venue balance and aggregate delta versus the initial portfolio. The +1 X unmatched inventory is marked at 100 and at 80; mark-to-market wealth is not realized profit. There is no cross-venue atomicity or free transfer assumed.

**Stop-limit gap.** Hold 2 X, trigger a sell stop at 95 from a trade of 94, with sell limit 94 and best bid 93. The triggered limit remains unfilled and the 2 X inventory/reservation survives. No trigger guarantees exit.

## Comparators and independent oracle
The strong baseline is a deterministic conservative resource policy with exact arithmetic, not an intentionally weak trading strategy. The implementation uses Decimal, explicit state and event logs. An independently coded Fraction/analytical oracle computes fixed-family expected outputs without importing implementation functions. Its queue expression uses remaining volume ahead of OUR; the implementation consumes ordered queues. Its depth expected quantities are closed-form piecewise per TIF; the implementation consumes levels. Its race expected reserves use contractual bounds from cumulative quantities; the implementation replays event state. All expected fields and actual values are persisted.

Negative controls intentionally omit one semantic requirement at a time: fictitious full depth, fee-currency blindness, immediate cancel release, terminal-ack release before known missing fills, and riskless treatment of unmatched legs. They diagnose financial consequences; they are not the only comparison and do not establish superiority over maintained external systems.

## Endpoints and stopping
Primary acceptance is exact equality on all declared fields, no financial conservation failures or negative reserves, one common public observation hash with at least two different own-fill values, and explicit refusal of the three unsupported requests. Every negative control must produce an error under its targeted fixture. No p-values, trials-based profit selection or aggregate financial return estimates are appropriate.

Freeze protocol and cases before implementation/execution. Keep first-run raw outputs immutable. Revisions, if necessary, get separate named files and a reason. Stop after these cases, one independent rerun and a bounded validation review. All source/runtime versions, code hashes and outputs are captured. A successful result justifies these model invariants; it does not validate production exchange behavior, latency, hidden liquidity, borrow, margin, DEX execution, statistical queue probabilities or live operational readiness.
