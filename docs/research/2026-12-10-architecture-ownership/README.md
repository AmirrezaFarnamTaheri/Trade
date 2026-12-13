# Architecture ownership and naming cleanup

Base: `f0a34ac6a28230aa824f1df3a88822783d78d837`. This increment refactors existing behavior; it does not change the funded authority, serialized contracts, strategy parameters, or frozen research decisions.

## Implementation owners

| Concern | Authoritative owner | Compatibility |
| --- | --- | --- |
| Capital requests and ranking | [capital.py](../../../gym-core/src/gym/domain/accounting/capital.py) | Forecast proposal imports retain the identical request type. Runtime type annotations resolve without the forecast module. |
| Signal blend behavior and construction | [signal_blend.py](../../../gym-core/src/gym/domain/signal_blend.py), [registry.py](../../../gym-core/src/gym/domain/registry.py) | The previous [blend module](../../../gym-core/src/gym/domain/blend_strategies.py) re-exports the same classes and factory. |
| Account history and verification | [paper_account_history.py](../../../gym-core/src/gym/services/paper_account_history.py), [paper_account_verification.py](../../../gym-core/src/gym/services/paper_account_verification.py) | Account operation entrypoints remain in [persistent_paper.py](../../../gym-core/src/gym/services/persistent_paper.py). Prior callable names are aliases. |
| History migration policy and record sequence | [paper_history_policy.py](../../../gym-core/src/gym/services/paper_history_policy.py), [paper_snapshot_pages.py](../../../gym-core/src/gym/services/paper_snapshot_pages.py) | Migration operations remain in [paper_history_storage.py](../../../gym-core/src/gym/services/paper_history_storage.py). Historical schema and page identities are unchanged. |
| Account chronology | [persistent_paper.py](../../../gym-core/src/gym/domain/persistent_paper.py) | Nine sites share explicit publication and predecessor-consumption cutoffs. The two clock contracts remain distinct. |
| Controller and isolated producer | [paper_controller.py](../../../gym-core/src/gym/services/paper_controller.py), [paper_controller_source.py](../../../gym-core/src/gym/services/paper_controller_source.py), [paper_market_producer.py](../../../gym-core/src/gym/services/paper_market_producer.py) | One supervised worker helper, descriptive producer record/receipt names, no back-import from the worker implementation into supervision. The [native controller facade](../../../gym-core/src/gym/services/paper_native_controller.py) retains observed entrypoints. |

All four previously identified deferred-inclusive Python import clusters were removed within the structural audit's scope. Private implementation helpers now use descriptive task names. Serialized IDs, CLI options, HTTP routes, public strategy catalog and legacy reproduction contracts remain stable. New source identities can require restarting an unfinished source-pinned operation with its original runtime; do not bypass that guard.

## Verification

- Twelve architecture, chronology and alias witnesses; initial failures preceded the ownership changes. The registry catalog digest and all 18 default configuration hashes match the base revision.
- 104 distinct passing Python cases across the recorded focused cohorts: domain and strategy contracts, persistent account initialization and transitions, paged history and migration, paired transfers, horizon review, order lineage, source producer contracts, and all seven native-controller cases. All 30 JavaScript UI cases passed. The Python cohort includes the 12 new witnesses.
- The final real worker case ran in a disposable Python 3.13 validation environment with the checkout's source installed on the isolated interpreter's path. An initial missing-import failure and timed-out longer batches are retained in the delivery logs. No incomplete batch is counted as a pass.
- The [interface inventory](../../../scripts/inventory_public_interfaces.py) captures 129 CLI entries, 147 HTTP entries and 112 research actions; the comparison with the base checkout is identical. Twelve compatibility modules were inventoried, including their observable package imports and tracked literal references. No server starts. External or dynamic consumers remain unqualified.
- The active [README](../../../README.md), [ownership map](../../current-ownership.md), [research index](../README.md) and [maintenance policy](../../maintenance-and-retention.md) now separate operations from historical evidence and state the naming and retirement rules.

The full locked Python 3.11 suite, Ruff, native workspace validation and independently administered evidence custody remain open. No old research package, registered result, migration DDL or archive was removed; 143 historical source pins cannot be reverified from the shallow checkout.

## Acceptance

The [roadmap overlay](roadmap-overlay.json) records this increment separately from full acceptance. The 133 recommendations and 28 capabilities retain their original conditions. Canonical multi-currency FX settlement, complete mandatory aggregate order risk, external execution reconciliation, broader derivatives/DeFi lifecycles, financial-document semantics, external consumer review and installed-host qualification remain open. RL0/RL1 no-adoption, external-engine no-replacement and the protected 8 February 2027 checkpoint remain intact.
