# Coherent valuation and declared controller risk schedules

Starting source: `7605e955959f0bc2778a76dcc81b1950a71b5765`. This checkpoint extends the existing valuation, financial journal, persistent account and controller owners. It does not create a second ledger or relax funded authority.

## Implementation

- Native `account-twin --valuation` accepts `portfolio-valuation/1`: explicit same-journal scope revisions, one valuation cutoff, numeraire, mark-age bound and supplied bid/mid/ask/stress marks. All selected scopes are read at one verified head. Missing scopes, mismatched revisions, future/unavailable marks and pre-projection cutoffs fail closed or produce unavailable valuation.
- Persistent `paper-workspace` accepts `tradinggym-paper-workspace/2`: explicit account-state IDs, shared owner and mandate, coherent account-history read, and a common scenario. The original workspace request and response remain supported unchanged.
- Both aggregate signed native balances through the same valuation calculation. Gross assets, gross liabilities, signed suspense and encumbrances remain distinct. Available assets use bid and liabilities use ask for executable scenarios; reserves, unsettled claims and transfers are not spendable. Paired transfer principal is counted once across the participating accounts. Unresolved reconciliation suppresses executable and stress values. Unbooked obligations are not incorporated; supplied marks and execution capacity are not authenticated.
- Local-envelope controller `tradinggym-paper-controller/3` accepts up to 32 explicitly declared, bounded, ordered and non-overlapping single-account USDT portfolio mandates. Enrollment/renewal uses the existing persistent financial instruction, original validity start, expected revision and deterministic request identity. Completed or pending cycles are recovered before new policy publication. Gaps pause; a missing predecessor, conflicting policy, expired instruction or old decision cannot be bypassed by rewriting clocks or marks.
- Historical managed-cycle verification checks the exact policy at the decision and consumption clocks. Existing controller `/1`, native producer controller `/2`, and financial action identities remain unchanged. The native producer controller still needs explicit integration of its seed/state binding with scheduled enrollment and renewal.

## Verification and limits

The new tests exercise mixed currencies, gross debt, revision vectors, unavailable marks, reconciliation, persistent FX claims, paired transfers, enrollment and successor renewal, schedule gaps, policy conflict, old source rejection, overlapping windows and recovery after lost acknowledgement. See the accompanying validation receipt for executed commands, environment and complete counts. The passing focused cohorts do not establish locked-runtime, empirical market, installed-host or externally independent qualification.

The valuation is observational only: it neither grants trading capacity nor clears the persistent foreign-cash or unsettled-FX blocker. Multi-quote atomic order admission, cross-journal settlement/netting, native-producer scheduling, external order sagas, derivative and DeFi lifecycles, financial-document semantics and authentic data/cost/liability evidence remain open. No policy is synthesized or renewed beyond its declared terms. No funded operation or external order submission was performed.

The [roadmap overlay](roadmap-overlay.json) updates bounded implementation evidence without changing the original 133 recommendations or 28 capability acceptance conditions. The [operating guide](../../paper-accounts.md) and [ownership map](../../current-ownership.md) describe current interfaces.
