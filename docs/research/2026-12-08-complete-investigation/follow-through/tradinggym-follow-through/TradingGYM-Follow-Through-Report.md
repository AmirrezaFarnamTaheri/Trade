# TradingGYM — completion of the audit and research follow-through

**8 December 2026 · Independent audit, external research and reinforcement-learning workstreams**

**The executable local follow-through is complete and verified.** Every one of the 157 overlapping source records has an explicit disposition: **48 scoped records are closed**, while **109 retain stated empirical, platform, policy, authority or future-date conditions**. These conditions are not represented as completed studies or accepted deployment.

The local review branch is `research/follow-through-2026-12-08`, at commit `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. It contains 111 changed files across two commits, with a clean worktree. The GitHub publishing tool rejected the prepared review-tree write with the message **“user rejected MCP tool call.”** No review branch, remote commit or CI run was created. Native Windows and real browser acceptance therefore remain open. The complete patch and verified Git bundle are supplied for review and resumption.

## 1. Scope and evidence standard

This pass reconciles the original 360° project investigation with the comprehensive external research and dedicated reinforcement-learning investigation. The original audit had delivered 46 requested output categories; the subsequent investigation had delivered 13 general research outputs, 16 RL outputs and 27 strategic answers. Those completed reports remain intact. This continuation implements their actionable findings and records a disposition for every recommendation, rather than treating an instruction to preserve or reject a feature as a missing implementation.

The consolidated register contains **157 source items: 32 audit findings, 28 roadmap items, 78 research recommendations and 19 proposed experiments**. These overlap: one accounting repair can satisfy a finding, contribute to a roadmap item and remove a prerequisite for several experiments. The register keeps their original acceptance criteria and dependencies. Counts therefore describe source-record dispositions, not 157 independent defects or 157 completed empirical studies.

Changes were developed in an isolated worktree from commit `3459570ee606ccaf9a794bd7588503891012242f`. Each reviewer maintained an incremental report, test receipts, source hashes and unresolved dependencies. The root consolidated those records, ran independent integration checks, and retained recovery checkpoints. Original historical reports, raw audit evidence and the frozen February 2027 protocol were preserved.

The completion flag means that the explicitly stated scope of a fix, review, rejection or bounded experiment was performed. It does not mean that a trading strategy acquired independent evidence of positive net returns. A negative adoption decision can complete an experiment; it cannot qualify the rejected component for production.

## 2. Financial correctness and portfolio behavior

### Cash, valuation and budget conservation

The repaired valuation code respects the direction of exchange rates. A portfolio worth USD 100 at USD 0.80 per USDT is worth 125 USDT. The earlier calculation produced 80 USDT. Independent fixtures now test the units and reciprocal conversion, rather than merely repeating the implementation's arithmetic.

Portfolio allocation and transfer advice now obey aggregate constraints. Published weights conserve the exact available budget, and transfer suggestions consume a shared source surplus as each proposal is allocated. A source with 300 available can no longer support 420 of combined suggestions. Missing asset marks remain unavailable; they do not silently become zero holdings, zero risk or a complete NAV. Gross custody, liabilities and net equity remain distinct quantities.

The CashBook mutation review found a real state-integrity error: a refused overdraft changed balances even though no posting was created. Posting now validates the amount, computes the candidate balance and prepares the record before committing either state mutation. Nonfinite amounts cannot poison subsequent arithmetic. Independent assertions verify both sides of the contract: an accepted posting changes balances and the posting history consistently, while a refused posting leaves both unchanged.

The final policy review found an additional exact-budget boundary: a valid 64-character decimal cash buffer could be rounded upward during finite-precision statistical calculations, leaving an overrun of 10⁻⁶². Independent cases also reproduced per-asset and correlation-group cap violations. The publication step now enforces those limits with exact rational arithmetic before flooring weights to the existing 12-place format. It only reduces existing exposure; unused headroom remains cash. Three before-failing monetary-boundary cases pass, and the complete relevant policy cohort passes 121 tests. The test does not impose an arbitrary tolerance that would permit negative residual cash.

### Finite execution and debt

The TMN carry simulator previously valued a complete exit even when the displayed exit liquidity was insufficient. It now consumes only the available modeled depth, retains unsold inventory and carries the residual debt. One finite-depth fixture leaves 19 units and 990 debt. A separate insolvent liquidation leaves 800 debt after the asset is exhausted. Neither case is reported as a clean, fully funded closeout.

This correction makes scenario accounting coherent. Applicable borrowing terms, renewal, redemption, actual market depth and permissions remain external inputs. Synthetic depth fixtures do not establish executable liquidity at an actual venue.

### Numerical models and optimization claims

The asynchronous covariance repair now either converges within its declared bound or refuses the result explicitly. A 20-asset positive-definite fixture is preserved to approximately 1.63e-16 relative error against an independent NumPy spectral calculation. Supported dimension and convergence limits are explicit. The change does not certify every covariance estimate or modify unrelated aligned-covariance paths.

The multiperiod challenger remains a bounded, cost-aware trajectory heuristic. Its label and comparator reflect that scope. A locally favorable output is not presented as a proof of global optimality. This distinction matters because a solver-style name can otherwise lend unwarranted authority to an advisory proposal.

Evidence: `02-financial-remediation.md`, its before/after JSON and independent tests; `09-mutation-remediation.md`; exact policy-budget receipts and final mutation register.

## 3. Statistical and temporal integrity

### Qualification, DSR and joint power

Qualification now refuses nonfinite statistics, invalid ranges, missing or unordered common clocks, incomplete cost series, inadequate attribution and malformed evidence identities. Benchmark-relative checks cannot be hidden behind a positive absolute return. The one-benchmark treasury case uses a paired comparison with its actual scope.

Caller-supplied arrays, hashes and Boolean assertions do not establish independent custody or provenance. Even when the local numerical checks pass, the packet remains `NOT_ESTABLISHED` with an explicit unbound diagnostic status. This prevents a caller from turning self-asserted evidence into an accepted strategy.

Deflated Sharpe calculations now delegate to one canonical implementation. Multiple trials require a positive, finite empirical variance of trial Sharpe ratios in consistent units. Sample length is not substituted for that cross-trial dispersion. Three independent numerical scenarios matched the canonical and compatibility paths within 1.12e-16 during integration review. Missing trial-census inputs remain unavailable.

The power simulator now counts simultaneous DSR and e-process success. Two marginal 80% pass rates can have only 60% joint success; the revised test demonstrates that distinction. Its IID block resampling, Gaussian DSR moment assumptions and supplied loss bound are stated as scenario assumptions. The result is not a measured probability of live trading success.

### Constant returns and unavailable uncertainty

Exact repeated nonzero returns exposed a numerical failure that zero-return tests had missed. Binary-float mean drift produced a tiny artificial variance and an enormous Sharpe ratio. A six-observation 0.1-return diagnostic had reported an annualized Sharpe around 1.26e17; a conditional power scenario could consequently report 100% success.

The corrections preserve exact constant observations and use robust mean/sample-dispersion calculations where appropriate. They do not floor legitimate small variance with an arbitrary epsilon. Adjacent-representable-float and rational controls distinguish genuinely small variation from exact degeneracy.

Bootstrap output now keeps undefined Sharpe draws explicit. If any draw has undefined or nonfinite Sharpe, the Sharpe interval and positive-Sharpe probability are unavailable, accompanied by defined/undefined draw counts. The compounded-return interval remains available across all valid return paths. The saved-run renderer safely displays the localized unavailable value and retains genuine numeric zeros. Constant benchmark and active-return series likewise cannot fabricate identifiable beta, correlation or information ratio.

### Hourly replay and the historical boundary

The hourly diagnostic now follows a self-financing ledger. A decision from a prior close trades at the next open. Holdings already owned earn the intervening price change. Fees change cash and inventory once. Daily returns compound portfolio-equity factors, and open terminal holdings are marked without inventing liquidation.

Independent review found two boundary errors after the first repair. First, the holdout denominator was still the previous development-period open. In a synthetic fixture, a doubling exactly into the holdout opening was incorrectly counted as a holdout gain. The reported result was about +9,970 basis points even though the only subsequent economic change was an exit fee. Revaluing carried inventory at the holdout opening before pending trades makes the result −15 basis points, matching the independent cash-flow calculation. Development retains its own boundary move, and the factors still reconcile to total NAV.

Second, a complete set of hourly bars could be marked at the final bar's open even though its close had been consumed. The final owned interval is now valued at that close, with an explicit endpoint and valuation basis. A separate full-window fixture verifies the correct final close while retaining terminal inventory. These are synthetic accounting checks; no historical market result was regenerated from unavailable owner data.

The historical loader enforces the fixed upper boundary before applying a latest-row limit. Feed diagnostics require valid, fresh, ordered and noncrossed observations with availability clocks at or before the cutoff. Future observations, expired rules and missing schemas refuse. Snapshot connectivity is still a snapshot diagnostic, not elapsed reliability evidence. The L1 order-book helper explicitly cannot establish executable full liquidation, shared capital feasibility or a prospective cohort.

A final finite-input check also found that NaN costs or infinite expected edge could pass the shortfall gate. All cost and edge inputs and aggregate arithmetic must now remain finite; invalid cases return refusal with unavailable numerical output.

Evidence: `04-governance-remediation.md`, `15-independent-integration-review.md/.json`, the independently retained before/after probes, `09-constant-series-before.json` and `09-constant-series-after.json`.

## 4. Forward evidence, product behavior and ownership

Forward registrations now bind explicit paper fee assumptions, causal immutable marks, configuration, executable Python/scripts, dependency locks and runtime identity. Mutable later candles cannot silently rewrite the evidence of an unchanged registered journal. Missing and stale marks remain unavailable. Registered paper-state metadata explicitly distinguishes virtual paper execution from an unobserved installed executor.

Minute-to-hour assembly rejects duplicate child clocks, incomplete hours and late arrivals under the relevant contract. Cohort state and deduplication are scoped to the cohort. Effective instrument rules and observation availability are checked against the diagnostic cutoff. Raw forecast ranks are described as score ranks; a ranking transform does not claim conformal coverage.

The Desk now reports allocator modes and integration evidence truthfully. Counterfactual outputs carry their scenario assumptions. Cross-venue basis comparisons require matched fresh clocks. The review queue uses stable newest-first pagination and an explicit refresh, so newly saved previews no longer disappear behind the original 500-row view. The Node contract harness verifies selected English and Persian generated labels, draft preservation and focus behavior. Native browser keyboard, layout and accessibility acceptance remains unestablished. Incident export uses a bounded allowlisted schema with credential-negative fixtures.

The portable paper report contains a versioned review-context packet, cost assumptions, missing/stale evidence states and a same-asset comparator status. It does not claim comparator parity when it has not been established. Five frozen synthetic scenarios generated 15 before/plain/after HTML reports and 30 hash-bound artifacts, reproduced twice. These are technical reproducibility checks. They do not substitute for observing whether an actual user makes a better repeated decision with the report.

Seven reverse-facade lookups were replaced with explicit leaf ownership and dependencies. Fresh-process import tests and existing parity fixtures cover the affected seams. No broad deletion was justified by unknown notebook, scheduled or external consumers. The retirement review is complete for the available evidence; compatibility surfaces remain where their removal was not proven safe.

Current documentation now maps ownership and separates current guidance from commit-pinned historical sources. The verifier checked 179 current links/anchors, 59 historical references to 28 blobs and 163 protected historical files. This repairs navigation without rewriting the project's older decisions into a false consensus.

Evidence: `03-desk-remediation.md`, `05-forward-data-remediation.md`, `07-architecture-remediation.md`, `08-portable-report.md` and `10-documentation-verification.json`.

## 5. Execution integrity, release boundaries and supply chain

Authenticated fencing anchors now reject negative ages, invalid negative timestamps and future-dated anchors. The exact freshness boundary remains inclusive. Native Rust fixtures exercise valid authenticated payloads at the boundary, expiry and integer extremes; they do not merely feed malformed signatures into a refusal path.

The Windows updater acquires one bounded immutable manifest snapshot. Parsing, signature verification and retained manifest evidence consume the same bytes. Source-executable streams remain pinned through verification and publication. Interleaving fixtures replace the original path after acquisition, then test the original byte identity. Stopped/disabled preflight, ACL checks, rollback and no-start boundaries remain part of the reviewed flow.

Dependency scans now retain independent execution and exit statuses even if another scanner fails. The workflow retains source identity and separate logs. The three historical Gitleaks findings were reviewed and suppressed only by their exact commit/path/rule/line fingerprints. A hydrated full-history scan checked 770 existing commits with no unignored findings. The changed tree and review-branch verification are recorded separately below.

Fresh RustSec findings required serde_json 1.0.157; a yanked pin-project-lite 0.2.17 entry was raised to 0.2.19. Post-update workspace and optional-kernel lockfile audits were clean in the recorded local run. The report retains the original findings and resulting lockfile hashes; a clean audit is bounded to the checked database and lockfiles, not a timeless guarantee.

The dated dependency register contains 145 lock/build entries. All 87 cached Rust crate archives were checked against lockfile checksums after fetching conditional Windows/WASM dependencies. The retained evidence contains 228 distinct license/notice files and 364 evidence files. Metadata still distinguishes declarations, actual notice files, installed versions and conditional/unresolved build entries. This inventory does not imply that missing historical market-data acquisition grants have been obtained.

The data register covers nine families, including the actual Wallex candles, Wallex books/trades and Nobitex quotes relevant to the checkpoint. Acquisition and intended-use entitlements that lack source records remain `UNKNOWN`. Public accessibility or a current web page is not evidence of a past license grant. A bounded search of available supplied files found reports rather than the needed raw owner archives; absence from that search is not proof that the archives do not exist elsewhere.

Evidence: `06-operations-remediation.md`, `10-documentation-rights.md/.json`, the dated repository data/dependency registers, `10-software-license-evidence.zip`, `12-cargo-audit-after.json`, `12-pip-audit.json` and the final verification manifest. Primary advisory pages: [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649.html) and [RUSTSEC-2026-0650](https://rustsec.org/advisories/RUSTSEC-2026-0650.html); the retained audit receipt records all detected advisories.

## 6. Completed bounded experiments and RL decisions

### External execution engine: measured negative adoption result

The selected conformance experiment pinned NautilusTrader 1.221.0, checked its license metadata and froze six small execution cases before comparison. Two engines and two repetitions produced 24 processes and 12 repeated comparisons. The native reference source was reconstructed from its exact frozen hash after a later unrelated CashBook repair moved the shared source; results were rerun without silently changing the experimental reference.

Gross fill price and quantity can agree while accounting semantics differ. For a 1-unit purchase at 102, the native received-asset fee model leaves 898 USDT and 0.999 BTC; the selected external configuration leaves 897.898 USDT and 1 BTC. Their immediate marked NAV can agree while balances and subsequent behavior differ. Partial-fill residuals agreed in the scoped case. A queued-cancel trace filled before cancellation was processed under that exact configuration. The native atomic receipt does not support resting/cancellation, so those comparisons are explicitly unsupported. Streaming continuation agreed; reset was not misrepresented as durable recovery.

The completed decision is **do not adopt the external engine unmodified**. This is a useful negative experiment. It does not establish a general engine defect, full execution parity or market benefit, and no new production dependency was adopted.

### GRU representation conformance

A bounded 32-case matrix crossed two seeds, two tasks, two lookbacks and four input conditions. The NumPy CompactGRU and Decimal SafeModel agreed through an explicit external adapter to a maximum absolute error of 8.88e-16, against a 1e-10 limit. Wrong update-gate orientation failed 32 of 32 cases; omitted clipping failed 30 of 32. These controls demonstrate that the test distinguishes important representation semantics.

The adapter explicitly transposes weights, handles the update-gate convention, applies normalization/clipping and carries output transforms. The existing production weight format does not encode every required semantic. Therefore the result remains synthetic representation conformance with `production_export_supported=False`, not a completed production export or evidence that a trained market model improves decisions.

### Queue telemetry before adaptive scheduling

A read-only telemetry utility now measures research-job waiting, running, concurrency and censoring from the existing event timestamps. It excludes future arrivals, rejects invalid clock ordering and uses explicit half-open intervals. Its current-snapshot/event-time interpretation is stated; it does not pretend to reconstruct what was knowable from an unavailable historical vintage.

Five frozen interval oracles passed, and a SQLite fixture verified a two-second wait without changing database bytes or exposing request/outcome payload canaries. Actual workload utility, compute cost and mandatory-job coverage were unavailable. No scheduler was changed and no RL policy was trained. Queue telemetry removes a measurement prerequisite; it does not show that learning is better than a simple rule.

The prior RL investigation's rejection and deferral decisions remain in force. Direct autonomous funded trading, broad multiagent control and simulator-trained policies without intervention support remain unjustified. Offline evaluation requires supported actions, credible reward/constraint definitions and honest treatment of nonstationarity. Outcome monitoring needs causal labels and actual service-cost thresholds. The report does not replace these missing inputs with favorable toy scores.

Evidence: `11-engine-conformance.md/.json` and its frozen comparison directory; `13-gru-conformance.md`, protocol, executable script and result matrix; `14-queue-telemetry.md`, protocol, read-only utility and independent fixtures.

## 7. Verification of the final change set

| Verification | Observed result | Scope and retained receipt |
|---|---|---|
| Complete default Python suite | **3,098 passed ; 29 skipped ; 35 subtests passed** | Current source installed for isolated workers; `17-corrected-default.log/.xml` |
| Complete native-kernel suite | **3,116 passed ; 11 skipped ; 35 subtests passed** | Built Rust kernel installed in a dedicated environment; remaining skips are Windows-only; `17-final-kernel.log/.xml` |
| Final test-only assertion update | **55 affected cases pass in each mode** | One existing bootstrap test gained six assertions after full-run collection; no production inputs changed; `17-final-assertion-*.xml` |
| Coverage | **Domain 93.824% ; core 88.307% ; forward 72.913%** | Required floors 93%, 86%, 50%; `17-accepted-verification.json` and `17-accepted-coverage.json` |
| Rust workspace | **257 passed; 1 ignored** | Native Linux; post-lock-update run, formatting and Clippy; `12-rust-workspace-patched.log` |
| Synthetic execution chaos | **6,000 runs; 0 invariant violations** | 12 frozen fixtures × 500 seeds; fake venue; `12-chaos-report.json` |
| Critical mutation gate | **52 killed; 1 proved equivalent; gate passed** | 53 reviewed fingerprints; `09-critical-source-final/results.json` |
| Historical extended mutations | **1,425 individually dispositioned** | Exact union and final-source mappings validated; `09-final-ledger-validation.json` |
| Secret scanning | **772 commits; 0 unignored findings** | Final local head, full hydrated history, exact reviewed false-positive fingerprints only; `19-gitleaks-final-head.log` |
| Dependency audit | **0 reported vulnerabilities in the retained post-fix checks** | Resolved Python dependencies and both Rust locks; exact audited inputs retained |
| Documentation/history | **179 current links checked; 163 protected files unchanged** | Historical blobs and dependency/data evidence verified; `10-documentation-verification.json` |
| Whole-package lint/complexity | **Pass; 0 functions above the 20 ceiling** | Final-source Ruff and complexity ratchet; `17-accepted-*.log` |
| Native Windows / browser / remote CI | **Not executed on this change set** | Local platform limits and rejected GitHub publication; no substitute acceptance claimed |

Initial attempts correctly exposed verification-environment problems. The original audit environment's editable install pointed to the earlier checkout, while isolated workers ignore `PYTHONPATH`; the native kernel likewise needed a real installation visible to those workers. Generated build caches also briefly crossed the collector's free-disk threshold. Dedicated environments and cache reclamation resolved these issues without weakening isolation or safety guards. Earlier failed/partial logs remain retained and are explicitly superseded for acceptance by `17-accepted-verification.json`. The final test-only assertion update is recorded separately rather than hidden inside a claim of one uninterrupted frozen test run.

**Remote verification is blocked by an observed approval rejection.** The attempted action was creation of the Git tree needed to publish the prepared isolated review branch. The connector returned `isError=true` and only “user rejected MCP tool call”; no more specific reason was provided. The write was not retried through another route. The Windows signing/publication, DPAPI, Job Objects, service/access-control and Edge checks, along with the Chrome/axe checks and same-head workflow evidence, remain unverified. Their updated workflow is included in the patch. This is a material completion limit, not a passing CI result.

The mutation investigation reconstructed every one of the 1,425 historical surviving or timed-out mutations, with original source and tool hashes checked against the saved cache. It then applied exact patches to isolated current snapshots and verified the unmutated baselines. This separates genuine surviving economic changes from omitted test selection, diagnostic strings, unreachable states and proved equivalence. Patch contexts altered by a legitimate repair require explicit mapping; they are not counted as kills merely because a patch no longer applies.

The final historical-cohort disposition is:

| Disposition | IDs |
|---|---:|
| Killed by independent contract oracles |1,252|
| Harmful nontermination demonstrated by controlled timeouts |4|
| General or explicitly scoped equivalence proofs |37|
| Former undefined-zero operation superseded by the source repair |1|
| Observable or conditional differences individually characterized |131|
| **Total** |**1,425**|

**1,369 unique IDs received actual behavioral reruns ; 56 exact diagnostic-expression edits were reviewed statically.** The static rows are not counted as test kills. The characterized differences include diagnostic/type metadata, malformed-input handling, Decimal representation, precision and solver variants. Three defensive policy cases retain explicit limits because accepted-input reachability was not established; they are not called universally equivalent.

This completes triage of the saved historical cohort. It is not a 100% kill score, a count of production defects or a fresh mutation enumeration of every current module. The weekly runner now includes the 38 reviewed original/consumer/oracle test modules. Its future execution remains distinct from the completed critical gate and historical-cohort review.

The evidence package retains input manifests, commands, full logs, source identities and before/after witnesses. The summaries distinguish native execution, isolated synthetic conformance, source review and unavailable platform execution. Passing unit, browser or disposable-VM tests does not establish an installed owner's host state, live market capacity or funded authority.

## 8. Disposition of all 28 roadmap items

| ID | Disposition | Remaining condition |
|---|---|---|
|R01|Closed: unsupported acceptance contained|Owner policy resolution remains R03.|
|R02|Closed: self-financing and boundary accounting|Historical market reruns need permitted original data.|
|R03|Open: owner policy decision|Ratify one checkpoint definition.|
|R04|Closed: forward fee/mark contracts|Actual fees and fresh observations remain evidence inputs.|
|R05|Closed: identity and bar-quality contracts|Missing historical availability cannot be invented.|
|R06|Implemented; platform verification blocked|Native browser/axe and real-user evidence remain separate.|
|R07|Closed: bounded incident export|Only the specified schema is verified.|
|R08|Implemented; remote verification blocked|Publish approved change set for same-head CI.|
|R09|Closed: historical mutation cohort triaged|Full new weekly enumeration is not claimed.|
|R10|Closed: qualification/DSR containment|Independent prospective qualification remains open.|
|R11|Closed: advisory budgets and honest labels|Real account/transfer economics remain conditional.|
|R12|Closed: explicit leaf ownership|Unknown external consumers retain compatibility.|
|R13|Closed: current ownership and history links|Policy conflicts remain explicit.|
|R14|Synthetic recovery checked; owner recovery open|Representative owner data/keys and permitted environment.|
|R15|Open: fresh research cohort|Permitted data, untouched evaluation and independent custody.|
|R16|Contracts repaired; market economics open|Matched real observations, fees, rules and capacity.|
|R17|Registers complete; data grants unknown|Actual acquisition and intended-use records.|
|R18|Closed: fencing time contract|Installed-host acceptance is separate.|
|R19|Closed: bounded retirement review|No further deletion was proven safe.|
|R20|Future decision preserved|8 February 2027 checkpoint.|
|R21|Prototype verified; user study open|Actual repeated tasks and predeclared usefulness criterion.|
|R22|Closed: negative external-engine trial|No unmodified adoption; broader transfer is unproved.|
|R23|Open: funded-development prerequisites|Separate authority, lifecycle and host capability.|
|R24|Closed: unsupported expansion remains rejected|New evidence is required before reopening.|
|R25|Closed: diagnostic time/rule validity|Real timestamp provenance remains input-specific.|
|R26|Closed: FX direction and finite exits|Actual financing/capacity remain scenario-dependent.|
|R27|Closed: converged covariance repair|Declared dimension/tolerance only.|
|R28|Implemented; native Windows verification blocked|Same-byte interleaving acceptance needs Windows CI.|

The companion 157-item CSV and JSON preserve the full original acceptance text and the exact closure scope. They also retain the 78 research recommendations and 19 experiments, including items intentionally rejected or deferred. A roadmap table alone cannot express all those overlapping boundaries.

## 9. Conditions that still require real evidence or a decision

The remaining empirical work has concrete prerequisites. A clean research cohort needs permitted raw inputs, complete point-in-time identities, a protected evaluation segment, an actual trial census and independent custody. Matched execution economics needs real timestamped books, applicable account fees and rules, feasible capacity and the relevant financing or transfer terms. The current fixtures cannot supply them.

A usefulness study needs actual participants performing a predeclared repeated task, a comparator and an economically meaningful success criterion. The latest research guidance allows this formative read-only test early after its relevant correctness prerequisites. It does not require waiting for a fully qualified trading strategy. Report reproducibility and browser success are different evidence from user comprehension or saved decision time.

Representative recovery needs the owner's actual data/key conditions and a permitted environment. The accepted recovery scope remains intact; an earlier declined expansion is not reopened by this continuation. Synthetic cross-platform restoration, if observed, remains labeled synthetic.

Checkpoint-policy reconciliation requires the owner to resolve the competing definitions in one current decision. This pass contains unsupported acceptance and documents the conflict without silently reversing the established direction. The scheduled 8 February 2027 checkpoint cannot honestly be completed on 8 December 2026. A future date is not a code defect to work around.

Funded development requires separate authority, lifecycle completion and qualified execution capability. No local correctness repair, research continuation or synthetic DISARMED fixture supplies those conditions. No capital deployment decision is claimed by this report.

## 10. Review and reproduction

The deliverables are the narrative report in PDF/Markdown, the complete 157-item disposition ledger in CSV/JSON/Markdown, and an evidence archive with the incremental reviewer reports, exact mutation ledgers, protocols, comparison scripts, logs, manifests and retained license evidence. The code is supplied separately as `TradingGYM-Follow-Through.patch` and a verified `TradingGYM-Follow-Through.bundle`.

The Git bundle preserves exact commit `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a` and requires base `3459570ee606ccaf9a794bd7588503891012242f`. It can be fetched into a new local review branch of a repository that contains that base. The patch can instead be applied on a new branch at the same base. `19-delivery-record.json` records both hashes and the exact source tree; no merge or deployment was performed. The pending operational step is approval to publish this concrete review change set so the blocked platform CI can run.

For resumption, start with the consolidated JSON/CSV register and final verification manifest, then follow each item's completion receipts. Earlier before-images remain available for reproducing the defects. Exact mutant patches and comparison protocols preserve work that would be expensive to reconstruct. Dependency environments and working mutant clones are excluded from the delivery archive; commands, locks, source hashes and relevant license evidence are retained.

The engineering result is a more truthful and internally consistent research system with stronger accounting, time boundaries, evidence identities and regression protection. The outstanding empirical claims have explicit inputs and decision owners. They remain open where the required observations, rights, date or authority have not been established.
