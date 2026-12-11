# Architecture synthesis accuracy check

Status: COMPLETE. Reviewer: architecture. Date: 2026-12-08. Pinned source: 3459570ee606ccaf9a794bd7588503891012242f.
Scope: full bounded read of `TradingGYM-Audit.md` (271 lines) and `07-roadmap.md` (287 lines) against completed architecture findings. No source investigation, testing expansion or edits to root deliverables.

## Material corrections

### SC-01 — Do not archive runtime paths whose consumers remain unknown

Location: `07-roadmap.md:214–222`, R19, especially “archive uncertain paths instead of deletion.” The main synthesis correctly says to retire only proven unused paths, but this rollback instruction can still authorize a path move that breaks an unknown external notebook, scheduled task or public-library consumer. The all-file disposition register explicitly retains unknown paths; the legacy namespace also has 2027-02-08 continuity obligations. Archiving is a good default for historical evidence, but is not automatically safe for importable/executable code.

Recommended replacement: “Retain uncertain runtime paths in place. Move/archive a runtime path only after checking internal, dynamic, external notebook/API, scheduled-task/Windows and CI consumers, plus frozen-reference/checkpoint obligations. Archive historical documentation/evidence with stable indexes; preserve compatibility until its explicit removal criterion.” Add external consumers and continuity obligations to R19 acceptance. No implementation is classified proven dead by the architecture subaudit.

### SC-02 — Contain ARCH-06 before the long data-collection workstream

Locations: `07-roadmap.md:84–92` R06 and `:184–192` R16. ARCH-06 currently appears only under the 30–90-day matched-data program, dependent on R04/R05. Its observed defect already has a small independent containment: stop showing an age/skew-unqualified cross-venue basis as Live, preserve/display source timestamps, and mark incomparable observations unavailable. Waiting for new representative market evidence is unnecessary for that correction.

Recommended change: add ARCH-06 containment to R06/immediate UX truthfulness (or a small independent near-term item). Keep representative synchronized data/cost/capacity collection and policy calibration in R16. Acceptance for immediate containment: the existing 2020/2026 synthetic quote pair cannot produce an unlabeled current basis; build time remains distinct from quote time. This is a read-only presentation correction, not a claim that deployed data or funded execution was affected.

### SC-03 — Give the fixed checkpoint its actual date rather than a 90-day scheduling bucket

Location: `07-roadmap.md:26` R20 horizon “90 days,” with fixed February 8, 2027 UTC checkpoint in the header/body. From the December 8, 2026 audit date, the fixed checkpoint is 62 days away. The exact date is otherwise clear, but dependency planning must not allow the 90-day bucket to become its due date.

Recommended horizon: “2027-02-08 UTC — fixed checkpoint (62 days from audit).” If the observation horizon or required gates cannot complete by that date, record UNKNOWN/NO-GO or an explicitly ratified policy decision; do not silently slide the checkpoint or compress prospective evidence. Existing R20 acceptance already supports this qualification.

## Reconciliation

No additional material architecture factual mismatch was identified. The synthesis accurately preserves the source-level versus runtime distinction, the failed local browser attempt, protected Rust separation, no-native-cancel-transport qualification, zero-domain-upward static result, intentional local cycles, frozen scientific lineages, broad-review coverage limitations and non-automatic dead-code classification. Its selective-consolidation recommendation matches the final architecture evidence. Quantitative/security/external factual claims remain with their assigned reviewers.

Final checkpoint: review complete; three bounded corrections above; root files untouched. No new product tests or broad investigation.
