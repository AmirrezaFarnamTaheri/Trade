# Independent treasury operation review

**Final scoped result: all 23 independent witnesses pass after the treasury author corrected the three confirmed findings.** The original 15 cases passed unchanged in 14.36 seconds. Eight additional cases directly exercising the corrective branches passed in 12.20 seconds. The source correction is `561ce6da4582e3a801e24f46cd0eb8d04053c72c`, independently cherry-picked as `c283c6e` for this review. `receipt.json` pins the exact implementation/test/log bytes and source manifest.

## Source and method

Reviewer: the holdings/materiality implementation worker, independently reviewing the treasury worker's code. This is an independent agent review, not external custodian or authenticated human acceptance.

Initial source: root `fe3ba1a`, followed by the treasury access-admission slice `4fa101fe9b8ed8ad03f7980492eea56bc7a037e8`, locally cherry-picked as `732d9b43809f1ef00a82e75376c8c292af525968`. The reviewer did not edit implementation source. The standalone `witnesses.py` builds its own account/request fixtures and conservation oracles, rather than calling author test helpers.

## Initial findings, now corrected

1. **Treasury lineage omitted owner/mandate/account revalidation.** A coherently hash-bound changed contract with the correct predecessor and planned-state hash could name a foreign owner, mandate or account in its action registration. The canonical readback accepted it because transition recomputation only examined the requested operation. The witness redistributes an unchanged 300-USDT reserve from a 100/200 buffer/liability split to 50/250, preserving the financial snapshot and exposing the missing scope check rather than a balance mismatch. All three scope variants fail on the baseline. This is a staged-record integrity defect; the ordinary public submission path does reject foreign scopes.
2. **Older ACTIVE facts could overwrite a later known freeze.** Through the public API, a FROZEN observation at `T+1` could be replaced by ACTIVE facts observed and known at `T`, submitted at `T+2` within the allowed freshness window. The newer known restriction was discarded. Freshness alone is insufficient to order observations. The access transition must retain or reject chronological regression and conflicting vintages without preventing separately observed outstanding settlement from draining.
3. **A new decision could predate actual treasury consumption.** A no-op reserve request intended at `T+1`, consumed and published at `T+6`, leaves its financial head unchanged. A new persistent decision with cutoff `T+2` was accepted against that newer canonical state because the preflight checked financial-through and intended decision clocks, but not actual consumption/publication. Historical exact retries remain a different operation and should continue to be retrievable.

The first baseline log has four failures: three genuine scope witnesses and one reviewer fixture typo that accessed `AccountingTransaction.kind` instead of its actual `event_kind` field. The latter was corrected without changing the product assertion. The access baseline then passed ten independent witnesses and failed the three scope cases plus access regression. The separate consumption baseline failed its one selected witness. Fifteen cases exist in the current witness file. These are retained failures, not an accepted final result.

## Positive baseline evidence

Independent exact arithmetic confirms two simultaneous partial-obligation legs, one settled and one returned, preserve outstanding liability and reserve quantities. In the 1,000-USDT opening scenario, settling 120 and paying initiation fees of 1 and 2 leaves exactly 877 USDT owned: 697 available plus 180 reserved. Returned principal does not refund fees or become an additional credit. Historical retry does not change the latest state.

In-transit transfer principal cannot fund another transfer or reserve increase. Partial/excess acknowledgements cannot erase a complete modeled leg; partial obligation payment is represented by separate initiated legs. Pending invoice identity, amount, evidence and due date cannot be silently replaced. A private failure between return cash and reserve restoration leaves the authoritative account in transit; exact recovery after request expiry restores the reserve once and preserves the fee. Frozen/unconfirmed access stops new financial decision registration, and access expiry is checked at its exact boundary without historical retry extending it.

## Corrective verification

The treasury author added owner, mandate, account, request identity, parent, predecessor revision and consumption checks when replay-verifying a treasury registration. Those checks also run when an action leaves the treasury state unchanged. New financial decisions now require a cutoff at or after both prior native publication and actual consumption, in addition to the prior intended decision and financial-through clocks. Historical exact retries retain their prior receipts.

Older or conflicting same-vintage access facts cannot replace the current access state in a new instruction. An acknowledgement can still drain its independently modeled outstanding cash leg while retaining the newer access restriction. Identical repeated facts cannot gain a later validity deadline simply because a subsequent request chooses a larger freshness window.

After the original 15 witnesses passed unchanged, eight narrower cases checked fully bound report/registration identities with each foreign scope field; all four combinations of older or conflicting access facts with settled or returned payment acknowledgements; and identical-fact replay with a larger later freshness budget. All eight passed. The fully bound scope cases ensure the corrected scope test is reached even when new report identity/consumption requirements are also satisfied.

The reviewer made no implementation edits. The treasury author aligned synthetic registry clocks to their existing scenario clocks so the strengthened temporal guard was exercised without pretending that current publication occurred historically. Existing guards, arithmetic assertions and expiry rules were preserved.

## Status and scope

The three confirmed defects are corrected and independently verified. This is scoped account/treasury arithmetic, lineage, access and recovery evidence. It does not qualify real payment execution, destination ownership, FX economics, partial acknowledgement semantics within one leg, external unknown-outcome recovery or an installed host. Full combined validation, hosted CI and external qualification remain the coordinator's responsibilities. The native operation still explicitly models a USDT PAPER outflow leg, with separate settlement acknowledgement and no implicit destination credit or foreign-currency conversion.
