# Typed, versioned financial decision contracts

These are proposed contracts for the independent target, not claims about existing code. The executable experiment is deliberately narrower. `contract-sketches.ts` defines representative types; implementations still need schema generation, authentication, durable storage, adapter integration, migrations, and adversarial validation.

## Contract principles

Use a discriminated schema name plus semantic version. Unsupported major versions, wrong units, missing mandatory provenance and unknown authority-bearing fields fail closed. Additive descriptive metadata is allowed only in an explicitly nonauthoritative extension namespace. Contract compatibility is a reviewed producer–consumer property; changing the meaning of a field requires a new version even when its wire type stays unchanged.

Events can adopt the CloudEvents 1.0 envelope (`id`, `source`, `specversion`, `type`) while their financial payload has its own schema version. CloudEvents is an interoperability envelope, not permission, cryptographic trust, economic idempotency, ledger ordering or a financial state machine. Its `source` plus `id` uniqueness convention is useful input to deduplication. [ARCH-S05](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md)

Commands go to one designated owner, carry an expected state version, and return a durable decision. Facts are append-only and may be late or corrective. Proposals cannot be routed directly to an execution adapter. Every monetary amount has currency and scale; every quantity names its instrument and quantity unit. Use decimal strings with an agreed scale or scaled integers, rounding rule and maximum range; never binary floating point for ledger amounts. A USD balance, USDT claim, USD-denominated collateral estimate and USD mark value are different financial objects.

