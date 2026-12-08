# Risk and treasury project reconciliation

## Evidence boundary

The independent baseline was frozen before repository, earlier-report or specialist inspection: SHA256 `b6dd3d2e5975a5b0e4811b58058e9081b586bc3066fedc8bc79ec50eb744a92f`, UTC `2026-12-08T17:37:42.889372+00:00`. Parent then released read-only Phase B.

| Evidence class | Exact scope | Finding |
|---|---|---|
| Original main | `/workspace/scratch/d0ff2123179f/Trade`, `3459570ee606ccaf9a794bd7588503891012242f` | Source inspected read-only; working tree clean at check |
| Separate repairs | `/workspace/scratch/d0ff2123179f/Trade-follow-through`, `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a` | Source inspected read-only; working tree clean; repair HEAD is not an ancestor of inspected main |
| Prior verification | `tradinggym-follow-through/17-accepted-verification.json` | Accepted local results inspected, not independently rerun |
| This assignment | `agents/08-risk` | Research, static source review and isolated synthetic arithmetic only |
| Installed host, account and external venue | None observed | **UNOBSERVED**; no inference from source policy or historical host notes |
| Financial authority | None conferred by this investigation | No permission, credential, custody, policy, account or deployment changes |

Twenty exact file paths, hashes and supported claims are retained in [project-source-manifest.json](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-source-manifest.json). References RISK-P01–P20 below resolve there. These are bounded observations, not an exhaustive audit.

## Existing controls to preserve

**Exact accounting and scope (P01, P02, P07, P08).** Main has typed asset scales, integer postings, per-commodity balance invariants and explicit classes for available, reserved, unsettled, in-transit and suspense assets and principal/interest/deficit liabilities. Its writable financial environments are backtest, paper, shadow and digital twin. The source does not silently turn these simulated accounts into live custody. Account valuation preserves a separate liability side, missing marks and unresolved evidence. This should remain authoritative for balances. A predictive or language model must not replace it.

The field named executable value is a bid/ask-based account estimate. The source does not by itself prove available size, settlement speed, withdrawal permission or a complete exit. Its positive-price mark constraint is not a universal model for every instrument that can have negative prices or contingent liabilities. Specialised lifecycle/valuation representations are needed for broader markets. A material benefit of the current code is that unresolved suspense removes executable/stress assurance rather than fabricating a settled result.

**Reservations and leases (P05).** Leases identify strategy/pool/asset/quanta/expiry, with revoke-to-drain-only transitions and refusal to release while linked orders remain unsettled. That is a useful foundation for conserving committed capital. The allocator ranks exact regularised expected net wealth per capital-hour within ranks; this is not yet a general household/institutional dated-obligation optimiser. Lease expiration does not settle a venue order, release a lien or repay borrowing.

**Independent risk envelope (P06).** The main module bounds independent partial fills with exact affine/ratio calculations and explicitly named stress multipliers. It supports monotone reduction of existing breaches while preserving custody constraints. The guarantee depends on its state coordinates, positive denominator assumptions, independent fill box and specified shocks. It is not a nonlinear option, margin feedback, orderbook liquidity or settlement-time engine. Seven named shock labels are not seven empirically calibrated distributions or a complete risk taxonomy.

**Reconciliation structure (P07, P08).** Signed resolutions bind observation evidence and prior journal transactions, and persistence checks clocks and suspense/hold balances. This is useful simulated-account infrastructure. The verifier can accept an optional trusted key and the persistence layer passes that parameter; reading these functions alone does not establish who provisions a trusted key, authenticates the operator or adjudicates a real account break. Full call-path/host authority remains outside this scoped review. We do not label the optional parameter a funded bypass.

**Proposal and lot identities (P18, P19).** Main contains `ThesisForecast`, `TargetExposure`, provenance hashes and thesis-attributed lot projections. These are narrower than a documentary investment thesis, jurisdictional rights registry or operational custody permission. Lot transfers preserve physical units and basis; that invariant should survive any future research extension.

