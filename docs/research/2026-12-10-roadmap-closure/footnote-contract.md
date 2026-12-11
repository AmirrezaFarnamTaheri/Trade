# W03: explicit source-bound XBRL footnote links

The existing numeric standalone profile remains unchanged. The new opt-in
`XBRL_NUMERIC_AND_FOOTNOTE_LINKS_V1` profile adds the required `footnote_export`
field (null when no draft is requested). It accepts only explicit standard XLink
extended links with local `#fact-id` locators, standard fact-footnote arcs,
plain-text resources with explicit language, and supported numeric fact targets.
It never resolves external URIs or schema references. Ambiguous labels, duplicate
IDs, dangling/orphaned endpoints, overrides, unknown roles, nested markup, and
resource-limit violations are withheld with visible reasons. The bounded profile
is not a full DTS, Inline-XBRL, HTML or footnote adjudication engine.

Each supported association records the document hash, link/resource/arc/fact
ordinals, actual fact identity/context, decoded trimmed text hash, language and
selected accounting labels. The service displays text only with declared DISPLAY
rights. A report remains subject to human semantic/accounting review even if
all supported links are parsed and numeric balances reconcile. Any unsupported
link makes the link inventory incomplete and blocks all footnote evidence drafts.

Optional explicit draft request:

```json
{
  "source_id": "issuer-filing",
  "subject": "declared-issuer",
  "calendar_boundary_convention": "UTC_SURROGATE_DECLARED",
  "items": [
    {
      "selection": "assets",
      "fact_id": "assets-fact",
      "resource_ordinal": 24,
      "series": "declared-note-series",
      "supersedes": []
    }
  ]
}
```

Use the actual returned locator, selected fact and explicit source-scoped series.
Drafts require both STORE and DISPLAY rights in addition to the statement
service's existing RESEARCH_READ and DERIVE checks, exact context matching,
publication/cutoff and digest validation. The existing native evidence schema
validates the resulting NEWS/text candidate, linked to the selected fact's
reporting context and document locators. A restatement requires its explicit
observation predecessors and still must pass native journal ingestion rules.
Nothing is automatically ingested, associated with a holding, classified as a
material fact, used as an allocation signal, or sent to an order engine.

The 61 passing cases comprise new link/export witnesses and the unchanged
numeric parser suite. An initial new test fixture accidentally reused its context
ID as a fact ID; the existing duplicate-ID guard correctly rejected it. The
fixture was corrected, not the guard. The original higher-level native journal
suite cannot collect without the locked zstandard dependency in this runtime.
Actual taxonomy rights, semantic negation, accounting treatment, completeness,
full documents, sector-specific valuation and qualified usefulness remain open.
