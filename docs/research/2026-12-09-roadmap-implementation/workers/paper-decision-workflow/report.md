# Bounded evidence-to-PAPER decision workflow

## Implemented scope

The new entry point `gym.services.decision_workflow.paper_decision_workflow(root, request, *, evidence_root, store="demo")` composes the existing documentary evidence and financial authorities into a reproducible isolated PAPER scenario. It does not update a persistent trading account. The selected evidence partition may be `demo` or `live`; the financial environment is always `FinancialEnvironment.PAPER`, and there is no venue submission adapter.

The supported scope is fresh, cash-only, unleveraged BTC/USDT and ETH/USDT spot scenarios at venue `paper`, with exact USDT (6 decimal places) and base-asset (8 decimal places) quantities. The request accepts at most two markets, eight declared proposals and four source references per proposal. All schemas are exact: extra input fields, unsupported assets, cross-owner/mandate/account/venue scope, unknown purposes and out-of-mandate horizons are refused.

This implementation establishes a bounded software demonstration. It does not establish empirical market performance, source authenticity, independently verified source rights, an authenticated owner mandate, a live account's initial state, production deployment readiness, or completion of all original roadmap recommendations.

## Composition and authority

1. An existing `EvidenceJournalReader` selects each native observation at the requested causal decision time. Native receipt provenance, instrument subject binding, proposal availability, freshness at actual consumption, and declared DERIVE/STORE/DISPLAY rights are required. Migrated observations with unknown receipt time abstain with `RECEIPT_UNKNOWN`; the workflow never labels these observations as actual receipts. Unusable facts are not copied into the frozen evidence payload.
2. An `ExperimentRegistry` registration freezes the entire request, evidence snapshots, source manifest and runtime identity before any financial simulation. The request digest also binds the explicit evidence root and selected evidence partition.
3. Native `DecisionContext` records bind owner, documentary mandate, instrument, all eight clocks, evidence identities, and the actual opening canonical financial sequence/hash. Each proposal must agree with the declared mandate's `allowed_purposes`, `min_horizon_seconds` and `max_horizon_seconds`.
4. Deterministic arbitration selects the declared lowest priority number for each instrument. Equal-priority disagreement in target, horizon or purpose abstains for that instrument. Identical top-priority targets are corroborating declarations. No return forecast, forecast confidence or trading proposal is inferred merely from the presence of a fact.
5. The existing portfolio planner applies the declared cash, target, market depth, fee, notional and gross-weight bounds. Native feasibility produces exact asset reservations. Mandatory `SpotGrossRiskPolicy` runs separately before native capital grants and again at OMS admission. Scope-local financial sequence comparisons are used.
6. Existing `CapitalLeaseService`, `WorkflowOMS`, canonical double-entry transactions and thesis lots record the declared simulated effects. No alternate financial journal schema or competing financial authority is introduced.
7. `AccountDigitalTwin` reconciles the resulting canonical ledger. Native `spot_interval_attribution` accounts for the exact actual simulated fill principal, fees and rounding. Publication refuses unresolved order reservations or reconciliation breaks.
8. SQLite backup creates a self-contained financial database, which is independently reopened and verified before its actual bytes, digest, scope and ledger head are atomically retained with the immutable result in `ExperimentRegistry`.

## Declared execution scenarios

Both scenarios use the supplied book limit and are explicitly synthetic schedules, not empirical fill models. Principal uses cumulative ceiling rounding; fees use a separate ceiling per fill, with the canonical feasibility fee reserve sized for the declared fill count. The partial scenario refuses quantities that cannot produce two positive base and quote fills.

| Scenario | Declared schedule | Final settlement clock |
| --- | --- | --- |
| `FULL_FILL_AT_SUPPLIED_BOOK` | Admission/send at decision; one full fill at +1 second; terminal quantity and verified settlement at +2 seconds | +2 seconds |
| `UNKNOWN_DELIVERY_LATE_FILL` | Admission/send and delivery UNKNOWN at decision; cancel request, cancel UNKNOWN and cancel acknowledgment at +1 second; first partial fill at +2 seconds; terminal full-quantity report at +3 seconds; remaining late fill at +4 seconds; verified settlement at +5 seconds | +5 seconds |

The second scenario retains reservations through UNKNOWN delivery and cancel acknowledgment. A terminal report with not-yet-observed late quantity remains unsettled. Fills consume their actual exact reserves; only matching terminal/fill quantities and both settlement evidence hashes permit residual release. Each intermediate trace record includes native lifecycle, cancellation, economic effect, settlement state, quantities, held assets, available quote cash and canonical journal head. Event order remains chronological across both supported markets.

