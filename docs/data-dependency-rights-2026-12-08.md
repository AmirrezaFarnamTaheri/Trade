# Data and software rights evidence register

Reviewed **8 December 2026** for the local audit follow-through. The inventory is complete for the declared scope below. **Governing dataset permissions remain unestablished.** The reviewed packet does not contain acquisition-bound grants for the three checkpoint inputs, so their rights fields remain `UNKNOWN`. This is an evidence finding, not a conclusion that a particular use violated an agreement.

Software declarations and dataset rights are separate. The repository's [MIT license](../LICENSE) covers its stated software scope; it does not supply a market provider's data grant, an account's fee entitlement, or permission to train, redistribute or operate a commercial/live system with acquired data. The [current ownership map](current-ownership.md) preserves local investigatory scope, disarmed custody and the existing owner exceptions.

## Registers and method

| Register | Contents | Readable exports |
| --- | --- | --- |
| Data and derived artifacts | Nine provider/data/model families, exact inspected metadata hashes, intended uses, first checkpoint trace targets and unresolved acquisition/use fields | [JSON](data-rights-register-2026-12-08.json), [CSV](data-rights-register-2026-12-08.csv) |
| Software dependencies | Every entry in `gym-core/uv.lock`, the main and optional-kernel Cargo locks, plus two Python build-system declarations; declared licenses, exact-version evidence files and unavailable alternatives | [JSON](dependency-license-register-2026-12-08.json), [CSV](dependency-license-register-2026-12-08.csv) |

The software register reads project manifests and installed Python or cached Cargo metadata. It hashes each observed license/notice file and retains its exact evidence path. It distinguishes a cached source archive from an installed binary and a package's declaration from bundled-component notices. The corresponding recovery packet retains the inspected license evidence; the register is not a substitute for the notices and other requirements of an actual distribution.

The data register reads the frozen checkpoint, registered intent, acquisition source code and committed provenance records. The remediation checkout has no raw runtime `data/` directory. No raw checkpoint database, archive, future holdout or model-weight file was loaded or scored for this inventory. A targeted search of tracked docs, evidence and acquisition code did not locate an acquisition-bound terms version or agreement for these inputs. This scope does not establish that no agreement exists elsewhere.

`UNKNOWN` means that the necessary evidence was not supplied in the reviewed packet. It is not replaced with “allowed” because an endpoint accepts a request, a code repository is public, or a cached archive has a matching checksum.

## First three checkpoint trace targets

These are the three inputs actually named by the [frozen protocol](2027-02-08-checkpoint-protocol.md), selected before looking for a convenient license. They remain logical dataset families until the exact operator artifacts are supplied.

| ID | Input and checkpoint use | Evidence verified here | Missing acquisition/use evidence |
| --- | --- | --- | --- |
| `DATA-01` | Wallex candle history in `data/live/market.db`; G2 development and historical diagnostic windows, plus paper continuity | Frozen protocol, trial log, adapter source and the dated universe manifest | Exact database/export hash and vintage, acquisition dates, terms at acquisition, applicable grant and intended-use decision |
| `DATA-02` | Wallex archived `book_top`, trades and depth segments; G1 depth observation and G2 executable-cost research | Frozen protocol and public-feed acquisition source | Exact archived segment/export identities, acquisition records, applicable terms, retention and derived-use permissions |
| `DATA-03` | Nobitex observations in `multi_venue_quotes.sqlite3`; G1 secondary-feed observation and G2 venue comparison | Frozen protocol, recorder and adapter source | Exact snapshot/row provenance, governing agreement and permission for the proposed use; modeled fees are a separate unverified entitlement |

The trace result is **source and intended use identified; acquisition-bound grants not established**. None of the three is called rights-cleared. Completing the trace requires an independent reviewer to follow each exact retained artifact to its acquisition record, applicable terms or separate agreement, and the intended internal/derived/redistributed/live use. Existing scientific evidence is retained while that evidence gap remains; this review does not delete or silently replace it.

