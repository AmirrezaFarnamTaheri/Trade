# Canonical PAPER accounts and supervision

Current implementation guide, reconciled **11 December 2026**. This is the entry point for the recurring account workflow. The [completion record](research/2026-12-10-review-completion/README.md) identifies reviewed source, tests, limitations and remaining work. Earlier [continuation reports](research/README.md) retain their original evidence and dates.

The workflow carries cash, holdings, FIFO basis, reserves, unresolved orders and declared strategy intent between invocations. Financial effects use the existing native `FinancialStore`, capital leases and OMS. A recurring controller can obtain new permitted local market observations and continue the same account. Source implementation and synthetic verification do not establish profitable trading, current host uptime or permission to trade funded accounts. [PRODUCT.md](../PRODUCT.md) and the protected checkpoint remain authoritative.

## One owner for each responsibility

| Responsibility | Current owner | Contract |
| --- | --- | --- |
| Public PAPER commands | [`commands/paper_accounts.py`](../gym-core/src/gym/commands/paper_accounts.py) | One parser and dispatcher for account, controller, treasury, order, history, transfer, horizon and notification operations |
| Canonical balances and orders | [`services/persistent_paper.py`](../gym-core/src/gym/services/persistent_paper.py), [`services/paper_order_actions.py`](../gym-core/src/gym/services/paper_order_actions.py) | Expected revisions, immutable requests, native financial events and exact historical retry |
| Instrument terms | [`domain/paper_instruments.py`](../gym-core/src/gym/domain/paper_instruments.py) | Versioned, explicit PAPER spot precision, fees and validity; legacy contracts remain readable |
| Recurring control | [`services/paper_controller.py`](../gym-core/src/gym/services/paper_controller.py), [`services/paper_controller_source.py`](../gym-core/src/gym/services/paper_controller_source.py) | Bounded cycles, immutable intent, fresh input, rolling limits and recoverable operation identities |
| Local market producer | [`services/paper_market_producer.py`](../gym-core/src/gym/services/paper_market_producer.py) | Pinned source databases and receipt clocks, closed bars, permitted uses and immutable publication |
| History and pages | [`services/paper_history_storage.py`](../gym-core/src/gym/services/paper_history_storage.py), [`services/paper_snapshot_pages.py`](../gym-core/src/gym/services/paper_snapshot_pages.py) | Explicit account migration, page integrity and same-transaction publication |
| Treasury and paired transfers | [`services/paper_treasury_actions.py`](../gym-core/src/gym/services/paper_treasury_actions.py), [`services/paper_account_transfers.py`](../gym-core/src/gym/services/paper_account_transfers.py) | Protected cash, explicit movement state and once-only terminal effects |
| Evidence and horizon reviews | [`services/portfolio_evidence_review.py`](../gym-core/src/gym/services/portfolio_evidence_review.py), [`services/portfolio_horizon_review.py`](../gym-core/src/gym/services/portfolio_horizon_review.py) | Account-bound observational reports; no implicit financial operation |
| Notification delivery | [`services/portfolio_notifications.py`](../gym-core/src/gym/services/portfolio_notifications.py) | Durable intent and explicit transport attempt; uncertain delivery requires reconciliation |
| Account workspace | [`services/paper_workspace.py`](../gym-core/src/gym/services/paper_workspace.py) | One verified read-only snapshot shared by CLI, API and English/Persian UI |

The [storage guide](../gym-core/docs/storage.md) distinguishes market schema 8, supported legacy market readers, experiment registry schema 1 and financial schema 4. The journal is shared by account supervision and research receipts; it does not replace the native financial ledger. [Maintenance and retention](maintenance-and-retention.md) describes compatibility and historical evidence rules.

## Public commands

Run these from `gym-core` after the locked environment is installed. Every `INPUT.json` is a strict, bounded local JSON object matching the named operation's schema. Identity and validity values must be chosen for the actual invocation. Dated examples reproduce their own historical tests and are not fresh operational requests.

```sh
uv sync --locked --group dev --group research --group verification
uv run --no-sync gymctl workbench paper-account-init ACCOUNT_ROOT OPENING.json
uv run --no-sync gymctl workbench paper-account ACCOUNT_ROOT ACCOUNT_ID
```

`ACCOUNT_ROOT` is an explicit existing or newly initialized account workspace. The optional `--store demo|live` chooses an isolated journal namespace; a `live` namespace does not turn PAPER accounting into funded venue execution. Roots for market data, evidence, controller input and local report delivery are explicit separate arguments.

| Command after `gymctl workbench` | Additional arguments | Purpose |
| --- | --- | --- |
| `paper-account-init ROOT INPUT` | `--store` | Create one declared opening; exact retry cannot recapitalize |
| `paper-account ROOT ACCOUNT_ID` | `--store` | Verify the current account and native financial snapshot |
| `paper-portfolio-assess ROOT INPUT` | Repeat `--peer-root PATH`, `--store` | Assess an explicit current portfolio and hypothetical spot order across local journals |
| `paper-account-decision ROOT INPUT` | `--evidence-root PATH`, `--store` | Execute one fresh canonical PAPER decision |
| `paper-account-bridge ROOT INPUT` | `--autonomous-root PATH`, `--evidence-root PATH`, `--store` | Turn a verified policy allocation into a new canonical proposal |
| `paper-order-action ROOT INPUT` | `--evidence-root PATH` for new admission, repeat `--peer-root PATH` for a portfolio guard, `--store` | Admit, observe, cancel, replace or settle a native PAPER order |
| `paper-treasury-reassess ROOT INPUT` | `--store` | Produce an observational liquidity and reserve assessment |
| `paper-financial-action ROOT INPUT` | `--store` | Execute or settle declared cash FX; register or renew a single-account spot risk mandate |
| `paper-treasury-action ROOT INPUT` | `--store` | Apply an explicit reserve or obligation movement lifecycle operation |
| `paper-account-transfer ROOT INPUT` | `--store` | Initiate or acknowledge a paired same-owner cash transfer |
| `paper-history-migrate ROOT INPUT` | `--store` | Enable page storage for a specific existing account |
| `paper-history-storage ROOT ACCOUNT_ID` | `--store` | Verify and measure legacy/paged history without rewriting it |
| `portfolio-evidence-review ROOT INPUT` | `--evidence-root PATH`, `--store` | Bind permitted evidence and materiality routing to verified holdings |
| `portfolio-horizon-review ROOT INPUT` | `--store` | Record a constrained, observational multi-horizon scenario |
| `portfolio-horizon-read ROOT RECORD_ID` | `--store` | Retrieve and verify the exact historical scenario |

`paper-account-bridge` carries policy-allocation provenance. It does not import historical strategy fills, fees or balances. `paper-account-decision` and order actions check explicit strategy/market intent and native financial admission separately.

