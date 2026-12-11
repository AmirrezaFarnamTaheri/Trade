# Independent margin mutation review — recoverable checkpoint

Status: assigned, 8 December 2026. Parent scope is to close meaningful surviving arithmetic/state gaps with independent exact cashflow, valuation and boundary oracles in a new test file, rerun the actual retained mutant patches in isolated copies, and record per-ID outcomes and only justified semantic-equivalence proofs.

Source production edits require coordination after a concrete baseline bug is shown. No blanket DISARMED gating. The original audit/research results and mutation patches remain immutable.

Inputs: `09-reconstructed-mutants.json`, `09-mutation-patches/`, `09-extended-pass-1/manifest.json` and `results.jsonl`; existing margin tests plus `test_followthrough_mutation_contracts.py`. Own `gym-core/tests/test_followthrough_margin_oracles.py`. At most two workers, explicit isolated PYTHONPATH, audit Python interpreter, -B and no pycache.

Next: inspect exact surviving margin IDs and existing tests; construct independent exact economic examples and endpoint/schema assertions; verify clean baseline, then rerun retained patches and classify observed results individually.

## Independent baseline checkpoint

Added 84 parameterized independent public-contract cases: exact long/short multi-level liquidation and original-currency fees; insolvent full-close debt and settled value; callback marks; depth validity, finite size and unavailable-value schemas; pending/expired entry and closed-venue behavior; cumulative nonfill counts; stop/target amendments and public input boundaries. These use hand-computed economic quantities and observable events, not implementation copies.

The combined existing, first-pass and new margin suite passes **136 tests in 0.39 seconds**. The first run had 82 passes and two test-only trailing-zero serialization mismatches; these now compare Decimal values while retaining complete schema assertions. No margin production defect or source change is established. Ruff passed after formatting imports.

The next run executes all 260 non-message margin patches, including the 22 already killed in the prior pass, in two isolated source copies. Exact patch and mutated-source hashes must match the immutable reconstruction; logs and JSONL results are flushed after each mutation, and the original source is restored after every attempt. The 27 original exception-text-only edits remain explicitly separate observability candidates, not claimed equivalent.

## First actual mutation pass completed

All 260 original non-message margin patches were applied with exact expected mutated-source hashes and executed: **233 test failures (killed), 27 passes**, no timeout or harness error. Every isolated source was restored and shared margin source remains byte-identical.

Review found two remaining public-contract test gaps: the ordinary equity report after an insolvent close (without optional depth valuation replacing equity), and the immediately observable pending state when closing depth is insufficient. Four additional independent cases cover both long and short directions, bringing the owned file to **88 cases** and the combined baseline to **140 passes in 0.32 seconds**. The second pass reruns the exact 27 survivors against this final candidate oracle set.

## Final margin closure

**Local oracle and semantic review is complete.** The new file contains 88 independent parameterized cases; the combined baseline is **140 passed**. The second exact-patch run killed the three remaining material report/state variants, leaving **236 killed out of 260 actual non-message mutants**. This includes **214 previously surviving mutants** newly caught by the independent checks. There were no timeouts, patch mismatches, harness errors or un-restored source files. Production `margin.py` remains unchanged at SHA256 `69c0fd1784307ee301296643f2a6c6c3d45778a8f7e2611625eb97ae9c878af2`.

Every one of the original 287 problematic margin IDs has an individual record in `09-margin-final-ledger.json` and its CSV companion. Per-ID logs and manifests retain exact original patch hashes, actual mutated-source hashes, test commands, failing test names and restoration checks. No global DISARMED condition was used to convert a survivor into a pass.

| Final disposition | IDs | Interpretation |
| --- | ---: | --- |
| Killed by baseline-passing public-contract tests | 236 | Actual original mutation caused an observed failure. |
| Scoped equivalence proved | 9 | Accepted-input or reachable-state proof below; no universal private-helper claim. |
| Diagnostic text only | 37 | Ten actually run survivors plus 27 direct exception-message-only patches explicitly not rerun. Different diagnostics are observable, so these are not labeled strictly equivalent. |
| Unused-depth validation change | 2 | Continuing after a complete fill validates unused tail and can change Decimal scale. An actual divergent witness is retained. |
| Decimal representation change | 2 | Zero/subunit settlement examples preserve numerical balances but alter zero scale. |
| Precision output change | 1 | An accepted one-third quantity changes under precision 160 versus 161. Not equivalent. |

### Exact survivor proofs and distinctions

- **2841:** Within the recorded ordinary Decimal context and the accepted plain-decimal grammar, each positive value has at most 64 integral digits or 62 fractional places. Aligning the risk, grid minimum and step requires at most 126 digits, below both 160 and 161; subtraction and remainder are exact. Three accepted extreme/offset cases and an off-grid rejected case supplement this bounded proof. This does not claim invariance under arbitrary caller-altered exponent limits or for replay division.
- **2952:** Open price has already passed a positive parse and equality against a validated positive request before this duplicate parse.
- **3067, 3073:** Reachable open short positions have base debt and zero quote debt. Quote debt arises only in the settlement branch; closed positions use the settled summary and bypass this open-position depth helper. Arbitrary direct private-helper calls with nonzero quote debt are outside the proof.
- **3146:** For complete accepted preview inputs, the temporary collateral money object is overwritten by its amount immediately before validation. Temporary request insertion order is not exposed by the result. Missing-field diagnostics and exotic mapping objects are outside this accepted-input proof.
- **3202:** A fresh counter receives its first expiration count and immediately breaks the public replay loop. The only reachable prior count is zero.
- **3346:** The initialized `last_closed` is overwritten before use whenever a quote is processed; with no processed quote, `last is None` short-circuits freshness before that flag is read.
- **3441:** Accepted quote timestamps are strictly before the end cutoff, so the freshness lower bound always receives a positive age, including the retained one-microsecond example.
- **3457:** The local liquidation initializer is unreturned when depth valuation is disabled and overwritten before use when enabled.

The other 15 actually run survivors are **not called equivalent**. Seven only change a validator's diagnostic name; three remove duplicate positivity checks but still reject zero through a validated positive echo, with different messages. Two inspect unused tail after the requested depth has already been filled: an invalid unused level changes the result from available to invalid, and a valid finer-scale level can alter serialized scale. Two normalize zero/subunit settlement differently without changing the exact numeric cash/debt/equity examples. The replay precision increase changes the last digits of one-third base inventory and its valuation; forcing a test for a fixed internal precision would not establish better economics.

`09-margin-semantic-witnesses.json` contains actual baseline and patched public-API output for all 24 survivors. An initial precision witness used a zero-spread quote, which was correctly rejected as unqualified before division; that initial receipt is preserved separately. The corrected accepted quote uses bid 2.9 and ask 3 and demonstrates the precision difference. No production bug was inferred from the invalid first fixture.

### Scope and remaining work

These are local paper-margin correctness, validation and report-contract checks. They do not establish venue fill realism, strategy performance, data rights, host qualification or funded authority. Exact trailing-zero serialization and unused-tail acceptance were characterized rather than imposed as financial requirements just to increase a mutation score. No additional actionable production margin defect was established by this pass.

Root retains final whole-project integration and delivery. A separately assigned policy-mutant survivor review follows under its own checkpoint and test ownership. Scoped Ruff check passes.
