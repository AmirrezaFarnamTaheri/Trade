# TradingGYM external quantitative research — recovery journal and report

Status: COMPLETE REVIEWABLE G1 CHECKPOINT; 2026-12-08. Scope narrowed by root to portfolio mathematics, statistics/econometrics and scientific validation, with broad economic/data boundaries. Detailed microstructure/economics, ML and reinforcement learning belong to subsequent dedicated tracks.

**Main substantive report:** `03-quant-findings.md`. **Action-ready recommendations:** `03-quant-recommendations.md` and `.json` (10 recommendations, all 17 required fields and 16 ordinal dimensions, hard gates separate). **Sources:** `03-quant-sources.json` (25 entries). **Experiments:** `03-quant-experiments.py`, configuration, metadata and CSV files listed in the main report. This file retains the incremental recovery record; initial planned steps below are historical, not outstanding work.

The independent target capability model is frozen in `03-quant-independent-baseline.md` before implementation inspection. Repository reconciliation, verified primary-source notes, numerical experiments, limitations, negative results, recommendations and next steps will be appended incrementally. Sources are tracked in `03-quant-sources.json`; no claim in this initial checkpoint is a completed source verification.

## Recovery log

- Read full external mandate. Created independent baseline and this recovery report before reading repository or audit. Planned independent experiments E1 covariance/turnover, E2 sequential testing/calibration shift, E3 depth/capacity.
- Baseline frozen SHA-256 `7f48a09683ce1e37c8448274c525ec784d52ae978da9c0ce938a00d379a058ce`. Read dedicated RL brief only for ownership boundaries. Root expanded reviewer coverage; this track prioritizes portfolio/optimization, statistics/econometrics and scientific validation. Later reviewers deepen microstructure/economics and ML. E3 is secondary to avoid duplicate work.

## Initial planned steps (superseded by completed report and explicit limitations)

1. Freeze independent baseline hash and notify root.
2. Discover academic plugins and search foundational plus critical/current primary literature.
3. Inspect only relevant repository paths at pinned SHA and map code to independent requirements.
4. Run independent seeded numerical experiments, preserving code/configuration/results.
5. Complete evidence-qualified opportunity and recommendation register, data-value ranking and learning map.

## Research checkpoint 1 — first sources and implementation reconciliation

- Confirmed repository HEAD equals pinned `3459570ee606ccaf9a794bd7588503891012242f`. Read README, statistical_inference.py, temporal_validation.py and experiment_registry.py. Relevant implementation already includes paired stationary-bootstrap uplift, Hansen SPA, combinatorial purged selection diagnostics, bounded betting e-process, an append-only experiment registry, chronological diagnostics, HRP and covariance shrinkage. Thus the defensible outside-in gap is assumption verification, comparative validity and unification, not absence of named methods.
- Source discovery used alphaXiv and primary web search. Consensus request failed due exhausted included usage and will not be retried. Two external PDFs failed via alphaXiv; primary web retrieval is the fallback. Raw outputs are preserved in 03-quant-batch01/02/03 files; discovered papers are not automatically accepted evidence.
- FIN013 primary theorem pages substantiate the distinction between optional-stopping validity and model/null assumptions. FIN017 is a 2025 preprint with a useful contrary result: IID-resampling bias can be tolerable in its limited model; this does not justify shuffled deployment validation or treat reused data as independent evidence.
- E3 depth/capacity delegated to subsequent microstructure reviewer by root; E1/E2 remain this track's independent experiments. No main repository modifications or market-data credential access.

## Research checkpoint 2 — completed controlled experiments, assumptions under review

- E1/E2 code, configuration, library versions, raw per-seed observations and aggregated CSV results saved. Completed in approximately 28 seconds. E1 uses 288 simulated paths (24 seeds × 3 covariance processes × 2 dimensions × 2 estimation windows), seven rules, four cost levels and a non-implementable true-covariance reference. E2 includes 20,000 null paths per serial-correlation setting; bounded predictable betting; 100 shifted calibration streams.
- Read convex_optimizer.py objective and ADMM update/projection, hrp.py, async_covariance.py, signal_gatekeeper.py, evidence.py journal adapter and select_leverage_and_collateral in forward_signals.py. Source-defined conformal sizing uses quantiles of recent **predictions**, not observed residual coverage; this is a score-ranking heuristic until a predictive-set calibration definition and measured coverage exist.
- Independent code observation: simulate_joint_gate_power computes two marginal pass rates and compares each to 0.8, rather than counting simultaneous passes. Even two 80% marginal pass rates imply only a 60% lower bound on intersection in general; a true joint power assertion needs the joint event.
- The bounded betting core states a conditional-mean null and checks a return floor; its journal adapter uses a default 50% floor without proving it from the economic exposure. A retrospectively observed floor does not establish a future pathwise bound, and positive conditional predictability is not identical to positive unconditional mean or benchmark-relative alpha.
- Retrieval integrity: an attempted remembered arXiv identifier for PBO returned an unrelated coding-theory paper. It was rejected immediately, retained only as a raw failed-search record, and is being corrected by title search. No finding relies on that document.
- Source recovery complete: correct PBO author PDF obtained; Ledoit-Wolf author-university PDF accessible; DSR selected primary pages confirm that dispersion of trial Sharpe estimates and effective independent trial count are substantive inputs. Current simplified DSR helper hard-codes an n-dependent null scale instead of receiving trial dispersion.
- Source register expanded to 24 active entries with primary/abstract/preprint distinctions. FIN018 (2026 SPO+ study) supplies recent contrary evidence on decision-focused learning: large decision scores and turnover need stabilization; evidence is limited to its settings and not a universal rejection. The reviewed PDF's template conference header is not treated as publication evidence.

## Completed checkpoint and handoff

- Main report covers capability/gap mapping, portfolio/statistical method families, selected literature and contrary evidence, three experiment mechanisms, eight falsifiable hypotheses, data-value ranking, educational map, adoption/integration choices, rejected lessons, phases and unanswered questions.
- 10 detailed recommendations carry the mandate's 17 fields and 16 ordinal scores; scores are not summed and hard gates cannot be compensated by financial upside.
- Source register finalized with FIN025 stationary bootstrap. No contemporary empirical profitability claim is made. Abstract-only and preprint sources stay marked.
- Scoped src/test search qualifies the joint-power finding as a test-called helper, not a demonstrated promotion control. Champion-v2 paper sizing calls the score-quantile function. Existing paper/diagnostic-only/funded-false boundaries are preserved in recommendations.
- Root is independently rerunning the synthetic code in an isolated copy. Raw downloaded paper text is excluded from delivery; source notes are original concise paraphrases.
- Residual owner questions: economic return-floor proof and missingness selection; trial-family completeness; local costs/issuer/FX/stress data; existing numerical solver test coverage; actual data licensing; product demand. These are handed off rather than assumed resolved.
