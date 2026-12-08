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

W05 composition is the next increment and is not complete at this checkpoint.