### Recurring control and source production

The prepared `autonomous-runner` remains useful for frozen finite requests. Fresh recurring account control has separate owners and commands:

| Command | Required additional arguments |
| --- | --- |
| `paper-controller ROOT INPUT` | `--inbox-root PATH --evidence-root PATH --delivery-root PATH` |
| `paper-controller-native ROOT INPUT` | The preceding roots plus `--producer PRODUCER.json --market-root PATH`; optional `--max-source-attempts`, default 16 |
| `paper-controller-produce ROOT INPUT` | `--market-root PATH --evidence-root PATH --inbox-root PATH` |
| `paper-controller-publish INBOX_ROOT INPUT` | A valid immutable producer input |
| `paper-controller-read ROOT CONTROLLER_ID` | Optional `--store` |
| `paper-producer-read ROOT PRODUCER_ID` | Optional `--store` |

The native combined command obtains a new input when due, publishes it and executes the bounded controller against the same account. Freshness, source permissions, strategy intent, treasury access, pending operations and rolling risk remain admission conditions. Missing or expired input produces an explicit stop/abstention rather than reuse of an old market decision.

The source producer supports native Wallex/Nobitex observation stores with their recorded receipt/publication clocks. Source schema `/2` accepts explicitly pinned spot instrument contracts; the generated controller input is version `/3`, matching canonical decision `/2`. Versioned producers bind the account quote and exact stored native base/quote metadata. They do not infer a provider symbol mapping or convert between denominations. Legacy producer `/1` and input `/2` retain their prior BTC/ETH-USDT contract. Mixing these versions or changing an account's pinned fee/instrument terms fails before new account work is registered.

The local-envelope `paper-controller` also accepts `tradinggym-paper-controller/3`: the existing `/1` plan fields plus `risk_schedule`, an ordered array of 1–32 complete canonical portfolio-risk mandate bodies for the same PAPER account and its immutable quote policy. Each successor must name the previous policy in `supersedes` and start at or after its expiry. Recovery precedes enrollment, gaps pause, the exact policy must be valid at decision and consumption, and original validity clocks remain unchanged. A missing predecessor, expired financial instruction or external conflicting policy requires explicit resolution. Native-producer `/2` accepts the same explicit account quote binding. Managed-native `/4` combines the native producer seed with the same explicit schedule. The first source may advance from its seed only through verified account revisions caused by the plan’s exact risk publications. Previously registered source work is recovered before renewal; a stale source is not executed under a newer policy.

This is a finite, restartable invocation. Installing a recurring service, proving intended-host uptime and collecting sufficient prospective observations remain separate operational work. The earlier [controller and producer reports](research/2026-12-10-continuation-next/checkpoint.md) retain their exact synthetic evidence and failure witnesses.

## Instruments and money

Opening account `/2` and decision `/2` requests pin an explicit `instruments` list. Each contract declares the symbol, account tier, status, denomination epoch, validity and knowledge clocks, source reference, lot/tick/notional rules, fee and settlement limits. The supported settlement scope is `paper` spot with one immutable quote: USDT (6 decimals), USD (2), IRR (0) or TMN (0), quote-denominated fees and base exponent 0 through 18. Legacy `/1` accounts and decisions remain USDT-only. An account can declare at most 16 distinct base instruments; the native source producer accepts at most eight declared markets.

For a USD account, for example, set `quote_asset` to `USD` in opening and decision mandates, use symbols such as `SOLUSD`, and pin `quote_exponent: 2` in the instrument rules. Use the same `quote_asset` in the controller plan (omission means legacy USDT), native producer mandate and any registered risk policy. All amount and price terms must fit the declared exact precision. A `/2` account cannot change its quote or combine quote currencies in one set of spot instruments. The explicit `/3` account contract below supports multiple quote sleeves.

Amounts stay exact through native quantity/price/fee validation, opening balances, allocation, fill posting, terminal settlement and the workspace. Terms must cover immediate execution and settlement before registration. An already admitted unresolved order retains its frozen terms for later observation and closure; a new order cannot borrow expired terms.

The [spot review](research/2026-12-10-review-completion/workers/spot-independent/report.md) retains defects and unchanged corrective witnesses for pre-registration validation, unusable scales and large 18-decimal order settlement. Declared precision and fees are not authenticated exchange account facts. Bounded cash FX is available through the financial controls below. Securities, bonds, derivatives and DeFi require their own financial lifecycles.

### Scoped portfolio risk

The [scoped risk continuation](research/2026-12-10-scoped-risk/README.md) documents a verified same-journal multi-account observation and an optional atomic risk gate for ordinary direct-cash native spot admissions. It keeps cash constraints separate for each selected account and records the admitted revision vector for historical replay. The [native financial implementation](research/2026-12-10-financial-implementation/README.md) extends the gate to lease-backed and grouped admissions and adds registered policies. Persistent control now enforces a registered single-account policy. Explicit local and managed-native schedules now support enrollment and renewal. The native financial journal accepts `gross-spot-risk/2` with declared foreign-cash marks and denomination-specific custody constraints. The account-twin risk report accepts either canonical policy version. Single-quote persistent decisions use the account's immutable quote, with settled other-denomination cash separately marked by the registered policy. Explicit native orders on `/3` accounts use their selected quote sleeve and a mandatory full-account risk policy. Cross-journal portfolio observation and explicit guarded order admission are available through the commands below. Mandatory portfolio-wide enrollment and recurring enforcement across independent journals remain open. Caller-supplied marks and scope membership are not authenticated owner facts.

### Verified local portfolio preflight

```sh
uv run --no-sync gymctl workbench paper-portfolio-assess ACCOUNT_ROOT ASSESSMENT.json --peer-root SECOND_ROOT
```

The `tradinggym-paper-portfolio-assessment/1` request contains exactly:

- `schema`, `owner_id`, `mandate_id`, `as_of` and `proposal_account_id`.
- `members`: 1–8 distinct account IDs, each with `journal_index` (0 for the primary root, 1 onward for peer arguments in order), `account_id`, and `expected_state_id` (the exact current immutable account state ID). Every member has the same declared owner and mandate. At most eight explicit existing regular journal files may be supplied. Account IDs must be unique across these journals.
- `risk`: the canonical `gross-spot-risk/1` or `/2` admission-policy body, with rational mark strings, seven explicit stress scenarios, maximum gross weight and minimum quote proceeds. Include explicit foreign-cash marks for every contributing account quote and held foreign cash. A declared traded base cannot be classified as cash in this assessment. Stress parameters use generic asset and cash coordinates; internally generated `scope:` ordinals are not valid input. Reordering selected members must not change which account a supplied shock affects.
- `terms`: `base` and `quote` objects with `asset` and `atomic_exponent`, `side`, exact positive decimal-string `limit_price`, and boolean `proceeds_on_settlement`. These must match the proposal account's declared instrument and valid terms. `quantity_quanta` and `quote_reserve_quanta` are bounded nonnegative integers; buy reserves must cover at least the full limit-price principal.
- Optional `valuation`: the same mark-scenario body as workspace `/2`, with `at` equal to `as_of`.

