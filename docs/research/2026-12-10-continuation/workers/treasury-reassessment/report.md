# Canonical PAPER treasury reassessment

## Supported result

`gym.services.paper_treasury_reassessment.reassess_paper_treasury(root, request, store="demo")` records a fresh, read-only assessment of changed declared obligations, buffer and account access against an existing verified canonical PAPER account revision. The function can be called independently of strategy or alpha generation. It uses the native financial snapshot projection, exact-quanta liquidity ladder, account lock and experiment journal.

The result is an immutable research observation. It does not update the canonical account revision or its financial journal, pay a liability, release a reserve, liquidate inventory, submit an order or install a recurring service. Findings do not change the existing trading-admission policy. A later controller or separately authorized native financial workflow must consume the report before changing reservations or financial behavior.

## Request contract

The schema is `tradinggym-paper-treasury-reassessment/1`. The request requires `request_id`, `owner_id`, `mandate_id`, `account_id`, `expected_account_revision`, `as_of`, `expires_at`, `max_fact_age_seconds` and `facts`.

The `facts` object requires:

| Field | Contract |
| --- | --- |
| `minimum_buffer` | Exact nonnegative USDT decimal string, whole six-decimal asset quanta. |
| `liabilities` | Complete currently declared outstanding list, up to 32 entries. Each uses native `liability_id`, positive exact `amount`, timezone-aware `due_at`, integer `priority` and `evidence_ref`. Duplicate identities reject. Past-due liabilities remain outstanding and late. Future dates are bounded to 366 days after the assessment. |
| `status` | Explicit `ACTIVE`, `WITHDRAWAL_HALTED`, `FROZEN` or `UNCONFIRMED_DEPOSIT`. |
| `access_expires_at` | A timezone-aware timestamp or explicit `null`; expiration can make access unavailable. |
| `observed_at`, `known_at` | Declared observation and knowledge clocks, ordered `observed_at <= known_at <= as_of`. |
| `evidence_ref` | Bounded reference identifying the supplied fact snapshot. This reference does not authenticate the claims. |

The cutoff must not predate the selected account's publication, decision cutoff or financial through-time, or the prior assessment cutoff, actual consumption and publication. A new request must satisfy `as_of <= actual consumption < expires_at`; its expiry is within one day, and the declared observation must remain within the chosen 1–86,400-second freshness bound at actual consumption. Facts are explicitly labeled `CALLER_SUPPLIED_UNVERIFIED_WITH_DECLARED_CLOCKS`. Owner and mandate strings must match the canonical opening declaration; matching identifiers do not authenticate the owner or their external rights.

Requests are bounded to 64 KiB, reports to 256 KiB and retained assessments to 1,024 per account. Canonical accounts retain their existing 128-revision bound. A missing account journal is refused without creating a replacement store. `store="live"` is only a separate research namespace; financial scope remains PAPER.

## Cash backing and available liquidity are different measures

The report computes exact integer-quanta quantities:

- **Physical cash backing** = canonical available USDT + the exact verified named treasury hold. Other holds, unsettled receipts, transfers and noncash inventory do not add backing.
- **Required reserve** = the newly declared complete liabilities + requested minimum buffer.
- **Additional reserve needed** = `max(0, required reserve - existing named hold)`.
- **Physical backing shortfall** = `max(0, required reserve - physical cash backing)`.
- **Surplus for review** = `max(0, existing named hold - required reserve)`. It is not automatically released.

For example, 300 USDT entirely protected against a 300-USDT requirement has **zero backing shortfall and zero additional reserve requirement**, even though its available-cash-only payment scenario cannot spend that hold. The result names those two conclusions separately. An access freeze or expiry restricts currently accessible free cash; it does not invent a physical cash loss.

The native liquidity ladder receives only the verified available quote cash. It cannot consume the named treasury hold, other reserved cash, hypothetical inventory proceeds or unspecified future receivables. The original declared buffer is already in the unchanged protected hold, so only an increase above that buffer reduces the free cash available in this scenario. Lowering the newly requested buffer does not release the previously protected amount. The report includes the incremental buffer, cutoff access status, future access expiry and all native deadline outcomes, including past-due and unavailable-payment findings.

