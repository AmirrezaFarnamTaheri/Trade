# Historical source index

Verified 8 December 2026 against exact Git commits and blob identities. Historical reports and their conclusions remain unchanged. This sidecar repairs navigation to moved or retired source paths without implying that an old review describes the current implementation.

The audit supplied **62 link candidates**: **59 historical source references** now resolve to verified commit-pinned files, **two current links** are corrected in their current documents, and **one local runtime-data reference** remains an explicit exception. This count covers that candidate list; it is not a census of every inline path in the repository.

The complete [JSON register](historical-source-index.json) and [CSV register](historical-source-index.csv) include original document/line/target, full commit, source path, Git blob SHA-1, source SHA-256, line count and verification method. Git blob identities are recomputed from returned bytes. Available local history is used directly; the GitHub connector supplied two historical commit trees and missing source blobs. Source-line bounds are checked where a target has `#L…`. A valid link does not revalidate the claim made at that line.

## Review versions

| Historical review | Source snapshot | References | Provenance limit |
| --- | --- | ---: | --- |
| [architecture/2026-11-25-last-42-commits-review.md](architecture/2026-11-25-last-42-commits-review.md) | [`97dd9c843cbe`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/97dd9c843cbe166823bd0e130be87195262b85b8) | 30 | Stated checkout or reviewed range endpoint |
| [architecture/2026-11-26-post-repair-and-experiment-review.md](architecture/2026-11-26-post-repair-and-experiment-review.md) | [`113528c9ed5c`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/113528c9ed5c3e27112115699c845b380b0a46dd) | 11 | Stated checkout or reviewed range endpoint |
| [architecture/2026-11-26-review-through-a5e4086.md](architecture/2026-11-26-review-through-a5e4086.md) | [`a5e408686555`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/a5e408686555f423191f5753e5dd8164604aa945) | 11 | Stated checkout or reviewed range endpoint |
| [architecture/astra-review/market-extension/REPORT.md](architecture/astra-review/market-extension/REPORT.md) | [`ea90c98eaf80`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/ea90c98eaf80e341ee2515786700e0e5d6f2842f) | 3 | Stated checkout or reviewed range endpoint |
| [architecture/codebase-structure-review.md](architecture/codebase-structure-review.md) | [`6f2abe50d287`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/6f2abe50d28773cd92a3d542c33056d0ceaf35dc) | 1 | Working-tree review; uncommitted differences unknown |
| [architecture/ensemble-gateway-design-review.md](architecture/ensemble-gateway-design-review.md) | [`c2eec08b2ab6`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/c2eec08b2ab63f61be26f59b390527bff65b1784) | 2 | Stated checkout or reviewed range endpoint |
| [architecture/ensemble-gateway-design.md](architecture/ensemble-gateway-design.md) | [`c2eec08b2ab6`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/c2eec08b2ab63f61be26f59b390527bff65b1784) | 1 | Stated checkout or reviewed range endpoint |

## Restored historical references

Each row preserves the old review location and points to the source version used for navigation.

