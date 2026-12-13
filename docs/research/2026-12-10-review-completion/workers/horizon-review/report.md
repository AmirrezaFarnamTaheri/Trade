# Portfolio horizon review implementation and integration

## Result

The new public `assess_portfolio_horizons` service evaluates competing declared ENTRY/HOLD/EXIT scenarios against one verified canonical PAPER account. It uses the existing native capital ranker, holdings projection, financial journal verification and immutable research registry. It preserves treasury reserves and a further declared cash floor, shares exact remaining cash across objectives, and applies fixed total/objective cost and gross-exposure limits. It returns selected/waiting/conflicting scenarios without creating financial effects or strategy qualification.

The complete request schema and interpretation are in [contract.md](contract.md). A synthetic schema example is in [request.example.json](request.example.json). Existing intelligence capabilities and actual remaining semantic/statement gaps are identified in [intelligence-gap-review.md](intelligence-gap-review.md).

## Source ownership and dependencies

| Component | Path |
| --- | --- |
| Strict schema and chronology | `gym-core/src/gym/domain/portfolio_horizon_review.py` |
| Native ranking and exact resource scenario | `gym-core/src/gym/domain/portfolio_horizon_arbitration.py` |
| Immutable service, historical reader and workspace summary | `gym-core/src/gym/services/portfolio_horizon_review.py` |
| Public seam, recovery and adverse tests | `gym-core/tests/test_portfolio_horizon_review.py` |
| Historical paired-transfer barrier and validated closure | `gym-core/src/gym/services/paper_account_transfer_records.py` |
| Independent transfer-barrier regression | `gym-core/tests/test_paper_account_transfer_barrier.py` |

Baseline was local `d6148a96f7b22cd7c5d7832b47784dae272a1373`. Root's versioned spot work `48d5276` was applied as dependency `608bd10`; the treasury worker's paired-transfer implementation `16067b2` was applied as dependency `6970beb`. These dependencies are not this worker's original implementation. Root should cherry-pick only the later horizon/helper implementation commit, because its main branch already contains those dependencies.

Root owns public CLI/API/UI integration, repository-wide validation, source publication and exact final-head receipts. This worker's source test results are focused evidence rather than substitutes for those gates.

## Behavior verified

The final scoped integration cohort passed **99 tests in 59.67 seconds**, including 43 horizon-service cases, the instrument and paired-transfer suites, and two independent marker-bypass witnesses. Ruff passed for all six changed source/test files. The unchanged complexity gate reported zero functions above 20 and zero problems. Earlier 20/41-case runs are overlapping development subsets, not additional unique coverage.

The public tests exercise canonical initialization, actual verified balances and existing financial APIs. They cover different objective priorities/horizons sharing available cash; fixed global/objective cost limits; fees; the further cash floor; existing holding exposure; exact sub-quantum cost rounding; missing marks; negative declared value; stale/future input; entry preservation; conflicting HOLD/EXIT and duplicate intentions; and sales that cannot release cash or risk before settlement.

The versioned-instrument cases use root's actual SOL6 account contract, rather than a mocked eight-decimal position. They verify the native scale, shared worst-case partial-fill fee envelope, and instrument expiry. The service keeps its own output explicitly at resource-scenario level; it does not assert minimum-lot/depth/execution feasibility.

Persistence witnesses cover identical concurrent requests; immutable retrieval after source expiry and account advancement; conflicting request-ID reuse; native publication/consumption chronology; account advancement before publication; rollback after insertion before commit; fabricated rehashed result rejection; parent existence at the recorded registry boundary; and predecessor-review consistency. Empty journals remain unchanged. Workspace summaries work inside an existing read transaction and distinguish current declared validity, unavailable/future records, expired inputs and historical account revisions.

Native integration witnesses cover pending OMS orders, a deliberately interrupted canonical decision registration, and a destination account with a completed transfer initiation awaiting acknowledgement. After native recovery/settlement, historical review receipts still reconstruct the earlier barrier at their saved registry sequence.

## Independently found transfer defect

The durable-history reviewer supplied two unchanged behavioral witnesses: append an unlinked ACK batch and an empty completion marker, then attempt a destination decision. In baseline `16067b2`, either an unrelated-family or same-family completion marker could hide the pending transfer. The first sequence-aware helper extension rejected the unrelated-family marker, but the same-family empty result still incorrectly cleared the barrier. That second failure was independently reproduced in this worktree.

The shared helper now clears a barrier only when a single complete acknowledgement has both registered legs, matching result/state IDs, validated original transfer scope and amounts, valid native source/destination financial states, and all relevant records at or before the requested sequence. A marker without those account effects remains unfinished. This correction applies to existing native account admission as well as observational horizon readback. The two original witness assertions and operations are retained; their imports were formatted by Ruff.

## Development failures retained as distinctions

The first public service test failed because the module was absent. An empty-journal case then exposed a native lock-file side effect inherited from account reading; a shared read-only schema preflight now refuses invalid journals before creating a lock or writer. The journal bytes themselves had already remained intact.

New /2 integration tests initially selected an entry with understated pinned fees and with expired instrument terms. Both now produce explicit waiting states. A destination transfer case initially selected new entry because destination cash had not changed; the native pending-transfer helper now supplies the required lifecycle barrier.

One saved-parent test initially chose registry sequence 1 while the initial account itself was sequence 1, so it did not represent its intended invalid case. The fixture now first advances the account and then claims an earlier registry boundary. A workspace helper case exposed an ISO-string-only conversion applied to a datetime; both zoned input forms are now supported through existing native validators. These were test/implementation corrections, not relaxed monetary or chronology assertions.

## Review and limits

Standards review: implementation follows the neighboring strict dictionary contracts, native exact arithmetic, single financial authority, immutable identity and explicit availability semantics. Ruff and the unchanged maximum-complexity gate are retained. No threshold or protected acceptance flag was reduced.

Spec review: the implemented scope is an account-bound, persistent observational arbitration service with protected obligations, current holdings, deterministic conflict handling and fixed resource limits. It does not solve general multi-period portfolio optimization, calibrate utility, infer legal netting or authorize strategy execution. The exhaustive attached-review register remains in the coordinator checkpoint; broader software and external evidence are not marked complete by these focused cases.

Original STRAT-04, frozen RL0/RL1 NO_ADOPTION, external-engine NO_RUNTIME_REPLACEMENT and the February 2027 checkpoint remain unchanged. Actual proposal/source authenticity, empirical usefulness and intended-host qualification require their own evidence. Source commit/hashes, test outputs and final counts are retained in `validation.json` and `scoped-tests.log`.
