# G6 independent strategic baseline — frozen before repository and peer reading

Date: 2026-12-08. Basis: both original research briefs, first-principles reasoning, and task constraints only. No repository implementation, previous audit, peer report, or root synthesis has been read. These are hypotheses and desired capabilities, not findings about TradingGYM.

## The underlying problem

A person with a financial decision to make must allocate limited capital, attention, time, data expenditure, and research effort under partial information. A system is useful only if it improves a consequential decision or reduces the resources needed to reach the same decision. More strategies, experiments, reports, models, or safeguards do not establish this improvement. Trading is one possible decision class; procurement of evidence, refusal to act, selection of tools, and termination of research are equally real decisions.

The first product question is therefore: **whose repeated decision changes, how often, and by how much?** Without an observed workflow, a research platform is an instrument awaiting a problem. The owner can still justify it as learning or research infrastructure, but that is a different objective from profitable trading or a commercial product.

## Target capability model

1. **A declared decision and comparator.** Each workflow has a user, action set, decision deadline, consequences, baseline process, and exclusion criteria. A spreadsheet, existing framework, human checklist, or doing nothing can be the best comparator.
2. **Traceable evidence about feasible actions.** The system represents what was knowable at decision time, instrument and currency meaning, observation gaps, uncertain costs, and legal/data-use dependencies. A number should not silently turn into a permission or a capability claim.
3. **Proportionate economics.** It measures full workflow cost, including operator attention, data maintenance, implementation, review, incident handling, and lost alternatives. Sunk code does not make future maintenance free. Scientific and educational value can be explicit noncommercial objectives; they should not be disguised as financial returns.
4. **Calibrated decision support.** The output communicates alternatives, uncertainty, reasons to abstain, what evidence would change the choice, and expiry conditions. It makes consequential mistakes harder to make and routine work faster to complete. Operators must be able to correctly interpret it without reading the whole architecture.
5. **Replaceable execution and modeling machinery.** Commodity optimizers, experiment tracking, backtesting, storage, and visualization are bought or adopted unless a measured mismatch justifies bespoke code. Custom ownership concentrates on semantics or workflows that external tools cannot adequately express.
6. **Independent authority and accounting.** Prediction quality, simulation success, or user enthusiasm cannot grant execution authority. Safety-critical constraints cannot be traded against product upside in a weighted score. External adoption must preserve this boundary.
7. **An experiment portfolio with expiry.** Research directions receive bounded budgets, explicit accept/reject/continue criteria, and alternative uses of the same resources. Failed ideas are preserved as results and then stopped. Successful experiments must be followed by prospective or independent evidence appropriate to the claim.
8. **A minimum valuable artifact.** Before a platform, produce one decision packet, conformance case, comparative benchmark, or replay that an intended user can actually use. Measure whether it changes their decision, catches an error, or saves work. A dashboard alone is not evidence of demand.
9. **Operationally viable maintenance.** The system has a documented owner and affordable refresh burden. Coverage that cannot be kept current must visibly expire. Increasing market, venue, or model breadth increases semantic obligations, not merely feature count.
10. **Capability and claim separation.** Implemented, tested, empirically validated, user-valuable, commercially viable, and funded-operational are different states. Evidence in one state cannot be silently promoted to the next.

## Competing futures to compare without favoritism

- **Local personal decision support:** answer a narrow recurring question for the owner, use manual review, minimize fixed costs.
- **Scientific workbench:** make comparable, reproducible, cost-aware experiments and negative findings easier; value is methodological reliability and research productivity.
- **Venue/data/conformance instrument:** detect semantic disagreement, data discontinuities, unit errors, or unsupported capabilities across connectors and simulators; value is avoided integration mistakes and faster verification.
- **Execution-focused platform:** optimize a known execution workload with realistic observable outcomes and independently enforced constraints; requires the strongest venue, data, and operational evidence.
- **Broad financial intelligence:** connect instruments, issuers, currencies, constraints, and scenarios to improve cross-domain decisions; highly attractive on paper but exposed to semantic breadth and unclear ownership.
- **External-tool adoption with a thin local layer:** retain only genuinely differentiating semantics, validation, or workflow components and integrate established tools.
- **No further platform build:** use existing tools or manual workflows, archive the research and tests, and preserve the option to resume only when an unmet decision is demonstrated.

These are not a maturity ladder. A venue test instrument might never need a portfolio engine. A scientifically excellent platform may be a poor commercial product. A successful local tool may rationally remain local.

## Strategic hypotheses to falsify

H1. A narrow, interpretable decision packet will reduce avoidable errors or decision time more than a broad feature dashboard. Test in counterbalanced tasks against the user's current process; include wrong-but-confident recommendations and uncertainty comprehension.

H2. A small corpus of reproducible venue and accounting conformance cases will be more useful to at least one external maintainer or researcher than another backtesting environment. Test whether users can reproduce and fix a real discrepancy, and whether they return for a second case. Downloads or compliments are insufficient.

H3. Additional data is worthwhile only where it can change an action or materially bound a decision-relevant uncertainty. A data stream with high predictive information may still have near-zero decision value. Test data deletion and purchase counterfactuals, including its operating cost and rights constraints.

H4. A conservative research scheduler based on explicit uncertainty and stopping rules can improve evidence per hour before any RL scheduler is justified. Baselines include fixed schedules, expert allocation, and simple expected-value-of-information calculations; leakage from choosing tasks and evaluating them on the same record must be excluded.

H5. A thin integration layer around an external system can outperform bespoke expansion in total lifecycle effort while preserving essential financial semantics. This is not assumed: a single unrepresentable semantic invariant may defeat the integration.

H6. A workbench becomes differentiated through trustworthy comparative claims or unique decision coverage, not merely by collecting provenance. Provenance without a changed or accelerated decision is paperwork. Test that users independently reach correct conclusions from the artifact.

H7. The most promising ambitious direction may be a laboratory for **decision robustness under imperfect evidence**, including financial and research decisions, rather than a universal trading agent. Prior-art review is required; this is a possible adaptation, not a novelty claim.

H8. Stopping several model or infrastructure directions may increase project value more than adding capabilities. Precommit an owner-time budget and compare the best alternative use of that budget, including abandoning platform work.

## Resource and evidence rules

All resource numbers will be scenarios, not measurements of current capacity or willingness to pay. No TAM, customer interview, profitability, market capacity, regulatory eligibility, or data license will be invented. User validation tasks require future explicit recruitment/contact authorization. Public evidence can establish feasibility and prior art, not demand for this specific project.

No recommendation passes by compensating unacceptable authority, legal/data-use, scientific-validity, or financial-correctness risk with high upside. Ordinal scores describe trade-offs after hard exclusions; they do not form a weighted sum. A recommendation may be worth one bounded experiment without warranting product adoption.

## Independence boundary

Freeze this file and record its SHA256 before reading the repository or other reviewers. Later disagreements and revisions belong in 08-strategy-research.md, never in this baseline. The baseline intentionally names plausible winners and losers, so implementation evidence can reverse its preferences rather than merely decorate them.
