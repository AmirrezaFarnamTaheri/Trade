# Canonical PAPER treasury operations

The continuation implements explicit reserve replacement/release, liability payment initiation and acknowledgment, and separate outbound USDT transfer legs on the existing canonical FinancialStore. It adds current treasury state and fresh action access constraints while preserving immutable opening declarations and existing account history.

## Source and integration

Baseline: `f3f5fefdf7c093f0b9199f065af21ec8450255c4`.

| Increment | Commit | Result |
| --- | --- | --- |
| Current treasury state | `2139854` | Versioned current contract, legacy fallback, public verified owner/mandate/treasury fields and current-reserve integration. |
| Exact cash legs | `78a08af` | Pure reserve/payment/transfer transitions and integer-oracle contract tests. |
| Native action service | `9aefb61` | Frozen action registration, private canonical replay and atomic snapshot/result promotion. |
| Lineage and recovery | `3895651` | Reconstruct changed state from its registered action; crash, lost-return, concurrency and recovery witnesses. |
| Access constraints | `4fa101f` | Explicit action facts constrain later admission; legacy transition semantics remain readable. |
| Independent corrections | `561ce6d` | Scope binding, monotonic access observations, no-op lineage verification and predecessor publication/consumption chronology. |

The full request contract, allowed operations and examples are in [contract.md](contract.md). Root owns public command wiring and workspace integration. The account response exposes `owner_id`, `mandate_id`, `treasury` and `pending_treasury_movements` from verified canonical state.

## Financial behavior

The current reserve equals declared buffer plus outstanding liabilities, less principal already allocated to in-transit payment legs. Payment initiation moves exact liability principal from reserve to its dedicated `ASSET_IN_TRANSIT` entry and charges any fee to available cash. It does not mark the liability paid. A `SETTLED` acknowledgment removes that principal as external-flow equity and decreases the corresponding declared liability. A `RETURNED` acknowledgment restores its reserve. Both stages preserve the original initiation fee; no implicit refund is invented.

Outbound transfer initiation uses available USDT only. It cannot consume the treasury reserve or discharge a liability. A later explicit acknowledgment settles that outbound leg or returns principal to available cash. No destination account is silently credited. Pending legs cannot fund another transfer or reserve increase, and pending-payment liability terms cannot be replaced.

Each state retains exact financial snapshot ancestry, report/state hashes and the action predecessor. New action preparation verifies owner, mandate, account, expected revision, source/runtime identity, freshness and available cash before durable registration. A private-replay interruption leaves the authoritative account unchanged. Snapshot and report promotion commit together. Lost successful-return recovery retrieves the committed receipt instead of repeating effects. A distinct new operation cannot overtake an unfinished registered decision or treasury action.

Pending movements block new trading before decision registration, leaving acknowledgment recovery available. Explicit `FROZEN`, `UNCONFIRMED_DEPOSIT` or expired action access also blocks new trading. Fresh access observations must not move observation/knowledge clocks backward; conflicting facts at the same vintage are refused. Acknowledgment can still drain cash while preserving a newer access restriction. Identical old facts cannot extend their original validity. Read-only reassessment remains observational and uses the current reserve without mutating admission.

All new persistent decisions now require a cutoff at or after their predecessor's actual publication and native consumption, as well as its financial/decision clock. Exact historical retries retain their original semantics. Synthetic tests explicitly align registry and service clocks; actual-clock example tests acquire a genuinely new synthetic observation after initialization rather than retimestamping an earlier source.

## Verification and corrections

The initial current-state slice passed 71 focused account/recovery/treasury/bridge tests. The frozen pre-review source `4fa101f` then passed **114 focused tests in 89.96 seconds**, full Ruff and the unchanged complexity ratchet; complete logs and hash receipt are retained under `pre-review-*`. These checks did not replace independent review.

Independent review found three classes of defects: three foreign-scope lineage witnesses; an older active observation that could overwrite a later known freeze; and a decision cutoff that could predate a no-op treasury action's actual consumption/publication. The exact failures are preserved by the independent reviewer in the sibling `treasury-independent-review` evidence directory. Corrections also validate no-op treasury-action parents instead of skipping their registration checks.

The corrective source passed **22 cases in 27.12 seconds**, comprising all 15 independent witnesses and seven author access cases, plus full Ruff and the unchanged complexity ratchet. An earlier corrective selection passed 54 cases in 56.51 seconds; counts overlap and are not added as distinct coverage. The independent reviewer performs the final rerun on the committed corrective source. Root runs the full combined application suite and hosted validation.

Two author invocation/setup errors were resolved without changing production gates: the root interpreter target was initially absent and was restored centrally with the pinned lock; a redundant test omitted `PYTHONPATH` and collected the wrong checkout; one newly authored forged-state fixture passed a datetime instead of the API's required ISO string and was corrected. Neither was reported as a successful runtime test. No test threshold, financial guard, quote precision, account bound or freshness maximum was relaxed.

## Scope

These are canonical PAPER effects with explicit unverified owner/account/access/obligation/acknowledgment declarations. There is no venue API call, real payment, custody evidence or funded authority. The remaining cross-account destination side, cross-currency FX, partial settlement/loss recovery, real transport saga and broader product accounting require their separate explicit contracts; they are not represented by the completed outbound USDT leg.