The preflight acquires the existing account locks in stable path order, reads the journals without modifying financial events, verifies the selected latest state vector and native histories, and checks historical cross-journal settlement receipts against both original journal paths. A peer can be supplied solely for counterpart verification without including its account in `members`. Stale state IDs, missing counterpart histories, unresolved registered operations and reconciliation breaks fail closed. Local locks serialize cooperating account writers; they are not protection against external database manipulation or filesystem failure. Paged and legacy histories use the same verified snapshot owner.

The existing native spot risk oracle then evaluates aggregate gross exposure and independent working-order outcomes while keeping custody constraints separate by account and denomination. The optional valuation projects the same snapshots per member and in aggregate. The result preserves selected state and journal identities, risk bounds and verified counterpart hashes. `allowed` is a conditional scenario result, not order permission: it does not evaluate local order admission, fee sufficiency, actual liquidity, current market evidence, authenticated owner/mark facts or portfolio-membership completeness. No order or financial state is written. It is not a reservation across journals, a substitute for the existing native admission gate, or proof of cross-host settlement.

### Guarded native order publication

An explicit `paper-order-action` admission may include `portfolio_guard`:

- `schema`: `tradinggym-paper-order-portfolio-guard/1`.
- `journal_refs`: exact ordered journal references from `paper-portfolio-assess`; root first, then each `--peer-root` argument in the same order.
- `members`: the assessment member format above with exact current state IDs, one through eight unique accounts, including the target account in journal 0 and at least one member per supplied journal.
- `risk`: the same canonical admission policy, with `minimum_quote_proceeds` set to `"0"` (conservative for a sale). The actual order terms, quantity and holds are obtained from the native private replay, not from caller-provided hypothetical quantities.

```sh
uv run --no-sync gymctl workbench paper-order-action ACCOUNT_ROOT ORDER.json --evidence-root EVIDENCE_ROOT --peer-root SECOND_ROOT
```

The guard obtains the existing file locks and SQLite write transactions in stable path order. It verifies all selected current states, clocks, ownership declarations and cross-journal settlement counterparts; evaluates native reserved-order risk across the group; and commits the registration and simulated order result together in the target journal. The peer transactions have no financial writes and remain locked until target publication completes. Risk denial, stale input or an interrupted publication does not leave a partial order registration or financial result. The report retains the selected state IDs, policy-bound digest, verified counterpart identities, exact risk bounds and resulting native financial head.

For a guarded order, every later `BEGIN_SEND` requires the original guard membership and policy with refreshed state IDs. A guard must be declared at original admission, not attached to an already admitted unguarded order. Cancellation, fills, and settlement remain on the existing lifecycle path; they cannot be blocked by a missing new guard. Exact historical retries return the saved result, not a fresh approval. Local historical verification validates the retained proof's identity and lineage; it does not authenticate peer custody or independently recreate historical marks.

This is explicit selected-group authorization for a simulated action with one journal write, not a distributed multi-writer commit, mandatory enrollment of every account, authenticated market evidence or permission for funded trading. Other order entry paths do not acquire a global cross-journal mandate. The supplied journals must be existing, distinct local regular files; operating-system file replacement and cross-host writers remain outside the guarantee.

### Multi-quote native PAPER orders

Opening schema `tradinggym-persistent-paper-account/3` keeps `quote_asset` and `opening_cash` as the immutable primary treasury denomination and balance. It adds `opening_cash_balances`, a mapping of nonprimary declared quote assets to exact nonnegative amount strings, and permits two or more quote currencies in the pinned `instruments` list (at most sixteen instruments). Omitted nonprimary balances start at zero. Each traded base must be distinct across the entire account and cannot be a supported cash asset. Quote and base precision, fees and validity are bound to each instrument. Opening position `cost_basis_quote` uses its own instrument quote; treasury reserves and obligations remain in the primary quote.

Use the existing explicit `paper-order-action` admission with a decision `/2` payload whose quote and ordered instruments exactly match one immutable quote sleeve from the opening declaration. Allocation weights and budgets refer only to that sleeve. Other denominations and other sleeve positions are neither spendable funds nor part of the sleeve allocation. A current registered full-account risk policy is mandatory: its numeraire must match the primary quote and its marks must cover all declared currencies and traded bases. The native journal enforces this policy on the complete account alongside the sleeve-local check. The declared marks are scenarios, not authenticated prices. There is no implicit cash conversion.

Fills, fees, cost basis, realized P&L and settlement use the actual native order denomination. Each `/3` lifecycle report binds `principal_quote` (asset and atomic exponent); order lineage verification checks it against the immutable native terms. Planning reports identify the quote-sleeve scope and excluded assets. Exact historical retries return the saved result. A `/3` account may have one outstanding native order per declared instrument. Multiple distinct instruments in the same quote sleeve may remain pending concurrently, while a second order on the same instrument is refused until settlement. Every pending same-sleeve instrument must have a fresh decision quote in the new admission, and its outstanding holds and potential fill remain in the sleeve and full-account risk calculation. Other sleeves may retain their own verified order and lease holds or unsettled sale proceeds; no other encumbrances, unresolved treasury or FX movements, or reconciliation breaks are allowed at admission. Planning excludes the other sleeves; full-account risk still includes their holdings and potential outstanding fills. Lifecycle actions use the latest account revision and identify exactly one order, so fills and settlements can be interleaved without spending or releasing another sleeve's funds. Admission reserves cumulative minimum closure revision headroom for every pending order. This does not guarantee room for arbitrary additional observations or support one base traded in multiple quote markets or a mixed-quote rebalance in one decision.

