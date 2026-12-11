# RL2 integration handoff

Date: 2026-12-08. Full review: `09-rl-independent-research.md` (~6,650 words). Seven complete recommendations: `09-rl-independent-recommendations.json` (17 evaluation fields and 16 distinct ordinal axes each, no aggregate). Six targeted primary sources and ten project code evidence entries, with separate source/empirical confidence.

## Findings to carry into synthesis

1. **RL1's key moderate-cost controller result survives exact horizon matching and independent uniform behavior.** At c=0.12,p=0.90,H=5000, original Q exact expected score 0.01302474, uniform-stream Q 0.00908165, matched fitted finite DP≈0.01597219, flat/myopic 0. The long-horizon objective correction itself is only≈0.00001539 per step; H=20 correction≈0.00385. Do not rank all Q learning: original fixed Q still optimizes gamma 0.95 and lacks remaining-time state.
2. **Retain the negative model-error result.** At c=0.30,p=0.90,H=5000, fitted finite DP≈−0.00003995/step, while exact oracle/flat/discounted fitted control=0. Tiny estimated stationary drift induces trading in 31/32 fitted models at long horizon. Objective correctness does not replace model uncertainty.
3. **Simple adaptation can work and still be costly.** Registered shift: detector+fixed control 0.00762366 versus frozen Q −0.01673159 and fixed control −0.02548540. Stationary scenario: detector loses 0.00167456/step versus fixed;9/32 false alarms. Known alternative is favorable information; median post-change detection delay 19.5 steps excludes 2 pre-change false alarms. No universal safe-flat claim.
4. **Probability correction is precise, not absolute.** Raw-proposal IS is valid for the fixed policy+shield composite when its likelihood ratio is attached to the sampled raw proposal. Admitted-action IS uses pushforward mass; a mixed admitted label/raw denominator is biased. Exact target 1.8; both valid estimators 1.8; wrong estimator 2.5, wrong normalized value 50/27. Pushforward variance 3.24 versus raw 3.89333 under admitted-action sufficiency. Hidden/proposal-dependent effects require richer state/intervention.
5. **Support and structural replay are separate.** Two identical flat-only logs leave target values±1 unresolved and ESS null; explicit price-taking replay on 100→102→101 with positions+1,−1 and fee 0.1 gives net 2.6 without a behavior propensity. Additional impact assumptions can reverse the result. These are isolated additive-unit examples, not current project permission for shorts.
6. **Actual queue implementation:**16 active queued+running jobs, two workers, FIFO; static API/startup path exists. No actual workload trace proves contention or scientific utility. Instrument and compare simple scheduling before a bandit; no synthetic contention benchmark was manufactured to justify it.
7. **Reachability precision:** combiner/MetaAllocator are implemented research candidates; scoped production-source search found no caller of MetaAllocator beyond declaration/import/export. Adaptive TWAP has a handler and CLI action; catalog says no browser form. Native admission has a static vault→admission→effect path, but no runtime/security/safety proof was attempted.

## Experimental integrity

- Baseline frozen before code/peer review: SHA256 `e 1ea 401ba 8f 74c 778671531783aee 89551ee 13235ad 9ebb 05700e 77ba 3d 66a 55`.
- Frozen config SHA256 `7f 10379447b 55f 2ad 057b 2fe 3cc 506306b 9fa 91b 92e 7bb 9c 7fc 37f 5500a 7a 8f 9`.
- Frozen experiment code SHA256 `a 6462425698586754b 20d 8a 610ea 17281231adad 5fef 8731aa 4801cf 54d 1cb 69`.
- RL1 input SHA256 `1649535e 6d 802292199a 80dbc 17c 56c 032f 88bffbf 4a 6bbd 980ea 89eb 5aff 5d 7`.
- E1:32 independent uniform datasets,1.28 million unique transitions,64 Q fits/2.56 million Q updates,384 exact seed-cells×12 policies; detector 64 sampled episodes×4 policies. No failures or retuning.
- E2 exact rational arithmetic; raw population/log fixtures preserved.
- Root isolated rerun: substantive results equal excluding runtime; all 162 raw files byte-identical and all NPZ arrays identical (`10-root-rl2-reproduction.json`).
- Exact-E1 intervals only cover fitting-seed variability conditional on the DGP; detector intervals also cover simulated path variability. No market-regime or simultaneous familywise confidence claim.
- Root noticed an unused alarm-label boundary: an alarm exactly after step 2000 would still be pre-change, but code would label it post-change. Actual saved data has no such alarm. Report preserves and discloses this caveat; no changed result or retuning.

## Recommendations and coverage

RL2-P01 executable horizon/terminal contract; P02 evidence routes and shield-aware logs; P03 uncertainty/detector baselines; P04 queue measurement before learning; P05 bounded structural allocation/control/residual experiment; P06 ambitious belief-state fixed-parent execution after fidelity; P07 preserved authority/obligations and adaptive trial governance. Four explicit hybrid hypotheses and falsifiers are in the report. RL1 owns the broad complete taxonomy/framework review; RL2 independently refines claims, adds exact evidence, and maps actual paths. Root owns overall 13+16 deliverable coverage and final 27 answers.

## Primary citation leads for root to open before citing

- Time-horizon distinction: <https://proceedings.mlr.press/v80/pardo18a.html> (`turn612431079view1`).
- OPE: <https://proceedings.mlr.press/v48/jiang16.html> (`turn612431079search0`).
- Resource-coupled bandits: <https://arxiv.org/abs/1305.2545> (`turn612431079academia8`).
- MPC and model limitations: <https://arxiv.org/abs/1705.00109> (`turn612431079academia6`).
- Practical nonstationarity critique: <https://proceedings.mlr.press/v258/gerogiannis25a.html> (`turn612431079view0`). Selected preprint theorem text was read; do not broaden its MASTER-specific conclusion to all RL.
- Conditional shield guarantees: <https://arxiv.org/abs/1708.08611> (`turn612431079academia7`).

Read depths, publication/preprint dates, limits, conflicts and replication status are in the source register. Raw third-party extracts `09-rl-independent-reading-*.json` are reading scratch and must be excluded from redistribution. Preserve all own raw experiment artifacts and the original RL1 result input required by the script. Root handles durable saving.
