# Source-integrity amendment — 9 December 2026

## Decision and evidence classification

**Verified:** the executive-PDF byte discrepancy is reconciled to an intact original PDF followed by an incremental Content Credentials attachment. The report's visible content is unchanged under exact text, decoded page-stream and raster comparisons. Preserve both identities; the receipt's pre-augmentation digest is not the uploaded file's whole-file digest.

**Unknown:** the actor/service responsible for the augmentation and the embedded credential's cryptographic signature/trust status were not established. The associated object declares `/AFRelationship /C2PA_Manifest`, `/Desc (Content Credentials)` and subtype `application/c2pa`; that structural label is not a validated signature or an authorization.

This amendment corrects the earlier assumption that both representations were 89,605 bytes. It does not modify any supplied file, historical receipt, publication PDF or archive.

## Five supplied source identities

Fresh reads from the supplied materialized files produced:

| File | Bytes | Observed SHA-256 | Comparison with receipt |
|---|---:|---|---|
| 23-final-save-receipts.json | 8289 | `08cec2e169d699fd0b98ccc03cadc8ea68a4b332e630e267efb5d68111808ee0` | NO_INDEPENDENT_EXPECTED_DIGEST |
| TradingGYM-Investigation-Registers.xlsx | 332009 | `216d96c16751f903d11c7a8a8f0d12ed590734d56672944817579de0a51a2806` | MATCH |
| 30-final-questions.md | 21317 | `4e2b46f312fc9384cd26a397bb57de3e3b76426378462ea5efb684dee2d26a3f` | MATCH |
| TradingGYM-Autonomous-Financial-Intelligence-Report.md | 557885 | `f1aae8a97af263c4faafb46ef7308dfe96909498b0aec7a40beca572fef3e225` | MATCH |
| TradingGYM-Executive-Decision-Brief.pdf | 89605 | `b0624ebeb427d7b70639bda9bc734907ffc0e1e64a6fa440bfdc852869fc5c16` | DIFFERENT_REPRESENTATION |

The workbook, final questions and Markdown report match their receipt digests. The receipt JSON itself has no independently supplied expected digest; the table identifies the bytes reviewed without claiming self-verification. The executive PDF's different representation is reconciled below.

## Executive PDF reconciliation

The exact digest named in `23-final-save-receipts.json`, `ae14656063be37c0d4cc88f73105e46248e7174bf1e847473ae3b85e221dd8b6`, is recoverable from both:

- `docs/research/2026-12-08-complete-investigation/autonomous-finance/TradingGYM-Executive-Decision-Brief.pdf`
- `docs/research/2026-12-08-complete-investigation/archives/TradingGYM-Complete-Research-and-Reproducibility.zip`, member `TradingGYM-Executive-Decision-Brief.pdf`

Both recovered copies are exactly **64,619 bytes**. The supplied **89,605-byte** PDF, digest `b0624ebeb427d7b70639bda9bc734907ffc0e1e64a6fa440bfdc852869fc5c16`, begins with all 64,619 original bytes unchanged, then adds a **24,986-byte incremental suffix**. The suffix's SHA-256 is `3404733d345776767f84a0b5a5d0e5e1abf242e102537aec8e95089a4ac4c832`. The PDF catalog gains `/AF` and `/Names` entries, including a 24,294-byte associated Content Credentials object. Exact object evidence appears in `pdf-comparison.json`.

The receipt's save-result metadata records the 89,605-byte delivered representation, while its `post_save_integrity` field records the recovered 64,619-byte original's digest. This establishes that those two fields identify different byte representations. It does not establish who performed the augmentation or independently validate the receipt's chronology.

### Content comparison

- Both PDFs contain **8 pages**, with identical page dimensions.
- `pdftotext -layout` produces **exactly identical 23,440-byte output**, SHA-256 `bc1be10392ead6fbc7c98476cb446aa3839437b3ce8ee7ca492173d0d099f7c9`.
- Decoded content streams match on **all 8 pages**.
- RGB rendering at 72 DPI with PyMuPDF matches byte-for-byte on **all 8 pages**; each raster is 596 × 842 pixels. Per-page identities are preserved in `pdf-comparison.json`.
- The document-information dictionaries resolved by pypdf match. The catalog's associated-file/name additions are explicitly retained as differences.

These checks support unchanged rendered report content and a structurally identified incremental attachment. They do not replace validation of a credential's signature or establish financial/research authority.

## Archive and manifest validation

The available reproducibility ZIP is freshly verified against the receipt:

| Check | Observed result |
|---|---|
| ZIP bytes | 38,289,769 |
| ZIP SHA-256 | `511b26c862c7332659e62e9d37aec5ef4de2c4ed395c4ab0dd8af63a2494c0bc` — matches |
| Members | 855 — matches |
| ZIP CRC | All members pass |
| `S-artifact-manifest.json` SHA-256 | `04267974facfe3c7eed98844870efed1c9eab61e06ec7f6066f7c39e5549e51f` — matches |
| Manifest payload records | All **854** records independently rehashed; zero size or digest mismatches |
| Manifest payload bytes | 63,804,557 — matches receipt |
| Manifest file bytes | 158,786 |
| All ZIP members' uncompressed bytes | 63,963,343 = payload bytes + manifest file |

Thus the apparent difference between payload bytes and total archive-member bytes has a verified denominator: the manifest does not recursively hash itself. The 855-member archive includes that manifest plus its 854 listed payloads.

`archive-search.json` records the available search scope: all four top-level publication ZIPs, both discovered nested ZIPs, every PDF member or member matching the uploaded size, and every separately published PDF under the investigation directory. All six examined ZIP containers pass CRC. No bounded search limit was reached. It is an exhaustive search of those available repository artifacts, not of unrelated remote versions or missing historical systems.

## Recovery and reproduction

The originals and recovered PDF already reside in their original supplied/publication locations. No duplicate large binary is added. `source-manifest.json`, `archive-search.json` and `pdf-comparison.json` retain identities, scope and outcomes.

From the repository root, recompute the five supplied identities, ZIP/manifest checks and original-prefix relation:

```sh
python docs/research/2026-12-09-roadmap-implementation/workers/source-integrity/verify_sources.py /path/to/supplied/files .
```

Compare rendered content with the recorded tool versions: pypdf 6.21.4, PyMuPDF 1.26.6 and pdftotext 25.03.0. Preserve the expected original and delivered hashes independently when saving or handing off the packet; do not overwrite the old receipt with a new hash.

## Tracker amendment

The old unknown “why do the executive-PDF hashes differ?” may now be replaced with **RECONCILED_SCOPED: intact original plus incremental Content Credentials attachment; text, page streams and rasters match**. The old “both are 89,605 bytes” statement must be corrected to 64,619 original / 89,605 delivered. Keep credential signature trust and augmentation actor **UNVERIFIED**. No other unknown about deployment, protected evaluation, economics, rights or authority is closed by this source-integrity finding.