The existing rolling-budget calculation supports `/3` accounts: `committed_principal_by_quote` records each declared denomination separately with its atomic exponent and exact newly filled principal quanta. `committed_principal_quote_quanta` and remaining principal use only the selected quote; the decision count and included account revisions remain account-wide. Native turnover remains unconverted by default. Managed plans can opt into an additional aggregate cap with `rolling.max_notional_numeraire` (positive exact decimal string in the registered risk numeraire). The cap revalues all in-window principal using the exact current enrolled risk cash marks, including marks for every declared quote. It rounds the combined principal debit upward and the remaining selected-quote allowance downward. Both the selected-currency cap and aggregate cap constrain controller sizing; the receipt records the policy identity, marks and conversion basis. This is a conservative current-mark turnover scenario, not historical execution FX, an authenticated valuation, a reservation, or a universal cap on manual actions. The turnover calculation includes denomination-bound direct decisions and newly committed native order fills. It is accounting, not an independent reservation or trading grant. A direct persistent decision can now execute an immutable quote sleeve when all native orders and financial movements are resolved and a current full-account risk mandate is registered. Managed controllers `/3` and `/4` accept a declared `quote_asset` sleeve and `risk_numeraire` equal to the primary account quote; their risk schedule must cover all account holdings and declared cash denominations. Each plan retains one immutable execution sleeve and its own quote-denominated turnover cap, while decision counts and risk remain account-wide. Native producers support the same sleeve contract and retain the other declared holdings without treating them as spendable cash. Controller cycles do not execute over unresolved manual orders. Horizon review `/3` supports selected-sleeve scenarios with explicit whole-account marks (see below). Automatic cross-sleeve rebalancing and universal mandatory account-wide turnover enforcement across independent controllers remain open. The read-only workspace can inspect quote-specific proposed orders under the full-account policy. Existing `/1` and `/2` account contracts retain their single-quote semantics. No new database schema or funded trading authority is introduced.

## Financial controls

`paper-financial-action` uses `tradinggym-paper-financial-action/1` with `request_id`, `owner_id`, `mandate_id`, `account_id`, `expected_account_revision`, `as_of`, `expires_at` and `operation` containing exactly `type` and `terms`. Choose a fresh instruction window of at most one hour. The operation type is `CASH_FX_EXECUTE`, `CASH_FX_SETTLE`, or `REGISTER_PORTFOLIO_RISK`; use the canonical body returned by [CashFXTerms](../gym-core/src/gym/domain/accounting/cash_fx.py) or [PortfolioRiskMandate](../gym-core/src/gym/domain/portfolio_risk_mandate.py), not a market-order payload.

The single-account native FX contract consumes declared available cash in USDT (6 decimals), USD (2), IRR or TMN (0), excluding any overlapping pinned spot base instrument. The quote and declared rights must be current at execution and consumption. Settlement uses exactly the executed terms at or after the declared arrival with its own fresh request. The claim is unavailable until settled. Unsettled FX blocks new spot admission. Settled foreign cash may remain in the account only with explicit cash marks in a current registered account-quote risk mandate. The planner, local risk check and spot-return attribution exclude that cash; the mandatory native risk check covers the full account. The planning report identifies `excluded_foreign_cash` by denomination, exact quanta, scale and declared mark. It is not a portfolio-return or spendability claim. Use a new finite quote for any return conversion. The read-only workspace shows pending claims and mandate/FX blockers when applicable; these are not trading-readiness claims.

Enrollment registers an explicit immutable single-account policy in its immutable quote denomination, with validity at most 24 hours. Renewal identifies the previous policy via `supersedes`. Registered risk is mandatory for subsequent spot admissions and is checked alongside the decision-local policy; controller decisions inherit this behavior. Missing or expired marks/mandates block new admissions, not observed settlement. The local-envelope controller `/3` and managed-native controller `/4` may enroll or renew a policy from an explicit operator-supplied schedule as described above. Native-producer `/2` can use versioned denomination-bound inputs. The [persistent financial controls checkpoint](research/2026-12-10-persistent-financial-controls/README.md) documents verification, exact retries, constraints and remaining engineering gates.

## Migration, recovery and retention

Legacy account records remain byte-for-byte available. They keep the existing 128-revision and 8 MiB inline snapshot limits until explicit migration. To migrate:

```json
{
  "schema": "tradinggym-paper-history-migration/1",
  "request_id": "enable-history-account-a",
  "owner_id": "declared-owner",
  "mandate_id": "research-mandate",
  "account_id": "account-a",
  "expected_account_revision": 1
}
```

```sh
uv run --no-sync gymctl workbench paper-history-migrate ACCOUNT_ROOT MIGRATION.json
uv run --no-sync gymctl workbench paper-history-storage ACCOUNT_ROOT account-a
```

Use the actual owner, mandate and expected revision. Migration preserves the financial head, state IDs, prior reports and opening capital. Future revisions store hash-verified page manifests in the existing journal. Page writes and account publication are one transaction; shared pages are retained while any immutable history references them. Do not delete page events, prune old migrations or compact by removing historical account rows.

Migrated accounts are bounded at 65,536 revisions and a 128 MiB current raw snapshot. New admissions reserve four MiB of snapshot headroom; existing operation closure still obeys its hard limits. Verification remains history-dependent and the lazy reader cache holds four account records. The retained measurement reaches revision 135 with genuine synthetic BUY, SELL, RESERVE and RELEASE changes after the former limit. This is evidence of the tested continuation, not a claim of unlimited or month-long active operation.

Recovery rules apply across all commands:

1. Retry the same immutable request after an interrupted or unacknowledged invocation. Changing its identity or fields is a different operation.
2. A completed retry returns its saved historical result, even after later account revisions or expiry. It does not overwrite the current head.
3. An unresolved financial operation retains capital protection and requires its native continuation or acknowledgement. Never clear a barrier by editing the journal.
4. Read commands use an existing supported journal through read-only connections. Missing, empty or unsupported stores must fail without initializing, migrating or changing journal mode.
5. A changed source, runtime, input or financial term requires the applicable new identity. Do not mutate a pinned request to bypass a failed replay.

See the [history report](research/2026-12-10-review-completion/workers/durable-controller/report.md) and [independent adverse review](research/2026-12-10-review-completion/workers/history-independent/report.md).

## Treasury, transfers and horizon review

Treasury reserves occupy named native holds in the immutable account quote. For USD, IRR and TMN, use `tradinggym-paper-treasury-action/2` and `tradinggym-paper-treasury-reassessment/2` with explicit matching `quote_asset`; existing `/1` actions and assessments remain USDT-only. Opening obligations, principal, fees, payment returns and backing gaps use the exact quote scale. Reserve resize/release and obligation initiation/acknowledgement have explicit request identities, causal clocks and account revisions. Physical backing, spendable cash and unsettled transit remain separate. A changed access fact can restrict new trading without falsely spending protected funds. The [treasury contract](research/2026-12-10-continuation-next/workers/treasury-actions/contract.md) specifies each operation.

