# Versioned claims and common dependency exposure

**9 December 2026. Scoped implementation of RISK-03, based on published commit `38698d7e7e9573a06d9c620e3438286bfd99b284`.**

The repository now has a read-only registry and exposure projection for exact product versions, holder claims and common dependencies. It connects the existing `InstrumentMaster`, `AssetScaleSpec`, documentary observation selector and verified simulation financial journal. It introduces no second balance store, execution route, authority service, dependency or lockfile change.

This closes the inspected software gap behind the original recommendation: there is now an input-dependent graph traversal, explicit dated legal-claim metadata, scope validation and conservative exposure report. Actual product terms, legal enforceability, beneficial ownership, account access and real holdings remain **UNOBSERVED**. Synthetic tests do not complete the original recommendation's real-use acceptance.

## Inputs and boundaries

The versioned `tradinggym-claim-dependencies/1` request contains one immutable registry revision, exact owner and account context, product and claim histories, dependency nodes and edges, evidence bindings, holdings, a cutoff and consumption time, and stress scenarios. Each registry belongs to one exact `LedgerScope`; combining owners or account scopes is rejected. No ownership equivalence is inferred from matching tickers, issuer labels, account labels or timezone.

| Contract | Implemented behavior |
|---|---|
| Product identity | Exact product ID and version attached to the existing `InstrumentMaster` and quantity scale. Missing or conflicting effective versions remain blocking. |
| Claim identity | Exact claim version, product version, beneficiary, issuer, custodian, denomination, segregation, lien, rehypothecation, seniority, redemption, enforceability and route eligibility. Unknowns are explicit values or `null`. |
| Dated terms | Knowledge time, effective interval, review deadline and pinned evidence binding. Historical inputs are checked again at consumption; concurrent or newly effective versions cannot be chosen by a largest-version heuristic. |
| Dependency inventory | Explicit edges, versioned targets and materiality. Missing declared edges, unknown targets, unknown inventory completeness and unsupported nonmateriality make the reachable claim unqualified. |
| Documentary evidence | Exact source reference, reporting context, observation identity and document digest. `EvidenceJournalReader` delegates to the existing receipt-aware `ResearchProtocol` selector in a read-only snapshot, preserving rights expiry, withdrawal, supersession and conflict rules. |
| Ownership context | Beneficiary must match the declared owner; source-backed availability of an ownership declaration is separate from actual ownership adjudication. |
| Balances | `FinancialStore.scope_snapshot` remains the balance source. The adapter requires a binding for every positive projected asset and aggregates available, reserved, in-transit and unsettled asset slices once per asset. Liabilities and lot overlays are never added as new assets or netted against gross claims. Unresolved suspense or swap clearing refuses projection. |
| Valuation | Positive integer numerator and denominator express marked monetary quanta per quantity quantum. Gross marks round upward by exact integer arithmetic. Missing valuation stays `null`, with a separate unvalued holding list. |
| Currency | Each monetary scale has its own total. USD and USDT, and other distinct currencies, are never combined or assumed equivalent. Conflicting scales for one asset are rejected. |
| Overlap and cycles | Duplicate holding or economic IDs are rejected. Graph traversal is iterative and cycle-safe. Dependency buckets are overlapping exposure views; a stress uses the union of affected holdings and never sums duplicate graph paths. Cycles block qualification. |

An unqualified material claim or dependency contributes to the **possible affected** holding set under a nonempty stress. This is conservative reachability at the supplied marks, not a guaranteed monetary loss bound: stale or unknown valuations remain explicitly unqualified. No default probabilities, legal recovery rates, enforceable netting, automatic discovery of hidden dependencies or real legal determinations are inferred.

`BLOCKED` means the report contains a concrete input, evidence or qualification blocker. `DOCUMENTED_INPUTS_ONLY` means the supplied documentary and simulation projection checks found no such blocker. **Both statuses keep `new_exposure_blocked=true`, `funded_authority=false`, `order_submitted=false`, `legal_approval=null` and `ownership_adjudication=null`.** Independent owner, legal and route qualification remains a separate gate. Registry presence or self-declared eligibility never grants access.

## Adapter and runnable example

The workbench integration point is:

```python
from gym.services.claims.io import evaluate_claim_exposure_body, load_claim_request

report = evaluate_claim_exposure_body(load_claim_request(request_path))
```

Raw JSON holdings cannot contain a verified-balance or reconciliation flag. They always remain caller supplied and unverified. To use existing journals, create `JournalClaimBinding` records and call `holdings_from_journal`, then pass the returned tuple as `projected_holdings` with an empty request `holdings` array. Mixing caller quantities and a journal projection is rejected. Use `EvidenceJournalReader(existing_protocol_path)` and pass its `resolve_observation` method as `evidence_resolver`; the reader refuses a missing database and performs no initialization, migration or ingestion. The input fingerprint includes the complete projected holdings when supplied.

