# Paper-pilot research log

- **December 3, 2026.** Registered a controlled test of return timing, checkpoint decisions, executable quantities, cash-flow valuation, and crash recovery. The unit of observation is a synthetic fixture. The app code is pinned to `44a025f`. The paper and checkpoint claim boundaries are evaluated separately.
- **Protocol locked.** Commit `e417202` freezes five hypotheses, expected values, and the stopping rule before the first fixture run.
- **Inner loop.** Ran 29 registered scenarios on Python 3.11.9. The next run produced identical JSON. Three existing targeted regressions passed.
- **Outer loop.** Prioritize the two checkpoint-evaluator defects. Preserve depth and cash-flow controls as integration fixtures. Test the prototype's recovery design through the scheduler before adopting it. This completes the bounded fixture study and updates the unified implementation plan. [Results and follow-up checks](findings.md)
- **Plan review.** Checked the one-venue completion criteria, scheduler dependency, and evidence-window conflict. The first paper milestone runs the job directly on an isolated account. Preregistration and scheduler verification precede forward collection. [Final plan](../../../docs/architecture/2026-12-02-comprehensive-review.md#delivery-and-rollout)