Paired transfers cover two same-owner accounts in the same experiment journal. Use `tradinggym-paper-account-transfer/1` for USDT (exponent 6), or `tradinggym-paper-account-transfer/2` for settled USD (2), IRR (0) or TMN (0) cash. Non-USDT movements add an explicit asset and exponent to version 2 treasury state; non-USDT-quoted accounts also carry the immutable `quote_asset` in that state. Historical USDT records retain their original shape. Initiation protects the source principal in transit, records its fee and advances both account revisions without crediting the destination. A `SETTLED` acknowledgement removes transit and credits the destination exactly once. `RETURNED` restores principal to the source while retaining the fee. Both account effects and the transfer result commit together. Initiation requires both accounts to have settled orders, FX and treasury movements. Principal and fees must fit the selected cash denomination and available balance; protected reserves and other currencies cannot fund a transfer. A declared spot base asset is not eligible as foreign cash. The acknowledgement must retain the original denomination, principal and account binding. Cross-owner, cross-journal and real venue transfers are not accepted by schemas 1 and 2; these two transfer schemas neither convert currencies nor authorize netting or funded movement. The [transfer contract](research/2026-12-10-review-completion/workers/treasury-products/contract.md) describes declared access and acknowledgement evidence.


Use the separate opt-in `tradinggym-paper-account-transfer/3` schema for immediate reciprocal PAPER settlement of two newly declared obligations between the same two accounts. Keep the existing paired request envelope, distinct request and transfer identities, expected revisions, asset and both access facts; replace the operation with:

```json
{
  "type": "NET_SETTLE",
  "amount": "100",
  "fee": "2",
  "reverse_amount": "60",
  "reverse_fee": "1",
  "agreement": {
    "evidence_ref": "declared-agreement-001",
    "observed_at": "2026-01-01T10:00:00Z",
    "known_at": "2026-01-01T10:00:00Z",
    "expires_at": "2026-01-01T11:00:00Z"
  }
}
```

The example is illustrative; use current causal clocks and valid access facts. Forward principal is owed by `source`, reverse principal by `destination`, and each party pays its own fee. Only the net principal is exchanged; equal principals do not cause principal postings. Each account must independently fund any net outflow and its own fee from prior unreserved cash; even the net receiver cannot rely on its future incoming cash to fund its fee. Both accounts must be initialized, settled, accessible and in the same journal. The pair is published atomically, advances both revisions, and verifies both native ledger effects on readback. Interrupted publication rolls both sides back and exact retry resumes the frozen operation. The agreement reference and access facts are caller declarations, not authenticated offset rights or actual venue settlement. This schema does not offset already initiated transfers, net different currencies, settle across journals or grant funded authority.

Use `tradinggym-paper-account-transfer/4` with the same envelope and operation for two distinct local journals. Pass `--destination-root DESTINATION_ROOT` to `workbench paper-account-transfer SOURCE_ROOT INPUT`. The reverse amount may be zero for a one-way payment. Both journals must already exist as distinct non-linked regular files on the same trusted local filesystem. The coordinator locks their canonical paths in deterministic order, attaches the second database, requires SQLite rollback journal mode `DELETE` and synchronous `EXTRA`, and publishes both native effects and matching completion receipts in one transaction. Normal registry writes can switch journal mode back to WAL; the coordination attempt may change journal mode even if it rejects a request. If exclusive access is unavailable the request fails rather than falling back to independent commits. Both journals and their paths must remain available for exact retry and counterpart verification. An isolated account read verifies its own financial history and linked receipt, not the current contents of the other database. Back up or restore the journals jointly while quiesced; independent restore, network filesystems, untrusted replacement of files and cross-host power-loss qualification are outside this contract. Path hashes and caller declarations do not authenticate custody or legal settlement rights.

Use `tradinggym-paper-account-transfer/5` for two existing reciprocal standalone treasury transfers. Set top-level `journal_scope` to `SAME_JOURNAL` or `CROSS_JOURNAL` (the latter requires the destination root), operation type to `NET_PENDING`, and include `source_movement_id` and `destination_movement_id`. The principals, original fees, denomination, counterpart account references and observed agreement must match the two authoritative in-transit movements. Each participant must have exactly the selected pending transfer, no open orders or pending FX, and no existing paired initiation for that movement. The operation closes both original transit balances, releases the offset principal and settles only the residual difference. Original fees are retained, never charged again. The native effects and both receipts commit together. Historical retry returns the original revisions rather than settling again. This bounded local simulation cannot establish external venue settlement or offset rights.

For several existing reciprocal standalone transfers, use `tradinggym-paper-account-transfer/6`. Keep the `/5` envelope and agreement; replace the two singular movement-ID fields with `source_movement_ids` and `destination_movement_ids`, each an ordered list of 1–32 distinct IDs (counts may differ). `amount`, `reverse_amount`, `fee` and `reverse_fee` are the original aggregate principal and already-charged fees for each side. All selected movements must match the peer account, denomination and agreement chronology. Both lists must exhaust the corresponding account's pending movements; unrelated pending payments, other counterparties or paired initiations are rejected rather than silently consumed. Offsets release original transit in the declared ID order, with the residual booked as a single native transaction per participant. Each original movement gets its own exact acknowledgement; the receipts bind the original IDs, principal and fees. Both account effects commit together, with the same local/joint-restore limits as `/4` and `/5`. Fees are not charged again. The existing singular schema and receipts remain unchanged. This is bilateral local PAPER netting, not a multilateral clearinghouse or external execution guarantee.

Horizon review `/2` accepts an explicit matching non-USDT `quote_asset`; `/1` remains USDT-only. Horizon review `/3` requires a multi-quote account and an explicit declared execution `quote_asset`. Only that sleeve supplies spendable cash and eligible instruments. The report retains primary treasury reserve denomination and exact quanta separately. Its conservative gross scenario counts all positive holdings outside the selected quote, including foreign cash, using declared bid marks in the selected quote; missing marks prevent new entry scenarios. Pending native operations (including financial instructions) or unsettled FX block selection. No cross-currency proceeds or unmarked value is assumed. The gross scenario is not a substitute for the registered full-account execution risk mandate. The scenario requires supported holdings and cannot spend other-denomination cash. Horizon review uses the existing native capital arbiter with declared objectives, horizons and deterministic ranking. It checks free cash, worst-case declared fees, gross exposure, reserves, access and pending commitments. Unexecuted exits cannot finance entries. Expected wealth is caller-supplied scenario input; it is not a learned forecast or demonstrated skill. The report is observational and does not automatically alter an order policy. See the [horizon contract and example](research/2026-12-10-review-completion/workers/horizon-review/contract.md).

Native cash FX, explicit risk enrollment, selected-journal portfolio guards and concurrent native orders in distinct quote sleeves are available as described above. Cross-venue FX, universal cross-journal mandate enforcement, cross-host or real cross-venue netted settlement, multiple simultaneous orders in one quote sleeve, and coordinated cross-sleeve rebalancing within one controller cycle remain open. The native producer requires explicit matching stored instruments for its selected sleeve and fails closed on unsupported holdings. Holdings evidence review uses its separately declared USDT reporting basis.

## Evidence review and notification recovery

