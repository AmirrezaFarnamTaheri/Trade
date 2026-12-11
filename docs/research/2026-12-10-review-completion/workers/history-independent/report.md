# Independent durable PAPER history review

## Result

The reviewed storage design retains the native financial journal, immutable account lineage, and exact operation identity. Two integration defects were reproduced and corrected in `225bc51`: horizon receipts could not verify a migrated account, and genuine completion of a migrated paired transfer left its pending barrier active. Both corrections pass the caller's existing registry to native snapshot verification; they do not weaken page checks or change financial effects.

The independent adverse cohort passes **19 tests, with the existing long 130-cycle case deliberately deselected**. This includes eight new adverse witnesses, two retained integration regressions, and nine existing migration/recovery cases. The earlier worker's long-history evidence remains separate and was not relabeled as an independent run.

## Reviewed identities and scope

The storage implementation originated in `0dedf6b03a414bd0c1c2b4c899971ad3b4fb3d25`. The integration baseline was `a17d7d0`, which includes the follow-up legacy inline decode bound and the new horizon service. The corrected integration source was `225bc51`; the accompanying receipt records the exact source and test hashes used for the adverse run. All scenarios use declared synthetic PAPER accounts. They do not qualify strategies, authenticate declarations, or enable funded authority.

| Boundary | Evidence and disposition |
| --- | --- |
| Store isolation | Rehashed foreign-store manifest and page references are rejected by the registry's digest/store verification. The test uses valid new event IDs, so failure does not depend on a stale event hash. |
| Page substitution | A valid rehashed manifest with a missing page, wrong-family page, swapped pages, or rehashed altered page payload is rejected. Individual payload hashes, reference size/hash, manifest hash, and final assembled snapshot hash each retain their role. |
| Account isolation | Content-identical pages may be shared by accounts in one store. Both legitimate snapshots restore; relabeling a destination snapshot as the source account fails native scope/head validation. |
| Atomic publication | The retained native test interrupts page append and verifies that migration/pages roll back together. The implementation publishes new pages, manifest, and state in one SQLite transaction. |
| Pending exact recovery | A newly registered paired transfer is interrupted before publication. Both accounts migrate without changing their opening responses or pending operation IDs. The exact original request resumes and acknowledges to revision three for both accounts. The retained decision-budget recovery test also verifies that evidence is not reacquired. |
| Read-only inspection | The existing public inspection test preserves journal bytes. The inspector verifies every unique referenced manifest and reports complete lineage verification explicitly. |
| Lazy history consumers | `AccountHistory` retains ordered IDs and a four-record shared cache; slicing remains lazy. Account-bound horizon and paired completion were the two raw-reader exceptions and now explicitly bind their registry. Existing decision, order, treasury and transfer publication/read paths obtain bound records through native history or `_append_state`. |
| Legacy identity | Opening responses and old completed operation retries remain exact. Migration is additive; it does not rewrite prior inline state IDs or report bytes. The legacy inline decoder still enforces eight MiB. |

## Reproduction

From repository root, use the project interpreter and set `PYTHONPATH=gym-core/src:gym-core` so the shared interpreter cannot accidentally import another checkout:

```sh
python -m pytest gym-core/tests/test_paper_history_review.py gym-core/tests/test_paper_history_integration.py gym-core/tests/test_paper_durable_history.py -q -k 'not continues_past_128'
```

`baseline-integration.log` preserves two failures before the fix. `corrected-integration.log` preserves the same two assertions passing. `adverse-review.log` contains the final 19-test result. Page-substitution cases exercise the page reconstruction/restore boundary with separately appended adverse events; public account reads after those isolated references remain unchanged. The pending recovery and horizon/paired regressions exercise public service calls.

## Limits and operating implications

Lineage verification still visits all account revisions. The cache bounds retained decoded record bodies, not verification time, the list of state IDs, or the temporary reconstructed SQLite bytes. Migrated bounds are 65,536 revisions and 128 MiB per native snapshot. A four-MiB admission allowance reduces predictable capacity failures; it is not a proof of unlimited future closure. Pages are shared within a store, so retention cannot delete an account's apparently old page without checking every retained manifest. Migration and valid saved receipts remain source/runtime-bound where the native operation contract already requires it.

No additional confirmed defect remains in the reviewed page/store/account isolation or migration-retry cases. This result does not substitute for root's final integrated suite or for the separately retained long changing-history measurements.