## Important separate, unmerged repairs

| Topic | Main observation | Separate repair observation | Remaining requirement |
|---|---|---|---|
| Treasury mark/concentration quality (P03/P04) | Bare marks/defaults and nonpositive-NAV behaviour can represent unavailable issuer utilisation as zero/empty breach information | Canonical dated valuation, missing/stale/numeraire/NAV consistency checks and unavailable utilisation state | Review/integrate through project process; establish source clocks and actual scope, rather than infer actual issuer headroom |
| Treasury plan budget (P03/P04) | Multiple suggestions can reuse a source surplus because the original selection does not decrement shared budget | Remaining-budget bookkeeping, fees, multiple source allocation and unfunded shortfalls | Suggestions explicitly remain unreserved; atomic commitment and settlement/route evidence must exist separately |
| Transfer restrictions (P03/P04) | Status modelling exists; withdrawal-halted cash can still be locally available | Stricter status combination, source/destination blocking and posting guard | Distinguish local trading availability from ability to transfer or redeem; route-specific restrictions cannot be one venue boolean |
| NAV units (P09/P10) | Multiplies USD token value by a basis documented as USD per USDT | Divides by that basis, with positive finite Decimal and aware-time checks | Independent dimensional check supports repair; live feed correctness and exact current deployment are not established |
| Carry/exit survival (P16/P17) | Original output combines a marked maintenance ratio and status | Separates mark-based survival from complete executable exit with zero residual debt | Execution completeness requires actual quantity/fill/settlement/debt evidence; neither a field name nor mark proves it |

The three NAV review inputs (basis 0.8, 1.0, 1.2) give dimensional values 125, 100, 83⅓ for a 100 USD token. Main gives 80, 100, 120; the unmerged repair matches the dimensional values. [Independent arithmetic record](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/cross-review/arithmetic-review.json). No project code was imported for this check.

The prior accepted verification records 3,098 passed/29 skipped default tests and 3,116 passed/11 skipped kernel-enabled tests, plus 35 subtests in each mode and local coverage/lint gates. Those are historical accepted results for the separate repair head. They are not this assignment’s rerun, not merged-main evidence, and not a native-host/real-browser/remote-CI operational certificate. P20 preserves the precise evidence and unresolved gates.

## Authority and shutdown interpretation

P11 explicitly calls its admission result advice and always withholds funded authority. P12 calls its role table a permission floor rather than an authenticated capability. P13 sets `MARGIN_AUTHORITY_ENABLED = false`; its typed debt/watchdog calculations and a field labelled a 99.9th-percentile shock do not establish calibrated tails, a certified margin path or actual borrow permission. These source facts should be preserved.

P15 documents a source-level **DISARMED, uncertified** posture and historical work. Historical host observations do not make current installed-host state observed. This report therefore uses two independent fields: source policy DISARMED/uncertified; installed host UNOBSERVED.

P14’s STOP wire supports status and restrictive modes. It does not issue arbitrary orders, cancel or flatten, and its acknowledgement proves a mode change rather than canceled remote orders or completed exits. HALT also stops automatic protective exits. After a stop, independent operations must still enumerate working/unknown orders, fills in flight, inventory, loans, margin calls, transfers, settlement and custody recovery. Research self-healing cannot safely infer that all obligations disappeared.

## Proposal boundary after reconciliation

Build around the existing exact accounting, reservations, constrained proposals and risk checks. The new proposal is a dated, location/currency-specific liquidity and liability layer with a claim/dependency registry, finite exit routes, durable reservation/settlement links and incident ownership. It should consume the existing ledger and specialist forecasts while remaining independent of the model that proposes trades. A broader instrument model must represent legal/economic payoff and lifecycle mechanics before it claims all-market risk coverage.

No existing source was modified. No owner policy was changed. No actual product eligibility, account authority, accessible wealth, host certification or profitable trading was established.
