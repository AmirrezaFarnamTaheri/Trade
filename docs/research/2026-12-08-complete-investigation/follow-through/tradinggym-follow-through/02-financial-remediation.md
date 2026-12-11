# Financial and mathematical remediation — recoverable work log

Status: scoped implementation and targeted verification complete, 8 December 2026. Agent: financial_remediation. Ready for root integration; no commit or funded action performed.

## Scope and ownership

Implement Q03/Q10 (treasury surplus and unknown valuation), Q04 (rounded allocations), Q12 (USD-per-USDT conversion), Q13 (finite-depth carry closeout and residual obligations), Q14 (covariance repair), and Q11 (multi-period comparator objective or explicit quarantine).

Edits are restricted to the shared isolated worktree `Trade-follow-through`. The original `Trade` checkout and historical audit/research files remain immutable. No funded operation, external write, credential access, or deployment is part of this task. Root owns integration and commits.

## Method

Read the exact audit findings and probes, reproduce each scoped defect, inspect consumers, apply bounded fixes, and use independent economic/mathematical regression cases. Preserve original APIs when their semantics remain valid; document compatibility changes when necessary. Use dedicated regression tests to avoid overlapping test edits.

## Work checkpoints

- Initial checkpoint: scope recorded before source inspection.
- Read exact Q03, Q04, Q10, Q11, Q12, Q13 and Q14 records from the immutable audit findings, relevant audit probes, G3/G1 research evidence, all assigned implementations and direct consumers.
- Reproduced defects in `02-financial-probes.py`; preserved output with source hashes in `02-financial-before.json`. Examples: 420 quanta proposed against 300 source surplus, six allocations totaling 1.00000002, USD 100 divided by USD/USDT 0.8 misreported as USDT 80, 19 unsold base units omitted from thin carry closeout, and a valid 20-asset covariance changed by about 15.9% without reported repair.
- Implemented all seven scoped changes, preserving nonfunded boundaries. Treasury now debits mutable per-source budgets including fees, discloses residual shortfalls and post-proposal headroom, and uses canonical dated valuation with explicit unavailable issuer exposure. Allocation uses shared exact rational bounds. NAV divides by USD-per-USDT. Carry uses finite canonical depth walking, retains inventory/debt, exposes unavailable complete equity, and compares alternatives at the same stop. Covariance requires convergence, preserves valid input entries, and reports actual repair norms. The deferred multi-period helper compares hold, cash glide and forecast glide using the same cost/risk objective and explicitly disclaims optimality and funding authority.
- Added dedicated `tests/test_followthrough_financial.py` covering these economic and numerical invariants with independent mathematical examples and NumPy covariance oracles. Updated the three reserved existing test files for corrected semantics.
- Verification attempt 1 selected a nonexistent legacy combiner filename and did not run tests; retained `02-financial-pytest-01.log` as evidence. Actual combiner tests are in `tests/test_v51_contracts.py`.
- Verification attempt 2: 124 passed, 2 failed in 3.66 seconds. One new NAV assertion incorrectly treated the separate midnight session closure as a NAV failure; corrected it to assert the specific NAV-deviation reason. The existing resampling assertion accepted four of five minute bars as complete, conflicting with the concurrent timeframe fix; corrected its expectation to preserve missing-minute ineligibility. Log: `02-financial-pytest-02.log`.
- Verification attempt 3: 130 passed, 2 failed in 1.80 seconds. The NAV guard intentionally short-circuits deviation checks outside the session, so the test was moved to a known in-session timestamp and retained the specific reason assertion. No NAV production behavior was weakened. Log: `02-financial-pytest-03.log`.
- Added explicit typed-scope refusal, numerical target-overflow refusal, fee-to-debt conservation and result invariants preventing fabricated funding/optimality claims.
- Final verification: **134 passed in 1.44 seconds**, covering the dedicated financial regressions plus financial engine, domain regression boundaries, specialists/treasury, meta gateway, quant modeling and v5.1 combiner contracts. Log: `02-financial-pytest-04.log`. Ruff passed on all eight owned source modules and four owned test files (`02-financial-ruff.log`). Scoped `git diff --check` passed.
- Saved final counterexample results and source hashes in `02-financial-after.json`; original `02-financial-before.json` is unchanged. The NAV counterexample is now 125 USDT, six equal shares are exactly 1/6 with zero cash, planned debits equal the 300-quanta budget, and the thin carry exit retains 19 base units plus 990 TMN unpaid debt with unavailable total equity. The positive definite covariance is preserved relative to the implementation's raw matrix; disagreement with the independent NumPy Gram construction is only 1.63e-16 relative floating-point norm. At 16 bps cost, the deferred heuristic chooses holding cash (utility zero) over a negative-utility forecast glide.