The native evidence review consumes verified holdings and permitted, point-in-time observations through the existing materiality and routing contracts. Missing, stale, retracted, mismatched or unavailable evidence is represented explicitly. Literal matching and declared association do not establish causal or semantic financial understanding. Broad macro, footnote, sector and valuation intelligence remains a separately scoped research/software extension.

Notifications bind one immutable review to one declared destination. Public commands are:

```sh
uv run --no-sync gymctl workbench portfolio-notification-queue ACCOUNT_ROOT QUEUE.json
uv run --no-sync gymctl workbench portfolio-notification-read ACCOUNT_ROOT NOTIFICATION_ID
uv run --no-sync gymctl workbench portfolio-notification-dispatch ACCOUNT_ROOT DISPATCH.json --endpoint-env TRADINGGYM_NOTIFICATION_URL --bearer-env TRADINGGYM_NOTIFICATION_TOKEN
uv run --no-sync gymctl workbench portfolio-notification-reconcile ACCOUNT_ROOT RECONCILIATION.json
uv run --no-sync gymctl workbench portfolio-notification-acknowledge ACCOUNT_ROOT ACKNOWLEDGEMENT.json
```

Configure the named environment variables outside the JSON request. The journal stores only destination identity and endpoint hash. The read command previews the exact payload, which excludes source-document text and holdings amounts. A dispatch request must explicitly authorize that notification and pinned destination. The bearer option is optional; exact historical retry can omit both environment options.

The attempt commits before transport. A successful HTTP response records transport acceptance; it does not establish a human's receipt or completed review. An interrupted or ambiguous attempt remains uncertain and cannot automatically resend. Reconciliation records declared operator evidence, while human acknowledgement is another explicit event. Neither authenticates the person's identity. Definite pre-send failure may permit another explicit attempt after the configured delay. The transport does not assume receiver deduplication.

The [outbox contract](research/2026-12-10-review-completion/workers/notification-outbox/report.md) gives exact schemas, causal clocks, budgets, expiry and HTTPS restrictions. No real external notification was sent in the implementation tests. An actual destination and send authorization are deployment inputs.

## Workspace and validation

The existing `research paper-workspace INPUT --demo` CLI and `paper-workspace` research API action share the read-only account projection. The English/Persian workspace displays current balances, reserves, pending native orders and paired transfers, controller/review activity, history mode and pinned instrument terms. Horizon and evidence reports retain their original identity and display staleness or historical revision explicitly. Exact monetary strings are preserved in the UI. Financial writes remain explicit workbench operations.

For explicit mixed-currency valuation, `account-twin --valuation FILE` accepts `portfolio-valuation/1` with `scope_revisions` (rows containing `venue_id`, `account_id`, `scope_seq`), `numeraire`, `at`, `max_age_seconds` and `marks`. Each mark declares `asset`, `observed_at`, `available_at`, `mid`, `bid`, `ask`, `stress_bid`, `stress_ask` and `source_ref`. Decimal prices are exact strings; scopes must share the selected environment and journal. The selected scope must be included.

The research workspace accepts a versioned request `tradinggym-paper-workspace/2`: the existing `owner_id`, `mandate_id`, `account_ids` and `history_limit` fields, plus `schema`, `expected_states` (account ID to exact current state ID) and `valuation` (the same four mark-scenario fields). Existing `/1` UI requests remain unchanged. Both paths report per-account and aggregate NAV, gross debt, encumbrances and suspense, with explicit missing marks or reconciliation breaks. The valuation clock cannot precede the verified state; workspace marks cannot be valued after its read clock. These are ledger-only scenarios, not authentic marks, spendable balances or admission permission. The [coherent valuation checkpoint](research/2026-12-10-coherent-valuation/README.md) describes the scope and limitations.

For repository checks, use the [validation workflow](../.github/workflows/validate.yml), [test guide](../gym-core/tests/README.md) and the source-specific [completion record](research/2026-12-10-review-completion/README.md). Never copy a passing count or percentage from a previous revision onto changed source. On pull-request events, extended mutation is schedule-only and the Windows SCM/access-control job skips because it runs on push or schedule; these are different skip conditions.

### Declared account-group coverage

Before new persistent PAPER decisions, native order admissions and new sends,
the writer checks initialized accounts in its locked journal and store sharing
the same immutable declared owner and mandate. A single-account execution
cannot bypass another member of that group. Explicit portfolio-guarded native
orders must cover every such account in every supplied, write-locked journal,
using the existing exact-state and risk checks. The eight-member guard bound
still applies; unsupported groups fail closed. Direct decisions and managed
controllers cannot execute as isolated accounts within a multi-account group
until a coordinated guarded route is available.

Already completed exact retries remain historical; observations, cancellation,
fills, settlement and unsent-order closure are not blocked by this new
membership check. An unsent order requiring a new send must meet current
admission controls. Independent, unsupplied journal files cannot be discovered
by this check, and declared owners and mandates are not authenticated.
Global portfolio enrollment, coordinated rebalancing and funded authority
are not established.

New execution also retains known dependencies from verified canonical history.
A committed same-owner, same-mandate cross-journal settlement requires both
participants on subsequent guarded admissions and sends; the recorded
relationship exists in both journals. A successful guard additionally pins
its selected members and the observed state ancestry in the target journal:
subsequent orders may not omit those members or assess a peer restored before
an already observed state. Exact completed retries and non-admission lifecycle
closure remain available. The settlement and unfinished-operation barriers
are checked before the membership gate.

This is conservative dependency retention, not universal registration of a
portfolio or its risk policy. A guard alone still writes only the target
journal; it cannot enroll an otherwise unlinked peer for that peer's future
independent actions. A transfer across distinct mandates does not merge them.
Independent journals not yet linked or recorded, cross-host consensus,
coordinated controller execution, and authenticated external rights remain
outside this contract.

### Reciprocal portfolio enrollment

Use `gymctl workbench paper-portfolio-enroll ROOT INPUT --peer-root PEER`
(repeat `--peer-root` in journal-index order, or omit it for one journal).
The request schema `tradinggym-paper-portfolio-enrollment/1` has exactly
`schema`, `owner_id`, `mandate_id`, `journal_refs`, `members`, and `terms`.
The journal references and member rows use the existing order guard's
path digests, journal indices, account IDs and exact expected state IDs.
The terms are a canonical `portfolio-risk-mandate/1` body covering every
declared PAPER account scope; the policy identifier is distinct from the
opening account mandate identifier.

The operation atomically appends matching, immutable enrollment records
to one to eight selected local journals on one filesystem. Two to eight
distinct initialized accounts are required, with every same-owner,
same-mandate account in those journals included. It verifies canonical
states, settled accounts, known prior journal dependencies and cash
denominations. Enrollment changes neither account balances nor revisions.
The shared attached-transaction mechanism also serves paired transfers;
it requires durable rollback journals during publication and restores the
original journal modes afterward.

