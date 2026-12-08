# Independent publication review

**Disposition: complete; no blocking publication issue found in the reviewed scope.**

Review date: 8 December 2026. This review covers the four canonical delivered archives, their two nested ZIPs, structural integrity, file sizes, credential indicators, and accidental publisher-download indicators. It does not publish or modify the repository.

## Archive integrity and size

All four ZIPs pass CRC verification, have no absolute or traversal paths, contain no symbolic links, and contain no individual member above 50 MiB. The largest archive is 38,289,769 bytes (36.52 MiB).

| Archive | Bytes | Members | SHA-256 |
|---|---:|---:|---|
| TradingGYM-Audit-Package.zip | 1,191,460 | 147 | `d42e0a317c4c426163bdc7520d1aa1e29f9801c524e90f4cf70f12937046634b` |
| TradingGYM-Complete-Research-Package.zip | 36,391,098 | 355 | `64cb7cf13dac37b11b5a4229476aabcb630ec68c1053439633242a99e86ff9ef` |
| TradingGYM-Follow-Through-Evidence.zip | 9,607,851 | 5,810 | `47d427543d2dfcddf8e9c64f35b0c6b2046c524069bfcc6e23a79549ce8f0844` |
| TradingGYM-Complete-Research-and-Reproducibility.zip | 38,289,769 | 855 | `511b26c862c7332659e62e9d37aec5ef4de2c4ed395c4ab0dd8af63a2494c0bc` |

The nested `weekly-mutation-evidence.zip` (8 entries) and `10-software-license-evidence.zip` (364 entries) also pass CRC, path, and symbolic-link checks. The latter is intentional software-license evidence.

## Credential review

Used the existing Gitleaks 8.24.2 binary from the prior follow-through work. No installation, paid service, source edit, or new allowlist was needed. Scans used redacted output and maximum decode depth 2.

The outer extracted archives produced **234 `generic-api-key` findings**, all classified from their source context:

| Classification | Findings | Disposition |
|---|---:|---|
| SHA-256 evidence/source manifest values | 208 | False positives from filenames containing key, token, or secret |
| Ordinary audit classification in CSV | 21 | False positives in the classification column |
| Financial instrument descriptor in recommendation prose | 4 | False positives in markets/horizons text |
| Recommendation schema keyword argument | 1 | False positive for `integration_dependencies=` |

**Confirmed credentials: 0. Unresolved findings: 0.** The scanner exited 1 for the outer scan because it detected the generic matches; this is not described as an empty scanner result. The separate scan of both extracted nested ZIPs found zero matches and exited 0. Approximately 101.46 MB was scanned in the outer pass and 6.23 MB in the nested pass. Per-finding dispositions and redacted scanner results are retained.

## Publisher-download assessment

The eight PDF members are the authored research reports, executive brief and figures. All sixteen HTML files are portable report examples. Filename and content-type review found no unexpected scientific publisher paper/full-text download candidate. Source-license files in the software evidence ZIP are intentional attribution evidence. The autonomous report, executive brief and workbook in the current standalone output match their canonical archive bytes.

## Scope and reproducibility limits

This is a bounded publication review, not a proof of absence of every possible secret or a copyright certification. Pattern scanning does not exhaustively interpret all binary array, database or PDF internals; no live credential validation was attempted. Original archives, source evidence and repositories were not modified. No external writes were made.

## Review evidence

- `publication-review.json`: machine-readable disposition and scope.
- `publication-archive-structural-review.json`: archive metadata, checks and hashes.
- `publication-secret-triage.json`: all 234 findings with classification and no candidate secret values.
- `publication-gitleaks-redacted.json`: fully redacted outer scanner output.
- `publication-gitleaks-nested-redacted.json`: empty nested scanner result.