## Finding disposition

| Finding | Disposition | Residual boundary |
|---|---|---|
| Q03 | Resolved in advisory transfer planning: source budgets debited once including fees, deficits retained | Suggestions remain unreserved; execution needs canonical reservation and settlement workflows |
| Q04 | Resolved: shared exact rational bounds conserve allocation and cash | Statistical score estimation remains floating point; resulting weight arithmetic is exact |
| Q10 | Resolved: invalid or unavailable valuation is explicit, never zero utilization | Caller-supplied snapshot/mark authenticity is not established by this helper |
| Q11 | Bounded correction and truthful quarantine: costs select among three candidates including no trade | Research remains deferred; no optimality certificate, trained policy, economic qualification or funded authority |
| Q12 | Resolved: USD-per-USDT conversion divides by the stated basis | Real FX provenance and executable marks still require their own evidence |
| Q13 | Resolved for finite exits and residual obligations; stress consumer respects incomplete closeout | Full initial ask entry and modeled renewal remain assumptions; partial inventory is not assigned invented equity |
| Q14 | Resolved within an explicit at-most-64-asset numerical contract: converge or refuse, valid input unchanged | This is an estimator implementation correction, not proof of economic covariance quality |

## Source changes and compatibility

- `treasury_service.py`: canonical `ValuationMark`/`value_account` valuation is required for known issuer utilization; legacy bare-price callers remain accepted but report unavailable exposure. Supplied total NAV must reconcile exactly; gross issuer custody is not netted against borrowing liabilities. Suggested transfers remain advisory and unreserved. Unknown/stale/future/wrong-asset marks never create zero-risk capacity.
- `meta_combiner.py` and `portfolio/meta_allocator.py`: shared exact water-filling retains floors, caps, cash and sum invariants without independently rounding normalized fractions.
- `venue_contracts.py`: positive finite exact Decimal conversion factors and aware observations; corrected USD/USDT dimensional conversion.
- `tmn_carry.py` and `strategies/defensive_macro.py`: carry result schema version 2 permits `None` for unpriceable final equity, exposes residual base/debt and depth status, and separates marked maintenance survival from executable closeout. Initial full ask acquisition and nominal debt renewal remain explicit research assumptions. Existing strong execution-qualification paths are reused, not replaced.
- `async_covariance.py`: dimension-scaled Jacobi convergence budget, residual convergence check, finite/symmetric input validation, explicit 64-asset supported bound and convergence failure; valid PSD input is returned unchanged. Actual trace and Frobenius repair magnitudes are reported.
- `portfolio/multiperiod_challenger.py`: finite validated long-only paths, aggregate L1 turnover limit, actual trade costs, complete comparison including no trade. The result is a bounded heuristic comparison with no local/global optimality certificate; it stays deferred and nonfunded.

## Verification environment

Interpreter: `/workspace/scratch/d0ff2123179f/tradinggym-audit/.venv/bin/python`, with `PYTHONPATH` explicitly set to the isolated worktree `gym-core/src`. Test cwd is that worktree's `gym-core`; `TMPDIR` and unique pytest `--basetemp` paths are beneath `tradinggym-follow-through/test-tmp`, and `OPENBLAS_NUM_THREADS=1`. This avoids the editable-install path and the small `/tmp` filesystem.

## Remaining

No scoped financial implementation task remains. Root will run cross-workstream integration, review and commit. Real-market performance, funded suitability, authentic mark provenance, initial carry execution capacity and deferred strategy value are outside the completion claims. No retrospective research result is promoted into funded qualification.

## Exact final verification command

```bash
PYTHONPATH=/workspace/scratch/d0ff2123179f/Trade-follow-through/gym-core/src TMPDIR=/workspace/scratch/d0ff2123179f/tradinggym-follow-through/test-tmp OPENBLAS_NUM_THREADS=1 /workspace/scratch/d0ff2123179f/tradinggym-audit/.venv/bin/python -m pytest tests/test_followthrough_financial.py tests/test_financial_engine.py tests/test_domain_regression_boundaries.py tests/test_specialists_and_treasury.py tests/test_ensemble_and_meta_gateway.py tests/test_quant_modeling.py tests/test_v51_contracts.py -q --basetemp=/workspace/scratch/d0ff2123179f/tradinggym-follow-through/test-tmp/financial-04
```

Working directory: `/workspace/scratch/d0ff2123179f/Trade-follow-through/gym-core`.