### 2026-11-25-last-42-commits-review.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 29 | `unified_book_helpers.py#L29` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/unified_book_helpers.py#L29) |
| 29 | `ensemble_study.py#L115` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ensemble_study.py#L115) |
| 29 | `ignition_upgrade_ablation_study.py#L69` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ignition_upgrade_ablation_study.py#L69) |
| 37 | `champion_forward_journal.py#L35` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_forward_journal.py#L35) |
| 37 | `champion_v2_journal.py#L127` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_journal.py#L127) |
| 45 | `champion_forward_journal.py#L395` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_forward_journal.py#L395) |
| 49 | `champion_forward_journal.py#L431` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_forward_journal.py#L431) |
| 55 | `multi_horizon_book.py#L265` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/domain/multi_horizon_book.py#L265) |
| 63 | `ensemble_study.py#L279` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ensemble_study.py#L279) |
| 63 | `ensemble_study.py#L356` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ensemble_study.py#L356) |
| 69 | `ignition_upgrade_ablation_study.py#L147` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ignition_upgrade_ablation_study.py#L147) |
| 69 | `champion_v2_verification.py#L332` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_verification.py#L332) |
| 69 | `ignition_upgrades.py#L135` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/domain/ignition_upgrades.py#L135) |
| 81 | `champion_v2_verification.py#L113` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_verification.py#L113) |
| 81 | `champion_v2_journal.py#L69` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_journal.py#L69) |
| 81 | `champion_v2_journal.py#L306` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_journal.py#L306) |
| 87 | `twenty_window_macro_quadrant_study.py#L531` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/twenty_window_macro_quadrant_study.py#L531) |
| 97 | `ensemble_study.py#L227` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ensemble_study.py#L227) |
| 98 | `macro_quadrant_overlay.py#L267` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/domain/macro_quadrant_overlay.py#L267) |
| 98 | `twenty_window_macro_quadrant_study.py#L140` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/twenty_window_macro_quadrant_study.py#L140) |
| 99 | `twenty_window_macro_quadrant_study.py#L392` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/twenty_window_macro_quadrant_study.py#L392) |
| 100 | `ensemble_study.py#L66` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/ensemble_study.py#L66) |
| 101 | `optimal_exit_study.py#L135` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/optimal_exit_study.py#L135) |
| 101 | `ignition_upgrades.py#L135` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/domain/ignition_upgrades.py#L135) |
| 102 | `twenty_window_macro_quadrant_study.py#L541` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/twenty_window_macro_quadrant_study.py#L541) |
| 108 | `champion_v2_journal.py#L232` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_journal.py#L232) |
| 108 | `champion_v2_journal.py#L369` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/champion_v2_journal.py#L369) |
| 108 | `operational_health.py#L126` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/operational_health.py#L126) |
| 114 | `smart_execution_sim.py#L90` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/smart_execution_sim.py#L90) |
| 114 | `smart_execution_sim.py#L195` | [97dd9c843cbe source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/97dd9c843cbe166823bd0e130be87195262b85b8/gym-core/src/gym/services/experiments/smart_execution_sim.py#L195) |

### 2026-11-26-post-repair-and-experiment-review.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 25 | `treasury_liquidity_and_fx_study.py#L158` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L158) |
| 40 | `treasury_liquidity_and_fx_study.py#L105` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L105) |
| 42 | `treasury_liquidity_and_fx_study.py#L218` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L218) |
| 48 | `champion_forward_journal.py#L469` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/champion_forward_journal.py#L469) |
| 48 | `champion_forward_journal.py#L168` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/champion_forward_journal.py#L168) |
| 50 | `champion_forward_journal.py#L289` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/champion_forward_journal.py#L289) |
| 50 | `champion_v2_journal.py#L349` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/champion_v2_journal.py#L349) |
| 56 | `treasury_liquidity_and_fx_study.py#L32` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L32) |
| 56 | `venue_clocks_cadence_and_breakeven_study.py#L45` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/venue_clocks_cadence_and_breakeven_study.py#L45) |
| 58 | `venue_clocks_cadence_and_breakeven_study.py#L89` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/venue_clocks_cadence_and_breakeven_study.py#L89) |
| 60 | `venue_clocks_cadence_and_breakeven_study.py#L148` | [113528c9ed5c source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/113528c9ed5c3e27112115699c845b380b0a46dd/gym-core/src/gym/services/experiments/venue_clocks_cadence_and_breakeven_study.py#L148) |

### 2026-11-26-review-through-a5e4086.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 9 | `treasury_liquidity_and_fx_study.py#L102` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L102) |
| 9 | `treasury_liquidity_and_fx_study.py#L186` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L186) |
| 10 | `champion_forward_journal.py#L526` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/champion_forward_journal.py#L526) |
| 10 | `champion_forward_journal.py#L627` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/champion_forward_journal.py#L627) |
| 11 | `rare_micro_signal_portfolio_study.py#L118` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/rare_micro_signal_portfolio_study.py#L118) |
| 12 | `remaining_cross_layer_suite_study.py#L153` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/remaining_cross_layer_suite_study.py#L153) |
| 13 | `treasury_liquidity_and_fx_study.py#L294` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/treasury_liquidity_and_fx_study.py#L294) |
| 14 | `cross_layer_diagnostic_study.py#L399` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/cross_layer_diagnostic_study.py#L399) |
| 15 | `rare_micro_signal_portfolio_study.py#L181` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/rare_micro_signal_portfolio_study.py#L181) |
| 16 | `venue_clocks_cadence_and_breakeven_study.py#L186` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/venue_clocks_cadence_and_breakeven_study.py#L186) |
| 25 | `remaining_cross_layer_suite_study.py#L124` | [a5e408686555 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/a5e408686555f423191f5753e5dd8164604aa945/gym-core/src/gym/services/experiments/remaining_cross_layer_suite_study.py#L124) |

### REPORT.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 22 | `admm_helpers.py` | [ea90c98eaf80 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ea90c98eaf80e341ee2515786700e0e5d6f2842f/gym-core/src/gym/services/experiments/admm_helpers.py) |
| 22 | `promoted_portfolio.py` | [ea90c98eaf80 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ea90c98eaf80e341ee2515786700e0e5d6f2842f/gym-core/src/gym/services/promoted_portfolio.py) |
| 22 | `champion_v2_journal.py` | [ea90c98eaf80 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ea90c98eaf80e341ee2515786700e0e5d6f2842f/gym-core/src/gym/services/experiments/champion_v2_journal.py) |

### codebase-structure-review.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 63 | `offline_recovery.rs` | [6f2abe50d287 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/executor/exec-svc/src/offline_recovery.rs) |

### ensemble-gateway-design-review.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 65 | `evaluate_candidates.py#L54` | [c2eec08b2ab6 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/c2eec08b2ab63f61be26f59b390527bff65b1784/gym-core/scripts/evaluate_candidates.py#L54) |
| 65 | `evaluate_candidates.py#L279` | [c2eec08b2ab6 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/c2eec08b2ab63f61be26f59b390527bff65b1784/gym-core/scripts/evaluate_candidates.py#L279) |

### ensemble-gateway-design.md

| Review line | Original source target | Verified source |
| ---: | --- | --- |
| 17 | `evaluate_candidates.py` | [c2eec08b2ab6 source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/c2eec08b2ab63f61be26f59b390527bff65b1784/gym-core/scripts/evaluate_candidates.py) |

## Current links and runtime exception

- The [main documentation index](README.md) now links to [current source owners](current-ownership.md#current-source-owners) instead of the removed `services/experiments/README.md`.
- The [service-security status](../executor/docs/service-security-status.md) now reaches the existing [16 November executor review archive](../evidence/archive/executor/2026-11-16-review-branches.md). Its dated wording and declined off-machine scope are preserved.
- `data/live/structured_fees.json`, referenced by the historical [profitable-system plan](profitable-system-plan.md), is operator-local runtime data rather than a tracked source file. Its absence is disclosed, with no synthetic replacement or new rights/fee claim.

Future source moves should update current navigation and append a historical mapping when necessary. Retaining a compatibility path is preferable to deleting it without consumer and checkpoint evidence; see [current ownership](current-ownership.md#compatibility-and-retirement).