The execution, holding and settlement clocks match the selected schedule. Request expiry must be after its final scheduled settlement and no more than one day after the decision. New requests are rejected if future, expired, or supplied quotes are stale at native consumption time. Exact retries are historical retrievals of the registered result; they are not new current trading decisions.

## Recovery and idempotence

The durable boundary is one frozen registration followed by at most one immutable result publication. A per-journal lock serializes first initialization; immediate SQLite transactions protect registration and result publication. Exact request identity reuse with different inputs, source root or partition is rejected.

If interrupted after a private capital grant, fill, late fill, settlement or pre-commit publication insertion, the isolated temporary financial scenario is discarded. A retry replays the frozen source snapshots only with the exact registered code/runtime identity. It does not reread altered sources or apply financial effects to a shared account. A completed retry validates and returns the original saved result and embedded financial artifact without rerunning the scenario.

If SQLite durably commits the final result but the caller loses the return, failure handling reads the terminal publication back under transaction. It does not append a false `FAILED_ATTEMPT` claiming that persisted financial evidence was discarded. A later exact retry returns the committed result.

This is private deterministic replay plus one publication. Resumption of an ongoing shared paper/live account saga, reconciliation against external venue observations, and retained unresolved obligations across separately requested decisions remain outside this entry point.

## Request fields and runnable example

The exact top-level fields are `schema`, `request_id`, `environment`, `simulation`, `as_of`, `expires_at`, `mandate`, `markets` and `proposals`. Schema is `tradinggym-paper-decision-workflow/1`; environment must be `paper`.

The exact mandate fields are:

- Identity/scope: `owner_id`, `mandate_id`, `account_id`, `venue_id`, `quote_asset`.
- Capital/policy: `opening_cash`, `max_gross_weight`, `max_order_quote`, `max_total_notional`.
- Freshness: `max_evidence_age_seconds`, `max_quote_age_seconds`.
- Proposal scope: `allowed_purposes`, `min_horizon_seconds`, `max_horizon_seconds`.

Allowed purposes are a nonempty distinct subset of STRATEGIC/TACTICAL. The minimum and maximum horizons are integers within 60 seconds through 30 days, in ascending order. These are owner declarations used for documentary agreement; the output expressly marks owner authentication and funded authority as false.

`gym.services.decision_workflow_example.create_paper_workflow_example(evidence_root)` creates an explicitly synthetic demo fact through native `ResearchProtocol` ingestion, records actual receipt time, and returns a currently valid request. It uses no source or market connector and does not initialize a financial account. The request may select either supported scenario before its first publication.

From the integrated checkout, the example can be run as follows:

```python
import json
from pathlib import Path
from gym.services.decision_workflow_example import create_paper_workflow_example
from gym.services.decision_workflow import paper_decision_workflow

base = Path("paper-example")
request = create_paper_workflow_example(base / "evidence")
request["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
(base / "request.json").write_text(json.dumps(request, indent=2) + "\n")
result = paper_decision_workflow(base / "runs", request, evidence_root=base / "evidence")
assert paper_decision_workflow(base / "runs", request, evidence_root=base / "evidence") == result
print(json.dumps(result, indent=2))
```

The coordinator owns CLI integration at `gymctl workbench paper-workflow ROOT REQUEST --evidence-root EXISTING --store demo|live`. The Python function and example are independently tested in this workstream.

## Verification and remaining acceptance

Focused integration tests cover the complete native chain, independent stress-risk denial, exact per-transaction/per-asset conservation, independently calculated PnL, copied SQLite integrity, full/partial/late fills, UNKNOWN and cancel acknowledgment hold retention, all declared scenario clocks, two markets sharing risk/cash, exact retries, concurrent first invocation, hostile Decimal context, native financial and publication interruptions, post-commit lost return, migrated unknown receipts, native-consumption staleness and mandate refusals. The runnable example uses actual native receipt time rather than patched clocks.

The code passes scoped Ruff and the maximum McCabe complexity gate of 20. The coordinator's independent review and full integrated repository/CLI validation are separate final gates. Numerical test results and integrated commit identities are recorded in the accompanying checkpoint and coordinator receipts.

Original recommendations requiring general multiasset lifecycle support, portfolio continuation from an existing canonical financial state, generalized cross-horizon optimization, arbitrary statement extraction, prospective independently held evidence, external owner/account/venue/operator facts, or final promotion/merge authorization retain their existing acceptance disposition. The new bounded example cannot silently close those broader requirements.
