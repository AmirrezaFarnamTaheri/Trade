# INV-04 bounded financial-statement implementation

## Outcome and scope

The repository now has a network-free numeric XBRL reader and a read-only statement review service. It preserves reported amounts, source references, explicit accounting contexts, separate normalized scenarios and unresolved disputes. It can prepare observations for the existing evidence journal; it does not create a second financial ledger, ingest them automatically or authorize trading.

This is **partial implementation of original INV-04**. It is useful software with a real SEC numeric example, not completion of the original expert-reviewed filing research. Source authenticity, actual entitlement, publication clocks, revision chains, reviewer identity and accounting approval remain explicitly unverified. The initial protocol and original failed command receipts are preserved beside this report.

## Implemented contracts

The parser accepts a supplied UTF-8 XML string of at most 2,000,000 bytes. It bounds elements (20,000), nesting (32), per-element text (600,000 characters), attributes, namespace declarations, contexts (1,024), units (128), facts (10,000) and decimal magnitude/precision. DTDs, declared/external entities, processing instructions, unsupported encodings and nested fact/tuple semantics are refused. Escaped XML characters such as `&amp;` are ordinary text. Schema and footnote links are never fetched. Tests replace network and file-open primitives with failures during parsing.

Selection requires the exact entity identifier/scheme, expanded concept QName, instant/duration period, complete explicit dimension set and unit. The reviewed concept profile contains 19 named FASB 2025 concepts, checked against the pinned official schema. Money units are deliberately limited to USD/EUR. Custom tags, other taxonomies/currencies, compound units, nil values, typed dimensions and unsupported contexts cannot silently become selected accounting values. Typed contexts and their facts are quarantined; malformed structures are rejected. Equivalent duplicate facts retain all locators; material or accuracy conflicts cause abstention.

The standalone instance's numeric values already express base units. `decimals` remains accuracy metadata and never becomes a multiplier. Date-only end/instant periods use the following midnight, while duration starts use that date's beginning. Their geographic timezone remains unknown. An explicit UTC surrogate convention is required to export into the existing timestamp-based evidence schema, and the output never claims the timezone was verified. Long concept names receive deterministic evidence aliases with a reversible report mapping.

Three reconciliation contracts use exact decimal arithmetic:

| Kind | Required bindings | Checked relationship |
|---|---|---|
| `BALANCE_SHEET` | `assets`, `liabilities_and_equity` | Assets equal the explicitly reported total liabilities and equity |
| `EQUITY_BRIDGE` | `assets`, `liabilities`, `equity`, `noncontrolling_interest` | Owner equity requires a separate explicit NCI fact; total equity cannot count NCI twice |
| `CASH_ROLLFORWARD` | `opening`, `closing`, `change` | Restricted-cash-inclusive balances meet the duration's exact calendar boundaries and closing equals opening plus reported change including exchange effects |

No missing NCI or FX component is assumed to be zero. No implicit FX conversion occurs. A nonzero residual remains `UNRECONCILED`, even when it lies inside a separately labelled rounding-to-nearest assumption. This diagnostic and the residual both run inside precision 256; a regression covers hostile low ambient decimal precision.

Every adjustment carries an ID, economic-event ID, target selection, signed exact delta/unit, category, reason, proposer, declared reviewer, decision, decision explanation and actual source-fact references. Duplicate event IDs are refused to prevent double counting. `PROPOSED`, `DISPUTED` and `REJECTED` decisions never change the normalized value. `DECLARED_ACCEPTED` requires a distinct declared reviewer and applies only to a separately labelled scenario. The original report remains unchanged; accepted adjustments cannot be exported as original reported observations. An earnings normalization cannot be applied to a cash balance or represented as holder-distributable cash flow.

## API and runnable examples

Entry point: `gym.services.financial_statements.review_financial_statements(request, *, now=None)`.

The request has exactly `profile`, `xml`, `document`, `entity`, `as_of`, `selections`, `checks`, `adjustments`, and `evidence_export`. The profile is `XBRL_NUMERIC_SUBSET_V1`. The `document` contains `uri`, `sha256`, `authority`, `published_at`, `revision`, `supersedes_sha256`, and the existing `rights` contract. Its digest must match the supplied UTF-8 bytes. Actual consumption time gates rights expiry; the request's historical cutoff cannot bypass expiry. Later document revisions need explicit predecessor document hashes. Observation export additionally needs explicit predecessor observation IDs, which the existing journal validates on ingestion.

`example-request.json` intentionally omits `xml` for an explicit CLI document flag. `example.xml` is project-owned synthetic input. The standalone example runner supplies those fixed bytes to the service:

```sh
cd gym-core
PYTHONPATH=src .venv/bin/python ../docs/research/2026-12-09-roadmap-implementation/workers/financial-statements/run_example.py
```

The shared implementation worktree uses the root checkout's venv with explicit `PYTHONPATH`; the runner itself requires only the normal runtime. It writes `example-result.json`. Its three reported checks reconcile exactly, while a disputed SBC adjustment remains visible and unapplied: `UNRESOLVED_ADJUSTMENTS`.

Malformed/unsafe requests raise `ValueError`. Missing, conflicting, unavailable or unqualified evidence returns `UNAVAILABLE` with an explicit reason. Successful arithmetic returns `RECONCILED_REVIEW_REQUIRED`; extraction with no requested checks returns `EXTRACTED_REVIEW_REQUIRED`. Both reported and normalized residuals are visible. The report hash is a reproducibility digest, not a signature or accounting attestation.

