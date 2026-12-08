# Quantitative synthesis red-team check

**Status: complete, 2026-12-08.** Reviewed all269 lines of `TradingGYM-Audit.md` and all163 lines of `08-executive-questions.md`, against saved quant findings/probes and prior full source reads. No root report was edited. No new broad research or testing was performed.

## Overall judgment

No material numerical contradiction was found. The synthesis preserves the essential distinctions: helper versus actual scheduled reach; missing edge versus proven negative edge; internal parity versus original-market replay; mathematical correctness versus predictive or funded readiness. The fee example is correctly labeled illustrative, the current zero-fill receipts are not portrayed as profitable, and the synthetic entry-gap result is not misrepresented as a complete G2 or funded bypass. The bounded negative/positive conclusions are supported.

## Recommended corrections

1. **Executive Q19, line79 — do not imply independent final custody is already operating.** “Continue … independent custody …” sounds like an achieved capability. The canonical prospective code deliberately reports independent custody false/NOT_ESTABLISHED, and completed external final custody is an unresolved evidence gate. Suggested replacement: “Continue zero funded-loss authority, separation of custody roles, exact accounting, conservative uncertainty, negative-test/oracle work and frozen trial history; require independently controlled terminal evidence before qualification.” This is a material claim-precision correction, not a new defect.

2. **Main findings table, line43 — replace “Empty common samples” with “absent common timestamps.”** Q01 used a120-return strategy fixture with an empty common-timestamp vector. It did not demonstrate that a zero-length strategy return series passes the minimum-observation check. The remainder of the row is correct. Suggested wording: “Absent common timestamps, empty stress curves, mismatched benchmark lengths and NaN statistics can independently return QUALIFIED.”

3. **Main lines68–70 / [S4] — cite the actual numerical evidence for the risk/GRU claims.** [S4] points only to `target_portfolio_planner.py`; that source does not establish the reported100×64 risk enumeration or58-parameter GRU results. The numbers are correct, but the adjacent reference is incomplete. Add the included `quant_governance_probe_results.json` (risk/legacy optimizer) and `quant_evidence_probe_results.json` (GRU), or their entries in the final evidence manifest. Keep [S4] for the certified target planner. This is citation repair, not a numerical correction.

4. **Main lines88–90 / [S8]/[S9] — add two directly supporting repository references.** [S8] links only v1 while the paragraph includes v2 counts; add `evidence/forward/champion-v2-forward-score.json`. [S9] links the portfolio report but the paragraph also reports18-strategy DSR values; add `evidence/studies/v3-adaptive-engine/18-strategy-dsr-fx-slippage-audit.md`. All quoted values match the saved evidence. Pin the additions to the same audited SHA.

## URL checks and retained caveats

All nine repository blob references in the main report use the correct pinned SHA, resolve to existing checkout files, and have valid line ranges where specified. No malformed pinned source URL was found. External framework/license pages, CI status and Windows/security assertions are owned by the other reviews; this bounded quantitative check did not re-research or independently certify them.

The90-day roadmap correctly says inadequate evidence cannot be made sufficient by the February date. If space permits, retain one explicit sentence that the prospective duration is determined by the preregistered effect, variance/dependence and opportunity frequency; a90-day planning horizon is not a universal statistical sufficiency claim. The current text already substantially conveys this, so this is optional.

No need to elevate Q04/Q11 into the executive finding table: their contained/deferred scope is appropriately reflected in the full register and executive Q9. No need to weaken the strong canonical-kernel assessment; its scope caveats are present.

## Resume checkpoint

Complete. Parent can apply the four narrow editorial corrections above. All review work is recoverable in this file. Root reports remain unchanged.
