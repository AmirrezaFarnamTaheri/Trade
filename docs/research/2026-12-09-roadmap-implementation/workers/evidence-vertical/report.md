# W03/W05 evidence and read-only vertical implementation

## W03 implemented scope

The existing immutable `ResearchProtocol.observations` table remains the source of truth. Legacy observation input remains supported. Its former receipt-time/hash tie-break for contradictory values at the same semantic vintage is removed: conflicting values now produce an explicit unavailable result or an `EvidenceUnavailable` exception, and screens quarantine the subject.

An optional strict `evidence` envelope adds a source document URI/hash/locator and declared authority; explicit reporting period, basis, taxonomy, concept and dimensions; measure kind, currency and integer scale; source-scoped revision/supersession; withdrawal and expiry; and usage-specific declared rights. Later revisions must identify existing predecessors in the same source, claim, store, reporting context and unit. A foreign source's larger revision cannot supersede an issuer chain. Conflicting terminal branches require explicit reconciliation.

Schema version 2 adds nullable `received_at` alongside the existing conservative `known_at`. Migration preserves historical bodies and IDs byte-for-byte; pre-migration actual receipt times remain null rather than being inferred. New receipts are native clock observations, and re-import preserves the original receipt. Receipt history and `PUBLIC_INFORMATION` reconstruction are separate modes. Reconstruction relies on declared publication clocks and does not claim that the installation possessed those documents historically.

`resolve_observation` checks evidence/usage expiry at consumption, current withdrawal/supersession, and exact reporting context. `reconcile_evidence` compares explicitly named sources and dimensionally normalized numbers, returning a conflict instead of choosing a trust rank. Source labels and syntax do not verify authenticity, legal rights, or document bytes. These flags remain false in every result.

## APIs for composition

```python
protocol.ingest_observations({"observations": [...]})
protocol.observation_history(reference, as_of, availability="RECEIVED")
protocol.observation_history(reference, as_of, availability="PUBLIC_INFORMATION")
protocol.resolve_observation(reference, as_of, consumed_at=None,
                             usage="RESEARCH_READ", availability="RECEIVED")
reconcile_evidence(protocol, references, as_of, consumed_at=None, usage="RESEARCH_READ")
```

`reference` requires `source_id`, `series`, `subject`, `kind`, `unit`; optional `context_id` selects one exact reporting context. `as_of` and `consumed_at` are zoned datetime objects. All exact observation IDs remain content hashes. `tests/test_evidence_semantics.py::fact` is a fully specified synthetic input example, not a genuine issuer filing or entitlement.

## Validation and outstanding gates

The first W03 run passed **55 tests** across the evidence semantics, observation vintages, research series and research protocol suites; lint passed and the complexity ratchet reported zero functions above 20. A subsequent added scale/context case is recorded in the checkpoint. Tests include 100→70 restatement with late old receipt, a rejected foreign-source revision 99, contradictory equal-vintage values, conflicting revision branches, withdrawal, receipt/public-history separation, expiry at consumption, malformed inputs and atomic batch refusal, unknown rights, and schema migration identity preservation. Expected numeric/time outcomes are declared independently of selection logic; independent reviewer acceptance remains open.

No actual source entitlement, source authenticity, model training right, protected evaluation access separation, full primary-document parser, or prospective task improvement is established by these changes. Protected evaluations keep their existing engine identity gate; changing source code does not silently rebind an old registered protocol. W03 as a whole remains subject to those gates.

## W05 implemented scope

`gym.services.investment_thesis.evaluate_thesis(protocol, request)` composes the existing observation journal in a single read snapshot. It requires a source-linked annual holder-distributable cash-flow fact, strictly positive share count, common-equity holder-rights declaration, matching subject and claim ID, explicit currencies/units, declared usage rights, freshness and expiry. It refuses to interpret issuer revenue as holder cash flow or silently annualize another reporting period. Other legal claim families remain unsupported.

The request defines up to sixteen named, finite annual DCF scenarios, each with one through thirty growth assumptions, discount rate, bounded terminal multiple and an explicit assumption basis. Scenarios have no calibrated probabilities or confidence claims. The output separates their per-share estimates from market mark and account NAV, which remain null because neither was supplied or calculated. Every projected cash flow links back to the three observation IDs. Full workflow-cost assumptions are reported separately from issuer cash flows; unknown costs produce abstention instead of assumed zero.

Source conflicts, stale/expired/withdrawn/missing support and unknown rights return `ABSTAIN`; declared numeric invalidation rules can return `INVALIDATED`. Successful arithmetic returns `HYPOTHETICAL_REVIEW`, with authenticity, usage rights, holder rights, financial authority and promotion authority all explicitly unverified/false. A `synthetic=false` input cannot promote those statuses. The service performs no mutation after opening its read snapshot and has no financial-writer, order or promotion dependency.

## Runnable synthetic case

`synthetic-thesis-case.json` contains complete observations and a request. Its clock is deliberately fixed to a historical synthetic fixture and must only be injected into a **demo** store. Production reads continue to use their real clock; never backdate a live receipt to make this example appear received earlier.

```python
from gym.domain.model import parse_ts
from gym.services.investment_thesis import evaluate_thesis
from gym.services.research_protocol import ResearchProtocol

with ResearchProtocol(demo_directory, store="demo", clock=lambda: parse_ts(case["fixture_clock"])) as protocol:
    protocol.ingest_observations({"observations": case["observations"]})
    report = evaluate_thesis(protocol, case["request"])
```

The checked-in `synthetic-thesis-report.json` is the reproduced output. Its flat two-year case uses 100 USD of annual holder cash flow, 10 shares, a 10% discount assumption and no terminal value. A separately specified rational oracle gives `2100/121` USD per share. This is hypothetical arithmetic, not a financial recommendation or evidence of predictive quality.

The final combined validation passed **79 tests**, with no failures or skips, across `test_investment_thesis.py`, `test_evidence_semantics.py`, `test_observation_vintages.py`, `test_research_series.py` and `test_research_protocol.py`. Lint passed and the complexity ratchet reported zero functions above 20. Adversarial cases include string booleans, nonexistent calibration, NaN, zero shares, wrong units/currency/claim class, revenue substitution, stale/current restatements, invalidation and explicit no-authority output. Root integration and independent review remain pending.

W05 as a workstream remains blocked on a selected owner task, actual permitted source documents and verified entitlements, independently reviewed extraction and holder claims, and prospective comparison against a maintained manual workflow. The service and synthetic demonstration do not close those gates.
