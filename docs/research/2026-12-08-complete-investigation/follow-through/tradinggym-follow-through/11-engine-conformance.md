# Bounded engine conformance experiment — X11/R22

Status: COMPLETE — NEGATIVE ADOPTION RESULT. Owner: /root/desk_remediation.

Initial plan, retained for provenance: select a pinned NautilusTrader component after official-source and dependency review, then freeze trace/oracle/criteria before execution. The completed experiment remained isolated from production code and dependencies.

Scope includes synthetic spot next-event timing, commission, partial fill and cancellation/restart behavior where supported. Unsupported cases and semantic mismatches are results, not reasons to alter the frozen expectation.

## Freeze checkpoint

NautilusTrader 1.221.0 was installed in a dedicated Python 3.11 environment. Published release metadata declares Python >=3.11,<3.14 and LGPL-3.0-or-later; pinned installed metadata/license and source hashes are retained. The selected component is BacktestEngine/SimulatedExchange with recorded L2 books, built-in MakerTakerFeeModel and explicit latency. The current native component is SharedMarketReceipt -> market_order -> CashBook.

Six trace cases and a separate Decimal oracle are frozen in trace.json/oracle.py/expected.json. freeze.json binds those bytes before either engine is executed. Cases cover next-receipt timing, received-asset fees, partial IOC, cancellation before crossing, streaming continuation, and the difference between reset and durable recovery. Native asynchronous limit cancellation and durable recovery are not supplied by the selected atomic receipt component; unsupported behavior will be recorded explicitly.

The built-in external fee model source charges quote-currency fees for non-inverse instruments, while the native model charges the received asset. This is a pre-observation source finding; no fee override will be used to hide it. Current online docs describe newer controls absent from the pinned 1.221 API, so installed pinned source/docstrings govern this experiment.

## Final result

**DO_NOT_ADOPT_UNMODIFIED**, scoped to NautilusTrader1.221.0/L2_MBP/built-in fee model/queued messages and the exact six-case frozen trace. Full analysis is `11-engine-conformance/REPORT.md`; authoritative structured results are `comparison.json`. Gross immediate execution matches in the small shared cases, but fee asset/accounting differs. The exact cancellation trace fills before its queued cancellation is processed; no general claim about all Nautilus cancellation behavior is made. Native asynchronous resting cancellation is unsupported at the selected atomic boundary. Streaming continuation matches uninterrupted results, while reset is not durable recovery.

Twenty-four authoritative isolated processes completed, and twelve repeated receipts match exactly except measured runtime. Trace/oracle hashes are unchanged. During source churn, the frozen native sim.py was reconstructed exactly, verified against the pre-execution SHA-256 and used for a complete rerun; twelve earlier-versus-authoritative receipts are unchanged except runtime. Both batches and initial adapter failures remain recorded. Artifact scripts pass Ruff. No production dependency or source adoption, broker/account connection, network market data or funded action occurred.

The experiment directory includes deterministic code, frozen trace/oracle, pinned dependencies/license/source hashes, raw outcomes, source-recovery proof, timing and a reproduction guide. The disposable venv is excluded from delivery manifests. The result completes the bounded comparison task even though adoption criteria fail.