## Additional research inputs

| ID | Family | Recorded use and evidence limit |
| --- | --- | --- |
| `DATA-04` | Binance monthly spot archives | Historical ranking and previously consumed research windows; source validates downloaded checksums but does not retain acquisition-bound terms |
| `DATA-05` | Binance USD-M monthly funding archives | Registered funding-confirmed-trend-forward study; the protocol requires monthly files covering 8 February 2027 before scoring. No future archive was acquired or scored here |
| `DATA-06` | Yahoo Finance daily proxy closes | Historical passive-mix benchmark; proxy futures/equities/BTC are distinct from Wallex token and executable-book observations. Provider and upstream supplier grants remain unknown |
| `DATA-07` | Bybit spot and linear reference snapshots | A retained November 28 excerpt has exact bytes and observation times; later full-feed identity and use permissions remain unknown |
| `DATA-08` | AbanTether reference quotes | Recorder and adapter support are visible; actual retained observations and their governing permission are not established by source alone |
| `DATA-09` | Locally fitted GRU lineages and derived paper output | Registration files declare model hashes and dates; weight bytes and upstream training-data rights were not verified in this inventory |

The [Binance acquisition script](../gym-core/scripts/binance_archive.py) compares a fetched archive with the provider's `.CHECKSUM` and retains cached files. That demonstrates an integrity mechanism. It does not record which legal terms governed a download or a separate grant. The [Yahoo proxy script](../gym-core/scripts/passive_mix.py) caches derived closes without an accompanying terms/acquisition receipt. Neither mechanism alone proves coverage, economic validity, independent custody or permitted use.

### Dated Binance primary-source check