Once enrolled, isolated native order admissions, new sends and persistent
decisions are refused. A guarded order must supply all registered members,
matching reciprocal current records, state ancestry, and the exact registered
risk policy within its declared validity window at both decision and
consumption clocks. The guard receipt records the enrollment digest.
Renewal retains membership, advances the policy identifier and validity
start, names the exact predecessor, and requires settled accounts.
Exact historical enrollment retries do not renew or append records.
Ordinary closure and completed execution retries remain available.

Enrollment is explicit, not a discovery mechanism or authenticated custody
registry. A journal restored to before its first registration cannot prove
its own missing enrollment in isolation; a surviving participant detects
the missing counterpart in group execution. Undeclared independent
journals, a global mandatory enrollment default, membership changes,
portfolio-wide treasury/FX controls and coordinated controller execution
remain outside this increment. No funded authority is conferred.

### Enrolled portfolio FX execution and treasury barriers

For a registered group, a new `CASH_FX_EXECUTE` financial action requires
the existing `portfolio_guard` packet (same schema, journal references,
member state IDs and exact registered risk policy as native order admission).
Use `gymctl workbench paper-financial-action ROOT INPUT --peer-root PEER`
with repeated peers in journal-index order. Only the converting account is
changed; all selected enrolled journals remain locked until publication.
The canonical native conversion is assessed before publication, including
fees, exact integer proceeds, all seven declared stress scenarios and
aggregate gross exposure. Unsettled destination cash and unrelated holds
count toward marked equity but are not spendable. A new FX action requires
all members settled and rejects a quote evidence reference already used
in any selected journal. The historical local enrollment and guarded
financial head are bound into the action's immutable proof. Repeating an
already committed request returns its historical result; `CASH_FX_SETTLE`
does not require a live risk policy or another guard.

New uncoordinated treasury reserve changes, payment/transfer initiations,
and new paired/reciprocal net settlements affecting an enrolled group are
refused. Prior completed retries, acknowledgement and pending-leg closure
are not disabled. This is intentionally conservative pending coordinated
treasury publication. Standalone legacy accounts without explicit
enrollment keep their existing action contracts. Registration still
cannot discover an undeclared independent journal or authenticate its
owner. This is not a multi-leg cross-currency rebalance, automatic cash
allocation, external FX execution, or funded authority.

### Enrolled paired cash settlement

An immediate `NET_SETTLE` request in the existing /3 (same journal) or
/4 (cross-journal) transfer schema may include the shared
`portfolio_guard` packet. Both transfer endpoints must share the declared
enrolled owner and mandate. Use
`gymctl workbench paper-account-transfer ROOT INPUT` with
`--destination-root DESTINATION` for cross-journal settlement and repeated
`--peer-root PEER` for additional enrolled journals in membership-index
order. Journal index zero is the source; the destination is index one for
cross-journal and index zero for same-journal settlement.

All enrolled members are verified and locked before recording any new
effect. Both native states and their terminal receipt are published in one
attached-journal transaction. The exact combined balance transition is
tested as a single indivisible effect under all declared stress scenarios:
internal principal does not reduce aggregate equity, but fees do; each
participant must independently fund its net payable amount and fee without
consuming unrelated reservations. The terminal receipt binds the preceding
enrollment, guard, member state IDs and both actual native financial heads.
Subsequent guarded execution retains those observed state dependencies,
including verification-only peers. A failed second leg or risk limit
rolls back both effects. Completed exact retries remain historical,
including after policy expiration.

New unguarded paired settlements affecting enrolled members are still
refused. Existing unguarded historical closure and standalone contracts
remain available. This is immediate local PAPER paired netting, not
general N-party multilateral clearing, external payment finality or
simultaneous multi-currency optimization. Coordinated reserve changes and
new non-paired outflows remain blocked for enrolled groups.

### Enrolled treasury reserve and outflow instructions

A new `SET_RESERVE`, `PAYMENT_INITIATE`, or `TRANSFER_INITIATE` treasury
action in the existing /1 or denominated /2 request schema may now carry
the shared `portfolio_guard` packet. Use
`gymctl workbench paper-treasury-action ROOT INPUT --peer-root PEER`
with peers in journal-index order. Every enrolled member must be present
with its exact verified state, matching current reciprocal enrollment,
and registered risk policy. The target's exact native reserve or cash
movement is assessed under aggregate hard limits and all seven stress
scenarios before committing the instruction and its account state together.
A guarded outflow reserves enough account revisions for acknowledgement.

A new outflow is assessed not only in transit but also under both possible
terminal outcomes: settled principal leaves marked wealth; returned
principal becomes available cash or reinstates its payment reserve, with
the original fee retained. These projections are risk scenarios, not
fabricated settlement acknowledgements or financial postings. The guarded
receipt binds its historical enrollment, financial head, membership and
terminal outcome risk bounds. While any enrolled member has a pending
treasury movement, new guarded admissions and cash execution are refused;
existing acknowledgement/closure and exact committed retries remain
available even after policy expiry or frozen access. New unguarded treasury
instructions still fail closed for enrolled groups.

This is single-target treasury execution with coordinated group checks,
not a simultaneous multi-leg reserve/FX allocation, external settlement
verification or funded trading authority.

### Atomic multi-account FX allocation

Use `gymctl workbench paper-fx-batch ROOT INPUT --peer-root PEER` with
additional peers in the shared portfolio guard's journal-index order.
The new request schema `tradinggym-paper-fx-batch/1` has exactly
`schema`, `request_id`, `portfolio_guard`, and `actions`. Supply two to
eight native `CASH_FX_EXECUTE` financial-action requests, one per distinct
account, without individual guard fields. All actions must share the same
declared owner, mandate, and execution cutoff; the first action is in
the primary journal. The shared guard covers every enrolled member,
including verification-only peers. Each individual action keeps its
existing exact revision, validity, quote, rights, denomination, capacity,
fee and custody checks. Quote evidence references must be distinct across
the batch and unused in the selected journals.

All native conversions are prepared and assessed together as one
indivisible cash effect under the registered aggregate risk policy.
The existing atomic attached-journal transaction publishes every native
account state and reciprocal batch completion receipt, or none.
Independent cash ownership is preserved. Destination proceeds remain
unsettled until the separately declared `CASH_FX_SETTLE` action for each
account; no conversion may fund another using those proceeds. Historical
retries return the original batch results without executing again.
Each local leg is bound to the batch receipt; new guarded execution and
enrollment registration check reciprocal latest-batch receipts and their
state anchors. A surviving member detects a missing independently
restored counterpart. Completed settlement obligations remain closable
after policy expiry.

