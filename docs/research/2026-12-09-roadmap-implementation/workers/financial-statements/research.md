# Financial-statement implementation protocol

Baseline: `38698d7e7e9573a06d9c620e3438286bfd99b284`. User-facing research date: 9 December 2026 (Asia/Tehran). Scope: original INV-04; related INV-02 provenance and VAL-03/04 contracts can be advanced only for this declared subset.

## Primary sources and resulting constraints

- [XBRL 2.1, corrected recommendation](https://www.xbrl.org/Specification/XBRL-2.1/REC-2003-12-31/XBRL-2.1-REC-2003-12-31+corrected-errata-2013-02-20.html): context/entity/unit references are substantive; `decimals` expresses accuracy, not a multiplier. Instance numeric values remain in base units. The adapter is a strict subset reader, not a validating XBRL processor.
- [XBRL dates guidance](https://www.xbrl.org/dates-in-xbrl/): date-only instant/end dates identify the following midnight; duration start dates identify the beginning of that date. Preserve these calendar boundaries without inventing a geographical timezone.
- [SEC EDGAR API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces): company facts and calendar frames are useful discovery aids. They do not substitute for the original document's context graph or source-authenticated accounting adjudication.
- [Arelle 2.47.4 command-line documentation](https://arelle.readthedocs.io/en/2.47.4/command_line.html): offline operation is explicitly configurable. No Arelle package, plugin or taxonomy build is installed or qualified by this work; no claim of equivalent DTS, Inline XBRL transformation or filing-rule validation is made.

No runtime dependency changes are planned. The standard-library parser never fetches schemas, links or resources, and rejects DTD/entity declarations and unsupported semantics. Input, element count, nesting, attribute/text lengths and numeric precision are bounded. Source and rights metadata remain declarations. Synthetic tests establish software behavior only.

## Implementation acceptance

1. Strict request/result API and a runnable synthetic example, with source hashes and exact locators.
2. Explicit entity, context, unit, calendar period, dimension and document-revision checks. Ambiguous/conflicting facts and unreviewed custom concepts cannot become selected accounting values.
3. Exact decimal statement and cash-rollforward checks with visible residuals; rounding diagnostics remain distinct from exact balance.
4. Original reported values remain immutable. Every normalized delta retains evidence, declared reviewer and decision; proposed/disputed adjustments remain visible and cannot silently become accepted facts.
5. Existing evidence-schema candidates preserve scale zero and provenance; no automatic ingestion, historical knowledge backdating, accounting approval or funded authority.
6. Focused successful and malformed/adversarial tests, lint, complexity checks, actual committed-delta whitespace check, and checkpointed command/result receipts.

Original INV-04 research acceptance additionally requires independently reviewed, permitted filing fixtures (including real restatements and multiple currencies), sector-specific accounting review, parser qualification and measured review usefulness. Those are not satisfied by this software subset or its synthetic examples.

## Parser increment evidence

The bounded reader was exercised on the SEC-hosted [Apple 2025 extracted instance](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927_htm.xml), 1,416,841 bytes, SHA-256 `e1076735f1c81bc96d5c1ff6e1a9d23515d6eacf52b405cb1f7da3e379ac533b`. The initial strict whole-file attempt refused typed dimensions. The implemented refinement quarantines those contexts and all referring numeric facts, preserving unaffected explicit contexts without declaring full-document semantic review. The successful parse classified 935 numeric facts, 162 unreviewed nonnumeric facts, 28 unsupported-unit facts, 2 nil facts and 4 unsupported-context facts. This is parsing evidence, not accounting approval. Original bytes are retained in scratch and recoverable from the cited source with the recorded hash.

The 19-concept allowlist was independently compared with the official [FASB 2025 element schema](https://xbrl.fasb.org/us-gaap/2025/elts/us-gaap-2025.xsd), SHA-256 `4639263ec38aaa5d531cb7d0afb33f9582c2d602fb4623d4921e47e365b6ac9f`; every named type/period matches. The schema itself is not vendored or fetched at runtime, and this does not validate an issuer extension or the full DTS. The receipt retains observed type/period/balance values.

Thirty-nine focused subset/adversarial tests pass. The first Ruff run identified import ordering, which was fixed. An additional locally overbroad `--select I,F,E,C901` invocation enabled E501 outside the repository's configured rule set and failed on long lines; its receipt is preserved. The actual configured lint plus C901 ceiling 20 passes. No configured lint rule or complexity ceiling was changed.
