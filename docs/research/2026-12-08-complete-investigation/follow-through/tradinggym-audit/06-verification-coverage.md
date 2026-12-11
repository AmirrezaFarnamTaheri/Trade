# Verification, provenance and coverage

Audited commit: `3459570ee606ccaf9a794bd7588503891012242f`. This is a completed investigation of the available evidence, with explicit qualification and coverage limits. All **1,651 tracked paths** have a byte/hash inventory and conservative disposition. They do not all have a full semantic review.

## Actual team source coverage

Reconciled unique-file states: **mechanical only: 1,354; search only: 13; semantic full: 214; semantic targeted: 70**. The union of full or targeted semantic reads is **284 files**. A full-file read is a reviewer coverage statement, not proof of correctness. A targeted read covers only recorded slices. Test execution, search, syntax parsing and hashes are separate evidence and do not inflate semantic counts. Every remaining path is explicitly mechanical/search-only in `repository-inventory.csv` and `audit-coverage-summary.json`.

The initial architecture ledger records 16 full reads, 41 targeted reads and 19 search-only inspections. The initial quant ledger records 81 full reads, 11 partial reads, 23 mechanical validations and two search-only inspections. The additional API/UI/runtime, domain, Rust/operations and data-integration reviews are recorded separately in `09-coverage.csv` through `12-coverage.csv`. Root and outside-in reviews add documented control-flow and policy inspection. The union above deduplicates all these ledgers by repository path and preserves the strongest documented inspection status.

The 50-requirement outside-in comparison is a capability map, not a claim that all 50 requirements are satisfied. `domain-coverage.csv` records domains A–Y plus three independently developed cross-domain questions. The 44 module assessments overlap in scope and are deliberately not averaged into a single readiness score.

## Verification outcomes

| Check | Outcome | Scope |
| --- | --- | --- |
| Local locked Python | 2,562 passed; 28 skipped; 35 subtests; 3 warnings; 164.13 seconds | All collected tests under the supplied dependency groups |
| Skips | 18 Rust-kernel; 5 DPAPI; 2 scheduled-task; 2 PowerShell publication; 1 Windows Job Objects | Environment-specific checks remain open |
| Initial test attempt | 2,462 passed; 89 failed; 11 errors; 28 skipped | The 4.9 GB `/tmp` volume was below a legitimate 5 GiB guard; rerunning on workspace storage passed without changing the guard |
| Ruff / complexity | Pass; zero functions over 20 and zero ratchet problems | Style and complexity checks do not prove correctness |
| Root counterexample repeats | Checkpoint, qualification, DSR, treasury, allocator, forward identity/marks/quality, export, offline review, FX, exit depth and covariance | Synthetic fixtures exercise the identified original Python functions; E02 is a source-derived arithmetic trace |
| Manifest binding | Root repeated the reviewer's synthetic data-binding model | Uses repository signing functions; does not execute the Windows updater or establish an installed-host exploit |
| Numerical positive checks | All 58 GRU parameters in each of two tasks; 100 × 64 risk corners; four ADMM oracles | Bounded inputs; no alpha or capacity claim |
| Manifest / parity | 22 of 22 file hashes match; 366 recorded transition pairs agree | No fresh historical replay because two raw archives are absent |
| CI at the audited commit | Linux/Windows Rust, Chrome/Edge, 49 critical mutants, SBOM, service isolation and synthetic restore passed | Evidence from remote runners, not execution on the owner's installed host |
| Weekly CI at the same commit | Failed: scanner and extended mutation jobs | 2,057 mutants killed; 1,421 survived; four timed out; dependency audits skipped after scan failure |
| Local browser | Attempted; binary missing and download returned HTTP 403 | The completed Node DOM probe is not a real browser check |
| Actual host / private account | Not accessed | Current installation, credentials, STOP latency, venue lifecycle and representative restore remain UNVERIFIED |

Detailed attempts, commands, results and limits are in `command-log.csv`, the original logs/XML and reports 04 and 09–12. The supplied audit probes use synthetic or offline fixtures. The original instant-gate CLI was never invoked against the owner's market databases. Reproduction instructions authorize no authenticated venue action.

## Evidence classes

1. **Executed local original-source fixtures:** reproduce a bounded code behavior; depend on the fixture and mocked components explicitly identified.
2. **Independent numerical oracle:** validates a mathematical relationship on the declared input set; does not validate forecast utility.
3. **Source trace:** supports reachability and control-flow claims. Rust E02 was not executed natively.
4. **CI at the exact commit:** inspected through GitHub. Results belong to the named remote jobs, not the local environment or installed host.
5. **Committed receipt:** records a historical result. Checksum agreement does not independently regenerate or authenticate the underlying events.
6. **Current primary external document:** supports comparator, license or API facts. Applicable terms and the acquisition date still require separate evidence.
7. **Judgment or proposal:** a reasoned inference from the evidence, not an observed business outcome.

## Reproduction

Use the pinned checkout and a separate environment. From `Trade/gym-core`, synchronize the lockfile with the dev, research and verification groups into an audit-directory virtual environment. Set `PYTHONDONTWRITEBYTECODE=1` and run the saved audit scripts from their audit directory. `root-reproduce.py` repeats the initial high-priority fixtures and writes its outputs to `root-reproductions/`. `root-additional-probes.py` repeats the three supplemental reviewer probes under distinct root result filenames.

The source path constants document the original workspace. When relocating the package, point them at a clean checkout of the audited SHA. The full-suite command uses an explicit workspace temporary directory so the legitimate disk floor remains active. Native Windows, Rust and browser checks require the disclosed environments; their absence must not be converted into a pass. Several probes deliberately use mocks to isolate a predicate; their result scope identifies those seams.

## Open evidence requests, not present findings of failure

- The two exact raw market archives named in `archived_inputs.json`, with permitted rights and source/vintage provenance.
- The 12 private `.pi` receipts listed in `evidence/INDEX.json`, plus the actual installed build, service, principal and access-control state.
- Independent terminal custodian identity, release process and authorized fixed evidence packet.
- Real applicable fee tiers, historical instrument specifications, matched book/capacity samples and venue lifecycle evidence.
- Actual backup policy, key-recovery process, representative restore and operator absence/incident workflow.
- Owner's current product-policy decision, effort budget, intended endpoint and value metrics.
- Dataset acquisition dates, applicable terms or agreements, and jurisdiction/account facts where required for the intended expanded use.

These are deliberately left UNVERIFIED. The audit requested no credentials, placed no orders, installed no production service, changed no backup policy, opened no future held-out data, published no issues or comments and modified no tracked repository file. The report's scope does not establish those missing facts.
