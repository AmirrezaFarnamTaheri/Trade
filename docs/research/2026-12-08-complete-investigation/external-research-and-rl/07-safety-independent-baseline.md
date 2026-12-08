# G5 independent safety, reliability and human factors baseline

**Status: frozen before implementation, prior audit or other review inspection.**

Scope: systems safety, assurance, financial invariants, security, reliability and recovery, operating responsibility, uncertainty communication, accessibility and English/Persian financial meaning. This baseline is a first-principles hypothesis set, not a finding about TradingGYM. The external research brief and dedicated RL brief are the only project-specific material read before this freeze.

## Problems worth solving

A useful financial research tool must prevent three distinct losses: false scientific confidence, corrupted financial meaning, and unintended operational authority. A paper experiment can be scientifically invalid without losing money; a deployment can preserve exact accounting yet execute an unwanted order; a correct risk formula can operate on stale or wrongly denominated data. Treat these as separate assurance questions. The first product question is whether the tool helps a user make a better reproducible research decision at tolerable cost. Creating a broad autonomous trading platform is not an assumed goal.

## Necessary capability model

1. **Explicit authority.** Distinguish inspect, simulate, propose, approve, paper execute, live execute, transfer and recovery permissions. Mode labels are not permissions. Unknown or inconsistent authority must not expand privileges. The irreversible boundary must independently validate current authority and current risk facts.
2. **Financial types and conservation.** Every quantity must carry instrument, unit, quote currency, precision, timestamp and provenance appropriate to its use. Cash, reserved cash, fees, liabilities, equity, realized/unrealized P&L and pending settlement require explicit semantics. Reservations and fills must be idempotent and reconcilable; a balance display is not a ledger.
3. **Causal and temporal correctness.** Separate event time, observation time, ingestion time and decision time. Use monotonic elapsed time for freshness, with deliberate behavior on suspend/resume and clock changes. Identify look-ahead, reordering, duplication, gaps and delayed acknowledgements. A safety decision must bind to the data version it checked.
4. **Known degraded states.** Disconnection, partial writes, cancellation uncertainty, stale prices, revoked credentials, malformed data, insufficient disk, restart and corrupted checkpoint must produce explicit restricted states with owned recovery procedures. An unacknowledged cancel is not an absent position.
5. **Independent risk and reconciliation.** Policy output, human clicks and ML/RL actions are proposals. Hard constraints live outside their reward or decision process. Reconciliation is an authority prerequisite after uncertainty, not a dashboard decoration. Emergency behavior must be financially specified: stop issuing, cancel pending, reduce exposure and liquidate are different operations.
6. **Bounded scientific claims.** Surface sample size, uncertainty, costs, selection history, simulator limitations, data rights and holdout use with each result. A green check means only the specific test that passed. Distinguish source presence, executed evidence, installed behavior and funded authority.
7. **Traceable release and dependency trust.** Build artifacts need identity, dependency inventory, provenance, update/rollback policy and a verification mechanism appropriate to distribution. Integrity of a hash alone does not establish trusted origin. Secrets and sensitive records need minimized collection, access control and retention.
8. **Operational evidence.** Each high-consequence claim needs a small assurance argument: claim, assumptions, hazards, controls, evidence, counterevidence and owner. Define restoration objectives from business needs; test restore using an isolated copy. Logs should support reconstruction without exposing credentials. Alerting must link to an owner and permitted action.
9. **Human understanding and accessibility.** Critical actions and states must remain understandable under stress, color blindness, keyboard use, screen readers and narrow screens. English/Persian localization must preserve numeric signs, currency units, dates, scientific notation, identifiers and bidirectional text. Direction changes cannot reverse financial semantics.
10. **Maintainable scope.** Prefer one financial semantic kernel, one authority state model and one canonical evidence format. Preserve independent defense where it blocks a distinct failure; remove duplicated policy and cosmetic checks that disagree. Complexity earns its maintenance cost through measured benefit.

## Outside-in alternatives and comparators

| Direction | Minimal useful design | Advantage to demonstrate | Reason to stop |
|---|---|---|---|
| No-build research discipline | Versioned notebooks/CSV, manual reviewed experiment record, existing charting and broker tools | Faster, fewer incorrect research decisions than current manual workflow | Custom app cannot outperform documentation and small scripts on the real task |
| Offline research workbench | Read-only datasets, deterministic replay, exact financial semantics, reproducible reports, no live adapter | Reproducibility and user comprehension with low operating burden | User demand is only monitoring or manual comparison |
| Paper execution laboratory | Explicit event ledger, fault scenarios, reconciliation and execution-cost evaluation | Reveals economically material model failure unavailable in batch backtests | Simulated order mechanics cannot be validated against observed venue data |
| Thin integration shell | Adopt an established execution/accounting engine and keep project-specific research and EN/FA interface | Less semantic duplication and lower verified maintenance cost | Adapter semantic mismatch exceeds benefit |
| Narrow execution service | Small independently governed permission/risk boundary, audited broker integration, owned operations | Verified recovery and execution correctness for a specific venue/instrument | Missing operator, reconciliation truth, threat model or authorization |
| General autonomous platform | Many venues, agents, data sources and distributed services | Only justified by measured scale or unique tasks | Research uncertainty or existing integration tools already solve the problem |

## Candidate transfers to test, not assume

- Aerospace/system safety: hazard-led design and small assurance cases; do not copy certification paperwork or claim certification.
- Control: separate performance controller from a runtime safety supervisor, with verified fallback and observation uncertainty; financial markets may not have a physically invariant safe set.
- Distributed systems: state machines, fencing, replay and idempotency; exactly-once business effect depends on external venue guarantees and reconciliation.
- Measurement science: units, calibration, uncertainty budget and traceability; a precise number may still be unidentifiable or model-dependent.
- SRE: user-oriented service objectives, error budgets, incident ownership and restoration drills; uptime is not the primary objective when continuing operation increases financial loss.
- HCI: study actual comprehension of uncertainty and authority, action slips, task completion and recovery; no claim of usability before observation of users.

## Independent hypotheses and rejection criteria

H1: Binding admission decisions to typed financial facts, data versions and authority epochs will expose more material failure modes than adding another model. Reject if a traceable inventory and adversarial tests show these boundaries are already coherent and enforced.

H2: A tiny explicit state model of reservation, submit, acknowledgement, cancel and recovery can identify a useful counterexample. Stop when bounded exploration adds no untested failure mode; do not build a parallel production engine.

H3: An evidence-linked authority/uncertainty interface will improve EN/FA comprehension more than a richer dashboard. Test against a plain text/table baseline. Reject if accuracy or decision time worsens or language effects remain unaddressed.

H4: A research-only deployment plus restore drill may deliver more practical value than live expansion. Compare ownership cost and actual user needs before adding operational authority.

## Noncompensable gates

No attractive return, feature count or aggregate priority score can compensate for missing authorization, unbounded loss from unit/ledger mismatch, unresolved externally uncertain order state, leakage invalidating scientific evidence, exposed secrets or an untested recovery procedure required to claim operational readiness. Passing a finite model or a test suite does not establish market safety, profitability or production authority.

## Planned evidence work

Read focused implementation and real CI/test/config definitions; inspect official current standards and relevant original papers; record exact read depth and limitations. Run at most one bounded independent model/fault experiment if it addresses a concrete boundary. Keep artifact code, configuration, traces and a predeclared stopping rule. Propose a human study without pretending participants were recruited. Score recommendations ordinally with 16 dimensions and 17 assessment fields; never aggregate away a hard gate.