This is atomic execution of a caller-declared multi-account FX allocation,
not an optimizer that chooses targets or automatically executes a mixed
transfer/FX/order rebalance. It is local PAPER accounting on the existing
bounded journal group, not authenticated venue quotes, distributed
settlement, real-market profitability evidence or funded authority.

### Read-only cash allocation selection

Use `gymctl workbench paper-fx-plan ROOT INPUT --peer-root PEER` with
the same enrolled group as FX execution. Schema
`tradinggym-paper-fx-plan/1` has the batch fields `schema`,
`request_id`, `portfolio_guard`, and `actions`, plus
`target_cash_weights` and `max_marked_loss_quote`. One to sixteen candidate conversions may be supplied for up to eight
accounts, with at most four alternatives per account and 1,024 possible
combinations. Candidate request IDs must be unique. The first candidate
belongs to the primary journal; all registered members, including
verification-only accounts, must still be selected. Targets cover exactly the registered
cash denominations and sum to one. Weights and the loss cap are bounded
nonnegative decimal or rational strings, not floats.

The planner derives marked cash values from verified native ledger balances.
Owned cash in reserves or unsettled clearing contributes to wealth, not
spendable custody. Candidate native FX effects are prepared without writing
to the account journals. Every supplied instruction must satisfy native
revision, clock, quote, rights, denomination and cash requirements; invalid
candidate instructions fail closed instead of being silently dropped.
The exhaustive bounded search considers every combination of zero or one
candidate per account, including no trade, with exact rational arithmetic.
Alternative sizes may share a finite quote only within one account and
with identical denominations, rates, capacity, fees, rights and clocks.
Quotes cannot be reused across accounts. Native batch execution still
requires distinct accounts and distinct quote references. It minimizes the sum of absolute
marked denomination gaps to target values fixed at preconversion cash
wealth, then the sum of positive per-leg marked losses, leg count and
account/candidate identity. The loss cap is expressed in the registered quote asset;
apparent marked gains cannot offset positive losses for this budget.
Each potentially better subset is evaluated as one indivisible native
cash effect under the existing aggregate stressed risk policy. A subset
must strictly improve the target deviation to be proposed.

The result includes exact marked values, deviations, loss, selected
account and request IDs, and a proposed existing financial-action or
FX-batch request containing only the selected instructions.
Journal references are reordered if the chosen primary account differs
from the planning primary. No operation is emitted if no feasible subset
improves the target. Planning holds the existing cooperative journal locks
and uses read-only snapshots, without changing journal mode or appending
events. Execution is separate and revalidates every revision, reciprocal
enrollment, quote, risk and settlement condition. The result is not
authority, a reservation or authenticated external execution. This
optimizes selection among supplied discrete, individually funded FX
candidates, not continuous sizing, mixed transfer/FX/order allocation,
or investment target discovery.

### Exact candidate quantity sizing and fixed enrollment

The read-only FX planner optionally accepts `destination_credit_targets`,
a mapping from existing candidate request IDs to positive canonical integer
strings in destination quanta. For those candidates the native finite quote
is inverted exactly to find the smallest source quantity that meets the
target after the declared fees and integer rounding. The planner uses
verified available cash, refuses insufficient custody or capacity, retains
the original rate/rights/evidence, and applies the same combined stressed
risk selection to the resized instructions. Its sizing audit is not a
reservation or a new venue quote. The emitted request requires normal
execution revalidation. This does not discover optimal continuous targets.

A new account cannot be opened into an existing fixed enrollment in one
of its enrolled journals. Exact original initialization retries and other
mandates remain available. Membership expansion or discovery of accounts in
unknown journals requires an explicit separately qualified migration or
trusted global membership registry.

The horizon review uses inclusive journal cutoffs for outstanding clearing
receipts, including verification-only members. Historical reviews retain
their original evaluation contract; a new review records its clearing-aware
cutoff semantics. Current review freshness is invalidated when an unresolved
clearing or changed clearing checkpoint makes a previously observed account
revision insufficient for a current allocation decision.

### Persistent investment-income instructions

The existing `paper-financial-action` route now accepts operation types
`INVESTMENT_INCOME_ACCRUE`, `INVESTMENT_INCOME_PAY` and
`INVESTMENT_INCOME_WRITE_OFF`. The operation's `terms` is the canonical
`investment-income/1` event body (including the original entitlement
terms, evidence reference and availability clock). The instruction phase
and record or due date must match. The existing account, owner, mandate,
revision, as-of, expiry and immutable retry checks apply.

This bounded adapter supports a single outstanding claim for a settled,
unenrolled PAPER account, denominated in its primary cash asset, against
an existing noncash holding. Enrollment is not bypassed by income
accrual. The native store verifies record-date holdings, locks the net
receivable, retains gross yield and fees, and allows one matching payment
or write-off. A closure revision is reserved on accrual. New account
operations and group enrollment are blocked while a claim is outstanding;
the matching closure can proceed without a new risk or access grant.
Pending-claim lookup uses the canonical account state at the inclusive
journal cutoff, including in clearing-aware horizon reviews. Historical
replay checks the original income event, posting, mandate and enrollment
status before the registration. External entitlement, authentic evidence,
product-specific terms and enrolled portfolio income risk scenarios still
require separate qualification. No external payment or order is submitted.

### Coherent enrolled portfolio supervision

Use `gymctl workbench paper-portfolio-status ROOT INPUT --peer-root PEER`
with all original enrolled journals. The input is an object containing
`schema: tradinggym-paper-portfolio-status/1`, `owner_id`, `mandate_id`
and optionally `expected_checkpoint_sha256`.

The read-only route checks reciprocal enrollment, every known member,
native historical state anchors, paired transfer counterparts, latest FX
batch and clearing receipts under coherent journal locks. It reports
outstanding native operations, orders, treasury movements, cash FX,
income and clearing custody, declared access and policy expiry. Expired
policies and unresolved obligations remain inspectable: recovery states
are reported instead of being mistaken for permission to trade.
`READY_FOR_ASSESSMENT` means only that these local prerequisites are
not blocked, not risk admission or a financial grant.

Retain the returned `checkpoint_sha256` independently of the journal
group and pass it for an exact comparison on restart. It binds the
enrollment, current member states, pending operation identities and
reciprocal receipt heads. A legitimate intervening change also invalidates
an old exact checkpoint; the caller must inspect and reconcile it before
advancing the trusted checkpoint. No external venue evidence is invented,
no account or registry row is changed, and unknown journals outside the
declared group are not discoverable by this route.

The FX planner can derive executable candidate quantities from declared portfolio cash targets using `derive_cash_targets: true`, instead of explicit destination quantities. It uses registered marks, available source custody, quote capacity, fees and both denomination precisions; it rejects aggregate target-gap overshoot. Derived quantities remain proposals, and all existing admission, settlement and custody checks still apply. It cannot discover independent accounts or market quotes.
