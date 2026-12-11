# Independent persistent PAPER account review

**Result: PASS_SCOPED.** Reviewed source `0b8d78a5a8f61afd5b5f07bad7f5307e1c8c1c2f`, tree `d93e9b590b96246ff343ccf8d735a0a6761d89a3`. The independent run passed **29 cases in 16.60 seconds**: 26 repository tests and three separate reviewer witnesses. Counts overlap other validation runs and must not be added to them.

The implementation retains explicit once-only opening cash/position/basis declarations, canonical financial snapshots, exact predecessor revisions and immutable decision registrations. Each completed private decision promotes its verified account snapshot and report atomically. New decisions consume prior cash and holdings; an exact old request returns its original receipt after newer revisions. It does not initialize an absent account on read or infer account funding.

The review found and reproduced a chronological defect: a no-action or abstaining decision did not advance financial journal time, allowing a later account revision to trade at an earlier decision cutoff. The corrected source stores a canonical decision cutoff on every state and checks both that cutoff and financial history. Both unchanged independent regression witnesses now pass, and historical exact-request retrieval remains valid.

The independent sale witness starts with an odd number of base quanta and basis quanta, performs two UNKNOWN/partial/late reductions, and reconstructs every principal and fee with rational arithmetic. It checks cumulative SELL principal rounding down, per-fill fee rounding up, complete basis disposal, realized P&L, final cash and released base holds. It passed without using the implementation's sale-accounting helper as its oracle.

The repository recovery cases cover interruption after native grants, admission, fills and settlement; lost acknowledgement after actual result commit; concurrent exact retry; snapshot corruption; source/code changes; pending decision conflicts; canonical transaction prefix preservation; and hostile Decimal context. The reader also verifies retained canonical ancestor heads in the latest snapshot and rejects unrelated account scopes.

The scope remains deliberate: PAPER venue, BTC/ETH–USDT, completed private rounds, at most 128 account revisions and eight-MiB snapshots. Any unresolved working order or held/unsettled/in-transit/suspense amount blocks continuation. This is persistent canonical paper state, not recovery of unresolved external orders. Per-decision mandate limits, declared quotes/targets and source freshness at registration are retained. Owner authentication, financial rights, actual venue reconciliation, installed-host continuity and prospective efficacy remain unestablished.

Full integrated repository tests and final-head hosted CI are root's separate gates. Exact command, source identities, findings and limits are in `persistent-final-review.json`; the preserved initial failures and unchanged independent witness are adjacent files.
