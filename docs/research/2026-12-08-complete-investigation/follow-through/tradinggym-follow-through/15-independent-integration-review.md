# Independent final integration review

Status: **COMPLETE, independently rechecked**. Owner: `/root/desk_remediation`.

The bounded review found three concrete numerical/time-boundary defects. Root corrected them, and all three original synthetic probes now agree with independent expectations. **No remaining concrete source blocker was found in the reviewed changes. Native Windows behavior remains a separate CI acceptance gate.**

## Reviewed scope

- `gym-core/scripts/instant_gate_check.py`: fixed historical clocks, owned exposure, cost/valuation semantics and diagnostic authority.
- `gym-core/src/gym/services/governance/qualification.py`: invalid evidence, paired benchmark scope and no qualification from caller assertions.
- `gym-core/src/gym/domain/quant_v3_gates.py` and `signal_gatekeeper.py`: canonical DSR inputs, conditional joint power and shortfall refusal.
- `scripts/windows/ManifestSignature.ps1` and `Update-ReadOnlyExecutor.ps1`: one acquired manifest byte sequence, signature/parse/retention identity, pinned binary streams, and stopped/disabled service boundaries.

The reviewer made no production edits. Root owned the corrections. The performance/bootstrap work owned by remaining_ledger was not modified or independently expanded here.

## Findings and closure

| ID | Before | Root correction | Independent after result |
|---|---|---|---|
| INT-01 | Six identical0.1 returns reported annual Sharpe1.2567×10^17. Constant resamples could report joint power1.0 because sum/n rounding manufactured tiny variance. | Robust mean/stdev with no variance floor; undefined DSR draws are counted and cannot satisfy the power target. | All12 constant metric scenarios have undefined Sharpe/DSR. All12 constant power scenarios have zero joint pass rate, five undefined draws, and no acceptance. |
| INT-02 | Carried positions bought at100 before cutoff and marked200 at cutoff produced reported holdout+9970bps, although the cutoff-open-to-terminal return was−15bps. | Rebase each venue at current-cutoff opening NAV before pending trades; allocate the earlier interval to development at the exact cutoff and exclude it from holdout placebo. | Reported−14.999999999999458bps matches the independent−15bps oracle. Both venue opening NAV values and the actual basis are explicit. |
| INT-03 | A complete hourly clock ended with inventory marked at the final bar open. A held final-hour100→200 move was omitted despite the close being used by the signal. | Mark the final owned interval at its observed close; disclose marked_at/mark_basis and retain open inventory without fictional liquidation. | TerminalNAV1.997004493260109835247129306 and9970.044932601098bps match the independent final-close valuation. marked_at is the exclusive stop, basis is final observed bar close, liquidation_performed is false. |

Before and after receipts are separate files under `15-integration-probes`; no before result was overwritten. `run_diagnostic_probes.py` reconstructs the fixed synthetic cases and requires a new output label. Every recheck binds all six reviewed source hashes. Those hashes remained unchanged through the independent after check.

## Governance and statistical scope

The scorecard always returns NOT_ESTABLISHED, funded_authority=false and independent_final_evidence=false. Passing caller-supplied diagnostic checks remains CHECKS_PASSED_UNBOUND. Common clocks, all required cost surfaces, family baselines, finite statistics, exact boolean declarations, policy digest syntax and opportunity counts are checked before the scored path. Family comparisons are explicitly exploratory paired comparisons, with no joint family-level qualification claim.

The primary DSR and compatibility alias share the canonical implementation and require an explicit empirical trial-Sharpe variance for multiple trials. Independent SciPy CDF/quantile evaluation of three stated parameter scenarios matched both entry points within1.12×10^-16. The non-Gaussian example gives0.9003968344493904; the check establishes formula consistency under declared inputs, not provenance of a real trial census.

Joint power counts simultaneous DSR/e-process success, rather than separately adequate marginal rates. The simulation now describes its IID block-resampling and Gaussian DSR moment assumptions and explicitly states that it does not establish market power. An independently justified e-process bound remains caller-supplied. The fixed report does not infer a fresh sealed holdout, an installed executor state or funded authority.

Root also corrected a shortfall gate that could admit nonfinite inputs. Independent after checks exercised all seven scalar inputs with NaN and both infinities, plus overflow in cost sum, hurdle and net edge:24 invalid cases all returned(False,None,None). A finite control had total cost10, hurdle15 and net edge20, returning(True,20,15). This additional fix was discovered/owned by root; the reviewer verified its bounded behavior.

## Windows manifest and publication review

The updater now obtains one bounded byte array under a read handle that denies write/delete sharing while the snapshot is acquired. Strict UTF-8 decoding and optional BOM removal affect the parser text only; raw signature verification and retained manifest use the same original bytes. The fixed filename allowlist, duplicate rejection and complete-bundle requirement remain in force.

Binary content is still hashed from pinned read streams, copied from those streams into staged files, flushed and rehashed before publication. The fixed service identity, STOPPED/DISABLED checks, protected backup/marker, reverse-order rollback and no-start/no-funded-authority boundaries remain unchanged by the reviewed diff. No second read of the mutable manifest path supplies approved hashes, signed data or retained manifest bytes.

No additional concrete authority or byte-identity regression was found in this bounded source review. **PowerShell is absent in this environment.** Python static checks cannot prove Win32 file sharing, ECDSA runtime compatibility, ACLs, SCM tokens or installed-host behavior. These remain the actual Windows CI/host acceptance gate; this report claims no native Windows pass.

## Verification receipts

| Verification | Observed result |
|---|---|
| Existing six scoped modules before the new edge fixtures |79 passed in2.18s|
| Independent six scoped modules after root fixes |117 passed in2.25s|
| Independent DSR formula scenarios |3 matched within1.12×10^-16|
| Shortfall invalid/overflow cases |24 refused; finite arithmetic control passed|
| Independent temporal fixtures |Cutoff-open and final-close oracles agree|
| Windows |Static/source review only; native execution outstanding|

The six scoped modules are test_instant_diagnostic_regressions.py, test_followthrough_governance.py, test_qualification_gates.py, test_quant_v3_and_hardening.py, test_windows_service_access_gates.py and test_windows_vm_integration.py. The last two are explicitly static tests.

Root's separately saved regression records show90 tests/34 failures before its correction stage and106 passing tests after; those root suites changed in size as endpoint/overflow cases were added. They are retained as development evidence, not presented as an identical-test-set independent comparison. The reviewer's final117-case run and exact before/after scenario receipts are the acceptance evidence here.

## Practical limits

The synthetic fixtures establish deterministic accounting and refusal behavior; they are not observed strategy performance, a fresh prospective cohort, calibrated venue costs, executable liquidation depth or a release authorization. Qualification remains not established. The review covers the requested source changes and the explicit added shortfall guard; it does not claim whole-project correctness. No additional feature work or account/broker action occurred.