An available-cash-only deadline gap is not by itself a physical backing shortfall. Spending protected cash would require a separate explicit release/payment workflow; this assessment neither assumes nor performs one.

## Identity, concurrency and recovery

The existing `persistent-paper` lock serializes assessment against canonical account continuation. The experiment-journal transaction verifies the source state, full financial snapshot and ancestor heads before recording the assessment. The report is parented to the exact account-state event and records its revision, financial head, snapshot digest and transitive source/runtime manifest identity. An unfinished registered canonical decision remains visible by its ID; the assessment does not execute, reset or hide it.

One request identity binds the complete request and research namespace. Identical retries return the original assessment, even after later account revisions or elapsed freshness; that is historical retrieval, not a new current assessment. Reusing the identity with changed facts rejects. A new observation must supply the latest expected revision and current causal clocks.

Failure after inserting an assessment but before commit rolls back the research observation and leaves the canonical account untouched. A genuinely committed assessment whose acknowledgement is lost remains recoverable by the same identity without recomputing it. Concurrent exact requests produce one retained assessment. No separate queue or competing cash ledger was introduced.

## Observed validation

Runtime pin `f855e15c8063e38b2c984a16b3119cd074246461` passed the initial 15 focused cases. The extended targeted invocation passed **45 tests in 11.21 seconds**: 19 reassessment cases plus the existing canonical treasury reserve and native liquidity-ladder cases. It covers fully reserved cash, changed liabilities, inventory exclusion, access freeze/expiry, reserve surplus, revision/mandate isolation, stale/future clocks, no backdated assessment, historical retry after real account continuation, pending decisions, concurrent retries, append rollback, lost post-commit acknowledgement, store isolation and hostile Decimal context. Ruff and the repository complexity ratchet passed unchanged. These are author tests, not independent review or final-head hosted CI.

Author self-review and the independent reviewer separately identified one further observation-clock seam: a newer declared cutoff could still precede the previous assessment's actual consumption or publication. The preserved [regression receipt](clock-regression.json) records the initial failed witness. Corrective runtime `06a2e7d` adds both native receipt clocks to the lower cutoff bound. Exact old receipt retrieval remains unchanged. The corrected targeted run passed **46 tests in 11.63 seconds**, with the additional chronology case; Ruff and complexity still pass. This defect affected read-only observation chronology, not canonical balances or reservations.

The retained [real-clock example](example/receipt.json) initialized an explicitly synthetic 1,000-USDT account with a 300-USDT native reserve. A changed declaration required 1,050.000001 USDT. The assessment correctly reported **50.000001 USDT physical backing shortfall** and **750.000001 USDT additional reserve needed**, while the existing 300-USDT hold and account revision remained unchanged. It returned the identical result on retry and the exact original canonical account on readback. The complete [request](example/request.json), [initialization](example/initialization.json) and [result](example/result.json) are retained. Their historical clocks are receipts; new assessments require new fresh declarations rather than rewritten evidence clocks.

Independent review at exact corrected source `06a2e7d2a5413da054105ca3bf2fee3646662a71`, tree `e99b3be3767d2fab20e6e62138a18e331d105416`, passed **35 cases in 15.00 seconds**: 20 repository cases and 15 separately written witnesses. The independent reviewer preserved both original consumption/publication-clock failures and reran them unchanged after correction. The review found no remaining blocker in this finite contract; its source pins, exact commands, logs and limits are in the [independent receipt](../persistent-accounts/treasury-reassessment-review/receipt.json), committed as `a641c712fb211ddcf31aea505e6327b064f86662`. These counts overlap the author run and must not be added as distinct project tests. Root owns CLI integration and full integrated-source/hosted validation.

## Additive NOW-05 acceptance

The initial remaining-work inventory's NOW-05 item now has a callable finite core: a verified canonical account snapshot plus fresh declared dated obligations/access facts yields an exact, immutable, recoverable treasury assessment independently of alpha generation. This closes the **callable changed-facts reassessment** portion of that item. It does not duplicate the native liquidity ladder or create competing accounting.

Periodic invocation by a caller, installed scheduling/continuity, automatic enforcement of changed reserves, actual reserve release/liability payment, authenticated facts and prospective monitoring usefulness remain separate. The result retains all these authority and effect limits; source approval does not grant financial permission.
