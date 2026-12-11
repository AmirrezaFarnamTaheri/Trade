# Retained reference resolutions

This sidecar restores navigation without changing historical report text. The [machine-readable register](reference-resolutions.json) records exact source hashes, archive members and reviewed commits. The original [historical source index](../historical-source-index.md) remains unchanged.

## Missing portfolio design restored

The restored [portfolio contract design](2026-12-08-complete-investigation/autonomous-finance/agents/02-portfolio/contracts.ts) is the exact `agents/02-portfolio/contracts.ts` member of the retained complete research archive. Its SHA-256 is `95f637b9ae17b823bfda9d04e17027fed163786f6e15923b98e14211419e5340`, matching the original specialist [handoff manifest](2026-12-08-complete-investigation/autonomous-finance/agents/02-portfolio/handoff-manifest.json). This recovers a historical design reference; the native portfolio service remains the runtime owner.

## Copied package indexes

These retained references point to canonical files whose bytes match the corresponding retained archive member. The copied source documents are preserved.

| Original document and target | Retained canonical file |
| --- | --- |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `TradingGYM-Audit.md` | [TradingGYM-Audit.md](2026-12-08-complete-investigation/audit/TradingGYM-Audit.md) |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `findings.csv` | [findings.csv](2026-12-08-complete-investigation/audit/findings.csv) |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `08-executive-questions.md` | [08-executive-questions.md](2026-12-08-complete-investigation/audit/08-executive-questions.md) |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `02-architecture-file-disposition.csv` | [02-architecture-file-disposition.csv](2026-12-08-complete-investigation/audit/02-architecture-file-disposition.csv) |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `PROGRESS.md` | [PROGRESS.md](2026-12-08-complete-investigation/audit/PROGRESS.md) |
| [DELIVERABLES.md](2026-12-08-complete-investigation/follow-through/tradinggym-audit/DELIVERABLES.md) → `07-roadmap.md` | [07-roadmap.md](2026-12-08-complete-investigation/audit/07-roadmap.md) |
| [N-practical-experiments-and-reproducibility.md](2026-12-08-complete-investigation/autonomous-finance/agents/12-strategy/review-snapshots/N-practical-experiments-and-reproducibility.md) → `N-experiment-register.json` | [N-experiment-register.json](2026-12-08-complete-investigation/autonomous-finance/N-experiment-register.json) |

## Reviewed source anchors

The November 24 working-tree review named commit `6f2abe50d28773cd92a3d542c33056d0ceaf35dc`. The six anchors below exist in the exact files at that commit. Its source files have since been shortened or reorganized. As in the earlier source index, a commit pointer does not reconstruct uncommitted review-time changes or revalidate the old finding.

| Historical target | Verified source at the reviewed commit |
| --- | --- |
| `services/research_actions.py#L769` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/services/research_actions.py#L769) |
| `services/portfolio.py#L151` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/services/portfolio.py#L151) |
| `domain/market_models.py#L370` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/domain/market_models.py#L370) |
| `services/portfolio.py#L516` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/services/portfolio.py#L516) |
| `services/portfolio.py#L820` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/services/portfolio.py#L820) |
| `services/portfolio.py#L965` | [Source](https://github.com/AmirrezaFarnamTaheri/Trade/blob/6f2abe50d28773cd92a3d542c33056d0ceaf35dc/gym-core/src/gym/services/portfolio.py#L965) |

The [offline audit](../../scripts/audit_documentation.py) uses these mappings when classifying historical navigation. It reports current links separately and preserves unresolved advisory references. New active guides should link to the current source owner, while historical reviews retain their original source version.