Financial instrument adapters enrich the shared envelope with mandatory product-specific semantics: option exercise/assignment and multiplier; future expiry, roll and variation margin; bond accrued interest and day count; FX two-leg settlement; equity corporate actions and settlement; perpetual funding and collateral currency; token contract/chain identity; lending maturity and recall. FINOS CDM demonstrates a standardized lifecycle model with composable trade state changes; adopting its concepts does not mean every TradingGYM object must be the full CDM. [ARCH-S06](https://cdm.finos.org/docs/event-model/)

## Interface catalog

| Producer → consumer | Contract | Mandatory content | Receiver owns / must not infer |
|---|---|---|---|
| Ingestor → evidence store | EvidenceObservation.v1 | Source identity, licensed use, event/knowledge/effective times, original locator/hash, units, quality, supersession, confidence | Owns storage/provenance; does not treat content as instructions |
| Instrument service → all financial modules | InstrumentDefinition.v1 | Stable economic and venue IDs, product type, currency, lot/tick/multiplier, calendars, settlement, expiry, financing/custody semantics, validity interval | Eligibility owner can disable; absence never implies default spot rules |
| Research → investment analysis | InvestmentThesis.v1 | Claim graph, scenarios, valuation currency/date, assumptions, horizons, catalysts, invalidations, evidence, counterevidence, uncertainty | Analyst may explain or propose; no order permission |
| Research planner → sandbox | ExperimentProtocol.v1 | Question, hypotheses, data vintages, split/holdout policy, baselines, costs, metrics, trial budget, stop rule, hashes | Scheduler enforces resource/data scope; cannot unlock confirmation data |
| Evaluator → promotion authority | EvaluationAttestation.v1 | Exact candidate, protocol, data and environment hashes, all-trial registry, out-of-time outcomes, limitations, confidence, scope, validity interval | Scientific evidence only; not a capital grant |
| Strategies/analysts → allocator | DecisionProposal.v1 | Economic target or thesis action, sleeve, all seven time axes, net cost assumptions, uncertainty, evidence, mandate/artifact versions, expiry, state basis | Allocator resolves conflicts under policy; natural language is descriptive |
| Allocator → admission kernel | PortfolioIntent.v1 | Desired target change, exposure/risk deltas, source proposals, sleeve attribution, existing obligations, exact action envelope, expected version | Kernel enforces current constraints; target is not an executable venue order |
| Risk/treasury → admission kernel | GuardDecision.v1 | Approved/denied/unknown, named predicates and versions, input snapshot, freshness, reason codes, validity bounds | Unknown is not approval; only kernel binds acceptable result to current reservation state |
| Admission kernel → journal/outbox | CapitalReservation.v1 | Cash/inventory/margin resource keys, quantities, ownership, state, linked intent, expiry while unsent, terminal release predicate | One serialized writer owns consume/release; a lease timeout does not release a sent obligation |
| Admission kernel → execution | ExecutionPermit.v1 | Exact intent hash, grant and policy epoch, guard decisions, committed reservation, max child quantity/notional/collateral, accounts/venues, expiry, price/order restrictions | Execution may optimize within bounds; it cannot broaden target or reuse grant budget |
| Execution → adapter | OrderCommand.v1 | Durable logical order ID, parent permit, child number, venue identity, price/size/type, dedup key, ownership, cancellation/replacement lineage | Adapter enforces venue semantics and scope; retry requires adapter-specific proof of idempotence |
| Adapter → journal/reconciliation | VenueFact.v1 | Venue order/trade IDs, command lineage if known, occurrence and observation times, ordered source sequence if available, quantity/price/fees, status and provenance | A timeout classification never pretends to be a venue rejection |
| Reconciler → incident/journal | ReconciliationFinding.v1 | Compared snapshots/watermarks/coverage, differences, severity, unknowns, owner, proposed correction, evidence, hold scope | Retain unresolved obligations; adjustments are append-only and separately authorized |
| Governance → enforcement | CapabilityGrant.v1 / Revocation.v1 | Principal, explicit verbs, account/assets/venues, capital/compute budget, capability dimension and level, issuer, effective interval, policy epoch, model/guard versions | No authority implied by level number; no authority inherited from retrieved content |

## Approval sequence and atomic boundary

1. Authenticate the requesting principal and validate the proposal schema before interpreting its financial meaning.
2. Resolve mandate, instrument and eligibility versions; convert the target into an explicit portfolio intent with attribution.
3. Compute independent risk/liquidity estimates against a named snapshot. Expensive calculations may run outside a transaction, but their results are only candidates for admission.
4. In the short reservation transaction, check account/resource versions, mandatory freshness, live commitments, protected reserves, policy epoch and relevant risk bounds. Reject or recompute if the snapshot changed materially. Commit the reservation, approval record and durable outbox record together.
5. Before each external child command, enforce the current epoch, remaining envelope, reservation ownership, current mandatory guards and adapter health. Send only after the durable record is confirmed.
6. Observe reports, apply deduplicated fills, and consume/release resources according to confirmed outcomes. Reconcile startup, reconnects and periodic snapshots before resuming risk increases.

Serializable database semantics can prevent certain anomalous concurrent commits, but application code must retry the whole transaction after a serialization failure. This does not make an external venue side effect transactional; never put a live venue call inside a transaction retry loop. [ARCH-S07](https://www.postgresql.org/docs/18/mvcc-serialization-failure-handling.html)

## State vocabulary

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Rejected: invalid or denied
    Proposed --> Reserved: admission committed
    Reserved --> Released: expired before send
    Reserved --> Sent: durable dispatch
    Sent --> Uncertain: no definitive outcome
    Sent --> CancelPending: cancel requested
    Uncertain --> CancelPending: authorized cancellation
    CancelPending --> PartFilled: delayed fill
    Sent --> PartFilled: partial fill
    PartFilled --> CancelPending: cancel remainder
    PartFilled --> Filled: remaining fills
    Uncertain --> Filled: external confirmation
    CancelPending --> Released: confirmed terminal remainder
    Filled --> Reconciled: verified records
    Released --> Reconciled: verified records
```

This diagram omits venue-specific replacement and correction branches. A factual late fill can still arrive after a local terminal classification: record it as an exception, update the journal and quarantine new risk. FIX explicitly describes fills occurring during cancel/replace transitions and distinguishes pending cancellation from completed cancellation. [ARCH-S04](https://www.fixtrading.org/wp-content/uploads/download-manager-files/FIX-Latest-as-of-EP284-Order-State-Changes.pdf)

## Example financial intent and reservation

```json
{
  "schema": "finance.portfolio-intent",
  "version": "1.0.0",
  "intent_id": "synthetic-intent-0042",
  "mode": "SIMULATION",
  "issuer": "portfolio-controller",
  "mandate_ref": "synthetic-mandate@3",
  "policy_epoch": 12,
  "account_id": "synthetic-account",
  "sleeve_id": "tactical",
  "instrument_id": "synthetic:spot:asset-a",
  "action": "INCREASE_LONG",
  "max_quantity": {"decimal": "2.000", "unit": "asset-a", "scale": 3},
  "max_price": {"minor_units": "100000", "currency": "USD", "scale": 2},
  "max_cash_cost": {"minor_units": "201000", "currency": "USD", "scale": 2},
  "time_axes": {
    "observation_frequency_seconds": 1,
    "feature_lookback_seconds": 86400,
    "prediction_horizon_seconds": 604800,
    "decision_frequency_seconds": 3600,
    "execution_horizon_seconds": 600,
    "expected_holding_seconds": 604800,
    "rebalance_frequency_seconds": 86400
  },
  "source_proposal_ids": ["synthetic-proposal-009"],
  "evidence_snapshot": "sha256:illustrative-only",
  "expected_portfolio_version": 17,
  "expires_at": "2026-12-08T17:00:00Z"
}
```

The example is intentionally marked simulation and uses an illustrative hash. A real permit would not accept that hash, an expired timestamp or a simulation scope. `max_cash_cost` includes an explicit allowance beyond the raw quantity × price; a product adapter must specify fee and financing assumptions rather than treating this example's allowance as a recommended buffer.

## Security and integrity requirements outside the sketches

Bind grants to authenticated service identities and a protected signing/verifying service. Validate issuer, audience, freshness, policy epoch, scope and cumulative budget independently of the payload signature. Avoid bearer capabilities that an untrusted agent can forward or duplicate across accounts. Secrets stay in a minimal adapter/custody boundary; withdrawal and signing authority are separate from order submission. NIST's policy decision/enforcement distinction supports the boundary, but does not itself specify a financial capital model. [ARCH-S01](https://csrc.nist.gov/pubs/sp/800/207/final)

Use a unique economic command identity, not merely a message ID. Persist the original payload for duplicate-key comparisons. An identical ID with changed parameters is a conflict, not a harmless retry. The AWS idempotent-API discussion is relevant practical evidence for preserving retry identity and handling ambiguous results; venue-specific guarantees must still be verified. [ARCH-S08](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

Promotion and demotion append a new capability envelope with an effective interval. For online adaptation, validate the permitted update family, data bounds, parameter bounds and rollback behavior; the new artifact hash is recorded even if the family remains authorized. Changes to optimizer objectives, reward definitions, leverage scope, market access, authority rules, or evaluation data are outside a routine parameter-adaptation envelope.