The convenience bridge `evaluate_claim_journals_body(body, financial_path=..., evidence_path=..., bindings=..., store="live")` performs both projections. `body.holdings` must be empty. Each strict JSON binding has exactly `quantity_scale`, `claim`, `valuation` and `ownership_evidence_id`; it cannot supply a quantity or reconciliation flag. The financial and documentary sources each use their own consistent read snapshot. This is a projection, not an atomic operation across both databases.

File loading reads at most **1 MiB plus one overflow-detection byte**, then decodes UTF-8 and uses duplicate-key and nonfinite-constant rejection. Excessive JSON nesting is a structured input error. Instrument minima reuse the existing market-model validator: exact, nonnegative, plain decimal strings of at most 64 characters; scientific exponents and unbounded precision are rejected. These bounds do not change integer-quanta arithmetic.

From the repository root, with the existing Python environment active:

```bash
PYTHONPATH=gym-core/src python docs/research/2026-12-09-roadmap-implementation/workers/claim-dependencies/run_fixture.py
```

The included `fixture.json` is fictional. It has three holdings, five dependency nodes and a shared issuer, custodian, bridge and oracle. Its expected gross marks are **30,000 USD quanta at exponent 2** and **500 USDT quanta at exponent 2**, reported separately. The common-issuer scenario reaches two holdings; overlapping bridge and oracle paths never multiply those holdings. The saved `fixture-result.json` remains **BLOCKED** because actual evidence and balances were not supplied. Its declared eligible labels do not change that result.

## Validation and defects retained in the checkpoint

The focused tests cover exact integer rejection and large rational marks against `Fraction`, owner and account isolation, duplicate versions and holdings, missing and stale evidence, changed terms at consumption, unknown beneficiary and legal terms, denied eligibility, cycles, empty portfolios, and stable results under input permutation. An independent boolean transitive-closure oracle checks **128 generated directed graphs**; a 1,500-node chain exercises nonrecursive recovery. These are test cases, not market observations.

Journal integration checks verify that reserved assets remain counted once, source receipts remain unchanged, missing bindings and unresolved clearing refuse a projection, reconciliation breaks remain blocking, and raw JSON cannot promote itself to a verified journal source. Documentary integration checks cover current withdrawal, restatement, rights expiry, pinned document mismatch and publication dates that precede actual receipt. The final checkpoint records command outputs, failures and corrections; it does not reinterpret successful tests as external qualification.

The first permutation test exposed unstable ordering of holding IDs inside amount buckets. The implementation now sorts these IDs deterministically. Coordinator review also identified missing file-byte and decimal-token bounds; both were added with adversarial controls and the convenience journal bridge. The initial failures, review findings and subsequent passes are retained in `checkpoint.json`.

## Original roadmap traceability

| Original item | Scoped software contribution | Remaining original acceptance |
|---|---|---|
| RISK-03 — legal-claim and common-dependency exposure registry | Versioned identities and terms, dated evidence, exact gross projections, cycle-safe reachability, overlap rejection and conservative unknown handling. | Governing documents, independently reviewed legal entities and terms, real reconciled holdings, owner context, route eligibility and operational maintenance. |
| MKT-01 / CAP-02 — instrument and legal identity | Typed product-to-claim attachment and explicit issuer, custodian and dependency versions. | Specialized lifecycle engines and actual qualification across each asset family; this module does not implement all market lifecycles. |
| INV-01 — instrument-to-holder graph and valuation gate | Beneficiary mismatch and missing claim/valuation evidence block the projection; exact valuation denomination remains explicit. | Actual holder-rights diligence, forecast validity, complete valuation models and independent review. |
| DATA-02 — dated entity and exposure mappings | Time-valid version selection constraints and dated dependency evidence with no implicit ownership equivalence. | Maintained real entity mapping datasets and detection of undocumented changes or hidden dependencies. |
| PORT-02 / RISK-01 / RISK-12 — one ledger and authority preservation | Existing financial journal is read directly; balances are not recreated, netted or changed. | Broader host and operator qualification; no new financial authority is created here. |

The original independent review narrowed `VAL-CR24`: the earlier issuer and bridge scenarios were manually constructed examples, not a general propagation engine. The new tests establish traversal and union arithmetic for supplied graphs. They do not establish graph completeness, causal systemic dynamics, calibrated joint probabilities or real recoveries.

## Interruption recovery and next gate

Resume from `checkpoint.json`, verify the pinned baseline and recorded artifact hashes, and read the actual command results before changing scope. The source recommendation, independent-review qualification and borrowed contracts are pinned in `source-manifest.json`. Preserve the original fixture and output when adding a new case. Keep IDs and dated source versions explicit; append a new registry revision and evidence record for changed terms instead of relabeling an old assessment as approved.

Run the two focused claim test modules and the documented lint/complexity checks after a relevant change. Commit coherent increments, record their exact receipts and ask the coordinator to integrate and verify publication. Do not mark real use complete until the independently evidenced owner, actual balances, legal terms, dependency coverage and authorized route gates have been supplied and reviewed. No such evidence was available in this implementation workspace.
