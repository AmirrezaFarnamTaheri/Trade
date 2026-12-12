# Holdings materiality and native evidence review

## Delivered behavior

`assess_portfolio_evidence(root, request, evidence_root=..., store="demo")` connects receipt-aware documentary observations to a verified canonical PAPER account revision. It computes exact gross holdings exposure, evaluates explicitly supplied factual review rules, and routes review work across non-overlapping elapsed-time horizons. It saves one immutable observational receipt in the existing experiment journal. It does not update the canonical financial account.

The contract is `tradinggym-portfolio-evidence-review/1`. It binds the immutable owner and mandate returned by `read_paper_account`, account identity, expected revision, actual account publication and financial-through clocks, explicit review cutoff/expiry, current bid-mark scenarios, source context references and review lanes. A publication transaction checks that the account still has the verified predecessor. If another decision or treasury action advances it while evidence is being read, publication fails and a fresh review is required. An exact completed retry returns its historical receipt after source expiry or later financial revisions; it does not pretend to be a fresh assessment.

| Component | Implementation |
| --- | --- |
| Strict contract | `gym-core/src/gym/domain/portfolio_evidence_review.py` |
| Exact exposure and deterministic review routing | `gym-core/src/gym/domain/portfolio_review_routing.py` |
| Native source resolution | `gym-core/src/gym/services/portfolio_evidence_sources.py` |
| Immutable account-bound service | `gym-core/src/gym/services/portfolio_evidence_review.py` |
| Contract and adverse service witnesses | `gym-core/tests/test_portfolio_evidence_contract.py`, `gym-core/tests/test_portfolio_evidence_review.py` |
| Actual-clock demonstration | `run_example.py` and the complete `example/` JSON records |

The source implementation depends on the additive verified `owner_id` and `mandate_id` response fields from treasury commit `2139854` (locally cherry-picked as `a26d4fc`). They come from the original account declaration. No caller assertion is substituted for that match. Actual owner identity and legal authority remain unverified declarations.

## Factual and financial semantics

Only existing `ResearchProtocol` observations are consumed. Each reference supplies source, series, subject, kind, unit and exact reporting-context identity. Selection uses actual native receipt availability. The existing resolver rechecks the currently selected vintage at consumption, so later withdrawal, expiry, conflicting reports and supersession cannot be bypassed by choosing an earlier cutoff.

The service requires permitted declared uses for research, derivation, storage and display before copying a source snapshot into its retained result. An unavailable source retains its reason and observation identities while withholding the source payload. Missing or unusable evidence on a held asset becomes a review gap, subject to the explicitly supplied exposure threshold and capacity. It never becomes a zero estimated loss or a favorable forecast.

The exposure calculation includes available, reserved, in-transit and unsettled positive holdings once. Opening equity and liability accounting entries do not offset gross holdings. The result is a **gross holding value at supplied bid marks**, expressed exactly as rational numbers in USDT. It is not net NAV, executable cash, liquidation proceeds, counterparty netting or liability coverage. USDT cash uses one USDT per USDT and cannot be revalued by a supplied price. Positive holdings without a mark make total value and exposure shares unknown; an unknown share is never silently compared as zero.

An event can name one exact instrument subject or an explicit declared exposure association. A macro observation linked to several assets remains a stated association, with no causal model or predictive inference. Exposures of different events can overlap and are not additive portfolio losses.

Supported rules are observation presence, exact scaled numeric comparisons (`LT`, `LE`, `GT`, `GE`, `EQ`, `NE`) and case-sensitive literal substring matching. Numeric thresholds retain the observation's explicit unit; no implicit FX, annualization or unit conversion is performed. Literal matching deliberately does not resolve negation or meanings: `unrestricted` contains `restricted` and therefore creates review work. A regression test preserves this limitation so the software cannot be mistaken for semantic footnote analysis. There is no PDF/Inline-XBRL parser, whole-filing coverage assessment, sentiment model or generated investment conclusion in this change.

## Review routing and limits

Each event declares category (`EVENT`, `MACRO`, `FOOTNOTE`), severity, an elapsed horizon from 60 seconds through 366 days, and a review deadline. Up to eight disjoint horizon lanes each have a declared capacity of zero through 64 reviews for the assessment. Capacity zero retains waiting work. Events whose horizon has no lane remain explicitly unrouted. The output does not silently choose another timeframe.

Within a lane, priority is: declared severity descending; unknown exposure before known exposure at the same severity; exact exposure share descending; deadline ascending; event ID ascending. Input order cannot change the result. The routing result separates selected, waiting and unrouted IDs. These are review suggestions, not completed human reviews or certified operator capacity. No task queue is destructively consumed, and no notification is sent.

The request is bounded to 128 KiB, 64 events, 16 marks, 16 affected assets per event and a one-day review expiry. A report is bounded to one MiB and the account's review history to 1,024 records. The history verifier streams records, retaining only the latest record and an exact request match; reading a canonical parent does not recursively materialize its review children. Budget exhaustion refuses new work while keeping exact historical retrieval available. There is no automatic archive, deletion or rotation.

General purpose-aware **financial arbitration remains gated by original STRAT-04**. The report states that prerequisite explicitly and grants no strategy qualification, order, target allocation, capital lease or promotion authority. Current `QualificationRecord` flags are declarations, and the prospective release pipeline intentionally returns `FAIL`, `ABORTED`, `INCOMPLETE` or `NOT_ESTABLISHED`. The new router does not convert test success, a copied qualification flag or an unsigned label into an independently qualified strategy stream.

## Verification