The [published dataset terms](https://github.com/binance/binance-public-data/blob/d3357a5c33bac92b60f2afb7f28a63991f099bcd/TERMS_AND_CONDITIONS.md), version 1.0 with a stated update date of August 26, 2026, describe a noncommercial data grant, personal research limits, restrictions relevant to live proprietary/commercial uses, and separate commercial licensing. They include derived outputs and preserve earlier downloads under their earlier terms. The [official README](https://github.com/binance/binance-public-data/blob/master/README.md) separately labels repository code and links the dataset terms. These publications do not establish which grant governs the retained TradingGYM downloads.

The inspected terms are pinned to commit `d3357a5c33bac92b60f2afb7f28a63991f099bcd`, Git blob `d47bf55acfd83456d6fe57b31f400b42bda83c19`, and SHA-256 `99c4921dbe023cd68c1a447775707d621453cc78aec6ac0bfe2e6c06a5114ee0`. The 9,807 returned UTF-8 bytes reproduce that Git blob identity. The commit date, October 16, differs from the text's stated update date; neither is an acquisition date for the project's datasets. The data JSON preserves this current-publication receipt separately from the unknown governing-acquisition fields.

## Software license evidence

The inventory contains **145 entries**: 50 Python lock entries, 65 main-workspace Cargo entries, 28 optional-kernel Cargo entries, and two unresolved Python build declarations. Entries are lock-specific; a crate appearing in both Rust locks is counted twice. The register preserves Python version/platform branches rather than silently dropping packages absent from this Linux/Python 3.11 environment.

| Evidence status | Entries | Meaning |
| --- | ---: | --- |
| Exact installed Python license files observed | 45 | Package version, metadata and its present license/notice files were inspected |
| Python locked alternative not installed | 3 | Windows `colorama` and the Python 3.12+ NumPy/SciPy alternatives are recorded without borrowing another version's license |
| Local repository license observed | 8 | Python/local-crate rows derive their declaration from the repository MIT license and relevant manifest inheritance; this does not assert optional-kernel installation |
| Python build declaration unresolved here | 2 | `uv_build` and `maturin` constraints are declared but are not installed in the inventory interpreter; the isolated kernel build tool is recorded separately |
| Exact cached Cargo license files observed | 83 | Source manifest and license bytes were inspected; the cached `.crate` archive matched its lockfile checksum |
| Exact cached Cargo manifest only | 4 | Exact package metadata declares a license, but the inspected archive contains no matching standalone license/notice file; this limitation remains explicit |

There are **228 distinct observed license/notice files** within **364 distinct retained evidence files**, including package metadata and project manifests. All 87 observed cached crate archives matched their lockfile SHA-256 values. The final main lock records `serde_json` **1.0.157** and `pin-project-lite` **0.2.19** after the separate vulnerability remediation. A license inventory and a vulnerability scan answer different questions; current scanner scope is documented in the [scan review](secret-scan-review-2026-12-08.md).

A subsequent isolated kernel build used `maturin 1.16.0`. That observed build-tool version does not pin the project's build constraint or establish the license-file inventory of every future build environment. The full lock-specific Cargo source closure, including conditional Windows/WASM entries, is now cached and checksum verified.

Selected directly declared Python dependencies illustrate why roles and exact evidence matter:

| Role | Dependency | Observed declaration |
| --- | --- | --- |
| Runtime | `aiohttp` 3.14.5 | `Apache-2.0 AND MIT` |
| Runtime | `cryptography` 50.0.2 | `Apache-2.0 OR BSD-3-Clause` |
| Runtime | `zstandard` 0.25.0 | `BSD-3-Clause` |
| Runtime | `tzdata` 2026.6 | Apache 2.0 package declaration and license files |
| Research | NumPy 2.4.6; scikit-learn 1.9.1 | NumPy declares several component licenses; scikit-learn declares `BSD-3-Clause`. Preserve actual bundled notices |
| Verification | Hypothesis 6.170.23; CVXPY 1.9.4; skfolio 1.15.5 | `MPL-2.0`; `Apache-2.0`; BSD 3-Clause text, respectively |
| Development | pytest 9.2.0; Ruff 0.17.6 | MIT declarations |

The inspected NumPy and SciPy wheel notices identify bundled OpenBLAS/LAPACK and GCC runtime components; the latter includes `GPL-3.0-or-later WITH GCC-exception-3.1` and libquadmath's `LGPL-2.1-or-later`. Flattening these distributions to one top-level BSD label would omit relevant evidence. The register retains their license files and declarations without deciding that every future binary-distribution configuration satisfies those terms.

The software scope covers these source locks and observed distribution files. It does not certify every installed file against a locked wheel, the complete bundled binary/OS/browser closure, a commercial redistribution package, or an external engine suggested by prior research. Proposed frameworks, alternative simulators and foundation-model checkpoints remain research options until a specific version, artifact and intended use are separately reviewed.

## Integrity and completion conditions

All **22 artifacts** named by the existing [portfolio-execution replay manifest](../evidence/studies/portfolio-execution/replay_manifest.json) match their retained digests. The [universe manifest](../evidence/studies/portfolio-execution/prospective_universe_manifest.json), [reference excerpt](../evidence/studies/portfolio-execution/global_reference_first_receipts.json) and model registrations have separately recorded byte hashes. A manifest hash identifies that manifest; it is not misreported as a hash of an absent raw database or weight file. The broader documentation check preserves 163 frozen/product/historical-evidence files unchanged.

For each missing dataset-rights packet, record the exact artifact hash/version, acquisition date and source, the applicable archived terms or signed agreement, intended use and downstream derivatives, retention/redistribution/training obligations, and the responsible rights decision. Update a row only when that evidence exists. No current source fix, paid acquisition, new product approval, owner eligibility conclusion or funded permission is implied by an `UNKNOWN` row. No such acquisition or authority change was made during this review.

The completed local work is the inventory, source trace, primary publication check, retained-license evidence and hash verification. The remaining items require actual acquisition/entitlement records, the separately scheduled empirical evidence, or explicit owner/host decisions. They are kept open rather than converted into a paper clearance.
