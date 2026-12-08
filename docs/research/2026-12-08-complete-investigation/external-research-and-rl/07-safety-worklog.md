# G5 safety, assurance, reliability and human factors research

Status: IN PROGRESS. Last recovery checkpoint: 2026-12-08T14:26:34.877725+00:00.

## Independence and recovery

Read the full external brief and RL brief before implementation. Baseline frozen in `07-safety-independent-baseline.md`; SHA256 `662a9b119c4c503e1eed446968f1e1a4e6174910f11e9b243f575effd979ed09`. No repository or previous review read before freezing. Own all `07-safety-*` files. Main repository remains read-only. Parent agent handles durable artifact saving.

## Current work state

Completed: outside-in baseline and hypotheses; initialized this report and source register.

Next: inspect targeted repository financial/authority/recovery/UI implementation and actual CI/test/config definitions; retrieve official current primary safety/security/accessibility/operational references; preregister a small boundary experiment only if evidence warrants it. Then synthesize capability map, 6–10 recommendations with 17 fields and 16 ordinal dimensions, experiments, dispositions, limitations and residual questions.

## Evidence conventions

- Source presence: relevant code or documentation exists.
- Executed evidence: a particular command/test was run and its actual result retained.
- Installed behavior: a specific built/installed application was observed.
- Operational authority: a separate explicit authorization and operational gate; neither source nor test pass grants it.
- External evidence: official documents or original papers with version/status, exact read depth and applicability.
- Inference: reviewer reasoning, labeled; anticipated benefits are not measurements.

No experiment, installed application or human study has been run yet. No funds, external messages, deployment or new permissions are involved.

## Checkpoint 1 — selected source/configuration observations

- CI `validate.yml` read in full. It defines Linux/Windows Rust checks, Python research+verification dependencies, critical and weekly mutation cohorts, pinned browser/axe checks, lockfile SBOMs, dependency/secret scanning, restricted Windows VM service tests, and Linux-produced/Windows-restored synthetic encrypted archive jobs. These are configuration observations, not results from this review.
- Security and native lifecycle documentation explicitly distinguish unpublished source from dated installed receipts and funded authority. Current source remains documented DISARMED and host-unqualified. No installed behavior observed here.
- `authority.rs`, `fencing.rs`, `spot_lifecycle.rs`, `native_effect.rs`, `native_risk.rs`, `balance_receipts.rs`, `restore_gate.py` and `release_signing.py` read in full. Strong controls include durable intent before send, retaining holds after uncertain first-byte outcome, pair invalidation after own activity, conservative exact balance rounding, own-fill risk measurement, readonly restore inspection and ECDSA release signatures.
- `fencing.rs` and `spot_lifecycle.rs` call-site search found only their definition and `spot_lifecycle_c01_c15.rs` tests. Their pure policy helpers must not be mistaken for installed effects. The fencing helper uses a custom SHA256 payload-plus-key construction under a field named `hmac_or_sig`; it has no explicit future-date rejection. This is a source/model limitation, not an asserted active vulnerability.
- Native documentation explicitly admits that local receipt order cannot establish the age of an upstream cached venue snapshot. A bounded observation-equivalence experiment may demonstrate why repeated matching reads cannot close that external assumption.
- Recovery documentation records the owner's cancellation of off-machine scheduling and second-host restoration. Do not silently reinstate them; any recommendation must preserve the accepted exception and distinguish local integrity drills from host-loss survival.
- Browser smoke source includes EN/FA, mobile target sizing, keyboard focus, confirmation cancellation, freshness failure/recovery and selected plot-sign checks. `workspace-utils.js` has bidi-isolated identifiers/amounts. No browser execution or user study performed in G5.

Next: deepen selected official sources; inspect actual updater and browser axe scope; preregister and execute one bounded model; complete recommendations and user-study protocol.

## Checkpoint 2 — bounded experiment and concrete claim limits

G5-OBS-01 executed successfully with Python 3.12.16 after preserving an initial preregistration arithmetic error (10 trajectories, not 20; declared state domain unchanged). The frozen config, correction record, code, execution log, full 120 traces and results are saved. Two matching locally fresh observations admitted 73 abstract cases, 48 with insufficient current quote cash; a current-at-second-read comparator admitted 14, 7 insufficient after subsequent activity; an ideal venue-side version/CAS comparator admitted 14, none insufficient; no-new-authority admitted zero. These finite case counts are not probabilities, venue measurements or proof of a TradingGYM bug. They establish the dependency on venue observation/effect semantics.

Further source findings:

- Browser smoke loads axe optionally and catches load errors; when present it scans 9 routes x EN/FA x light/dark, reports serious violations, and fails critical violations. CI installs axe explicitly on Linux, while Windows does not. This does not imply actual serious violations exist; it specifies the gate's ceiling. The current workflow does not explicitly upload browser-report.json/screenshots after browser smoke.
- Updater reads manifest text to populate expected hashes, later reopens it inside native signature verification, and copies it again when keeping bundle.sha256. Executable files are held under read leases. No equivalent single manifest-byte snapshot is apparent in the inspected code. This creates a conditional TOCTOU review question when source manifest paths can be modified concurrently; it has not been exercised on Windows and is not reported as an observed exploit.
- The update manifest authenticates fixed bundle membership/hashes when a key is pinned; before pinning it explicitly reports NO_PINNED_KEY. No release sequence/expiry field is present in that manifest format. Treat first trust enrollment, intended rollback and replay/freeze prevention separately.
- UI utilities preserve exact decimal strings, use BigInt for display rounding, isolate signed amounts and identifiers, provide ISO datetime metadata, and focus cancellation by default. These are strengths to preserve; comprehension, screen-reader use and exact-value access still require user-oriented evidence.

Next: final report, 9 recommendation cards/register, 16-axis ordinal priorities, study protocol and bounded experiment backlog.

## Completion checkpoint

Final report, nine complete recommendation records, human-study protocol and eight-item bounded backlog saved. Baseline/config hashes and register schema verified. All 120 retained traces match summary counts; successful model code hash matches the result. Original failed-run code reconstructed exactly from the retained correction and saved with matching prior digest. No further experiment or repository test was run.