The focused suite passed **76 tests in 9.97 seconds**. Ruff passed for the four source modules and two test modules. The unchanged repository complexity ratchet reported zero functions above 20 and zero problems. `validation.json` records the exact source file hashes, committed source and observed command results. The coordinator owns full combined-suite and hosted-CI acceptance; this report does not substitute these focused counts for it.

Meaningful witnesses cover exact one-third exposure, atomic holding units, reserve/transit/unsettled balances, liability non-netting, missing marks, missing sources, declared severity/horizon/capacity, direct-subject boundaries, scaled negative numeric rules, lexical limits, each consumed use right, late source receipt, conflict quarantine, withdrawal after cutoff, quote/fact consumption freshness, immutable retries after later account revisions and expiry, identical concurrent retries, prior-consumption clock rewind, revision races during source capture, exhausted capacity and a failure after database insertion before commit. The failed publication rolls back its receipt and leaves the account unchanged; the identical fresh retry succeeds.

During test development, the synthetic fixture initially omitted its evidence directory and improperly retained numeric `measured_at` on a NEWS observation. Both were fixture corrections required by existing native ingestion. An account-chronology witness initially hit the independent quote-clock guard first; its quote was made causally valid to isolate the original account assertion. No product threshold, financial guard, test assertion or evidence-use requirement was relaxed.

## Actual-clock example

The retained example ran on source commit `514bbd9114f98c91e1bfac90529cb75abb430c94`, tree `02ff5243135f81f6adc718c34dd688c7e2409bce`, and completed at **10 December 2026, 13:04:25 Asia/Tehran**. The runtime manifest is `565949684b7a4560545da95cccd1e73e2f6f127a419f8719495f1df158628edb`. New synthetic observations were ingested with actual native receipt clocks. No retained historical observation was retimestamped.

The account declared 1,500 USDT cash, including a 300-USDT treasury hold, plus 0.5 BTC and 2 ETH. Supplied synthetic bid marks of 100 and 50 USDT gave an exact gross holding value of **1,650 USDT**. The missing ETH event affected 100 USDT (`2/33` of gross holdings) and remained a source-gap review. The BTC footnote phrase affected 50 USDT (`1/33`). Under the declared one-item intraday capacity and equal urgency, the ETH gap was selected and the BTC note remained waiting. A separately declared 90-day macro association affecting all three assets routed to its strategic review lane.

The result report hash is `9e8b1b512330d0454787585a4723fe50be0a7d2ef933f73ab31dc2a4a159c7b9`. Repeating the exact request returned an identical result. The full public canonical account response and all source observation rows were identical before and after the reviews. `example/receipt.json` pins all seven other JSON artifacts, including opening facts, initial account, observations, source receipt rows, request, result and complete runtime manifest. None of the example prices, facts, account balances or associations describe an actual venue or owner account.

Generate a new demonstration using the repository environment and a new output directory:

```text
PYTHONPATH=gym-core/src <locked-python> docs/research/2026-12-10-continuation-next/workers/intelligence-routing/run_example.py NEW_OUTPUT_DIRECTORY
```

The API invocation is:

```python
from gym.services.portfolio_evidence_review import assess_portfolio_evidence

receipt = assess_portfolio_evidence(account_root, request, evidence_root=evidence_root, store="demo")
```

The coordinating agent owns the public `portfolio-evidence-review` CLI and workspace wiring. A retained request is historical evidence; a new assessment needs current explicit declarations and clocks.

## Original roadmap cross-reference

The original crosswalk remains unchanged. This is additive scoped implementation for the holdings-materiality and review-routing portions of INV-11, ARCH-08, STRAT-02 and CAP-05. Prospective missed/false alerts, operator burden, source authenticity, real holdings, measured materiality and general semantic extraction remain unqualified. The 60-second-through-366-day review clock does not broaden the canonical spot decision's financial horizon permissions.

Exact original remaining product/architecture clauses for the next implementation decision are in `docs/research/2026-12-09-roadmap-implementation/workers/completion/remaining-requirements.md` and the unchanged `qualification-traceability/recommendation-decisions.psv`:

| IDs | Remaining acceptance content |
| --- | --- |
| MKT-01, EXE-08 | Payoff/default/redemption/assignment/corporate-action adapters; derivatives borrow/roll/assignment and funding need independent product templates. |
| MKT-04, MKT-06 | Deposits, funds, stablecoin redemption, insurance and tokenized claims are not interchangeable cash; staking/slashing/AMM/bridge/redemption require actual product loss and exit semantics. |
| PORT-02, VAL-08, CAP-11/15/18 | Maturity, accrual, funding/collateral and corporate-action posting templates, real schedules and beneficial-owner product rules. |
| PORT-04, TIME-01, CAP-13 | One owner/purpose/eight-clock contract across every consumer and qualified calendars for each product. |
| PORT-03/05/06, ARCH-04, STRAT-04 | Dated marginal utility, purpose-aware hedge/netting, contingent/collateral dependencies and independently validated multi-stream benefits. |
| STRAT-09, PORT-08 | Individual tax-lot planning and substitution require actual eligibility, jurisdiction and after-tax economics; no tax optimizer is warranted from the current declarations. |
| INV-04, CAP-04/05/06 | General Inline-XBRL/PDF/footnotes/taxonomy/sector completeness, historical universes and corporate actions, independent filing labels and accounting adjudication. |
| Architecture OV-03/08/11 | Public/external consumer inventory, staged compatibility retirement, targeted typed-evidence migration, full workspace integration and remaining source review. |

Frozen RL0/RL1 `NO_ADOPTION`, failed external-engine conformance/no runtime replacement and the protected 8 February 2027 checkpoint are unchanged. This track adds no trained model or solver and changes no original full-acceptance flag.