`evidence_export` is either null or exactly `source_id`, `subject`, `calendar_boundary_convention`, `supersedes_by_label`. The convention must be `UTC_SURROGATE_DECLARED`; storage must be included in declared rights. Export returns draft original-value observations only. A journal regression confirms no backdated installation knowledge, immutable history, and current-consumption supersession after explicit restatement.

Root owns CLI integration. The document loader must be an explicit file argument with the same byte bound, exact UTF-8 decoding and rejection of simultaneous inline/path inputs. The service never reads a request-supplied filename.

## Primary source experiment

The [SEC filing index](https://www.sec.gov/Archives/edgar/data/320193/0000320193-25-000079-index.htm) lists Apple's 2025 10-K, report period 27 September 2025, filed 31 October 2025, and its [extracted instance](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927_htm.xml). The exact 1,416,841 bytes and SHA-256 are recorded in the manifest and protocol. The full supplied instance parsed with 935 numeric facts, 162 unreviewed nonnumeric facts, 28 unsupported-unit facts, 2 nil facts and 4 unsupported-context facts. These counts describe parser classification, not full accounting review or eligibility of every concept.

The selected primary facts give these exact reported identities in USD:

- Assets and total liabilities/equity: 359,241,000,000 each.
- Cash rollforward: 29,943,000,000 + 5,991,000,000 = 35,934,000,000.

`primary-result.json` retains original fact IDs/context IDs/locators, both zero residuals, duplicate opening-cash corroborators and the required false verification flags. `primary-request.json` is reproducible using the separately retained original XML; no network fetch occurs during the service call. Its publication timestamp is explicitly a conservative availability-bound declaration after the filing date, **not an authenticated publication instant**. The SEC index's local acceptance text and unknown timezone are preserved in the source manifest. Rights describe only declared limited factual research; no verified issuer license, redistribution permission or model-training right is asserted.

The committed fixture contains six numeric facts and their necessary contexts/unit, with an explicit derived-excerpt URN and a different hash. `aapl-2025-source-manifest.json` maps every excerpt fact back to the original source hash and locator. It contains no filing footnote prose. A test verifies the excerpt hash, all source fact identities/values and both arithmetic checks. This one issuer example is neither a predeclared gold set nor independent accounting adjudication.

## Validation evidence

- 106 focused financial parser/review/primary-fixture tests pass in the final domain-coverage invocation. They include malformed/adversarial inputs, low precision, no I/O, exact context/unit checks, conflict abstention, rights, revisions, duplicate event prevention and real journal handoff.
- The earlier integrated invocation passed 122 tests: 89 financial cases then present plus 33 existing evidence/architecture cases. Subsequent additions were further financial contract tests; production code was unchanged from that integrated run.
- Both new domain modules reach 100% statement and branch coverage in the recorded focused run: 213 statements and 92 branches. This is a scoped measurement, not a claim about whole-repository coverage or scientific correctness.
- Configured Ruff and the complexity ceiling 20 pass. The repository complexity ratchet reports zero functions above 20 and zero problems. Runtime dependencies, lockfiles and coverage floors are unchanged.
- Full-suite and final remote-CI qualification remain the coordinator's responsibility; this worker did not repeat the full suite.

All commands have STARTED/COMPLETE receipts, exact arguments, head, log hashes and, in final receipts, source manifests. Initial failures are preserved: typed-context whole-file refusal led to explicit quarantine; import-order fixes followed actual lint findings; an overbroad local E501 invocation differed from the configured lint; two test-construction mistakes and one test clock type mismatch were corrected. No production guard or assertion was weakened to hide these failures.

## Original roadmap acceptance still open

INV-04 advances from no extractor to this bounded assisted-review implementation. INV-02/VAL-03 gain real filing provenance, exact selection and an evidence-journal bridge. VAL-04/ARCH-08 gain source-backed statement and cash arithmetic preceding valuation. These are scoped software improvements, not closure of the original research recommendations.

Remaining: independently reviewed permitted filing gold sets with real restatements and multiple currencies; footnote/liability/dilution completeness; sector templates for banks, insurers and REITs; pinned offline Arelle/DTS/Inline qualification; independently authenticated publication/rights/reviewer records; review-time/error-rate comparison; prospective thesis usefulness. No general PDF semantic extraction, broad taxonomy mapping, cash-owner allocation or calibrated investment conclusion is claimed.

## Recovery instructions

Read `checkpoint.json`, then inspect the exact git head and dirty files. A STARTED receipt is unfinished until an exit/result receipt is present. Preserve failed receipts. Match source manifests before reusing a pass. Use the bounded fixed examples first; reacquire the original filing only when necessary and require its pinned hash. Never infer that external accounting review, licensing or scientific acceptance has completed from a passing parser test. The coordinator performs independent review, CLI wiring, final CI and publication after this worker's commits.

### Receipt preservation amendment

The staged/committed delta check identified trailing spaces in the original failed pytest traceback. Its exact bytes are now stored as `review-integration-tests.log.gz`, with matching decompressed SHA-256 and a verified lossless round trip; production/test source is unchanged. One intermediate coverage command receipt name was inadvertently reused for a coverage JSON export. The measurement now has a distinct filename; the intermediate command result is explicitly labelled reconstructed from the retained exact log/tool output and matching source manifest. The final coverage command receipt and 100% measurement are unaffected. These corrections do not replace a failed command with a passing one.
