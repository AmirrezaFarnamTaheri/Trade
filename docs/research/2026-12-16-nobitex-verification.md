# Nobitex market and API verification

**16 December 2026 · public data only · Trade `24cd7a6f`**  
[Full market reconciliation](2026-12-16-nobitex-markets.csv) · [Roadmap review](2026-12-16-trading-roadmap-review.md) · [Nobitex documentation](https://apidocs.nobitex.ir/)

## Decision

Use **2× as the maximum research scenario for تعهدی** in line with the supplied interface. Keep spot at 1×. Treat available margin capacity as unknown until account and product eligibility, side, collateral, pool availability and costs are established. The public market catalog cannot raise the user's ceiling. No change was made to execution, risk settings or credentials.

The strongest additional evidence supports studying gold first. XAUT has spot and margin listings in both quote currencies. PAXG has spot listings only in this check. The three fund products and three equity-linked names below also had spot books only. A hedge on XAUT would leave basis, issuer and venue risk against another product. A local discount does not by itself establish a profitable hedge.

## 1. What the pasted screens and public responses establish

Both Persian files contain the **same 252 unique symbols**. All 252 matched the [public options catalog](https://apiv2.nobitex.ir/v2/options). The two files differ on at least one field for 98 symbols, including 15 toman prices, 89 dollar displays and 19 quote volumes. They are separate observations. Keep both timestamps unknown. Do not treat them as synchronized quotes or two independent samples of market history.

The accompanying USDT trading screen gives BTC at 43,776.29 USDT. The two files show $43,673.81 and $43,680.28 alongside 12,856,297,327 toman. The first file's USDT/IRT rate of 293,608 implies about 43,787 USDT for the local BTC price. The dollar display, local USDT last trade, converted IRT last trade and executable bid/ask are separate fields. The difference alone gives no tradable spread. The pasted BTC buy quote of 12,874,203,111 toman is about 13.9 bp above that last trade. This illustrates why a last-price backtest needs an independent execution model.

The [market stats](https://apiv2.nobitex.ir/market/stats), [bulk books](https://apiv2.nobitex.ir/v3/orderbook/all), [market permissions](https://apiv2.nobitex.ir/margin/markets/list) and options snapshots were collected sequentially. Their server Date headers spanned 11:00:12–13 UTC. The host clock showed receipts about 14 seconds later. This discrepancy includes clock offset and possible network or cache effects. It cannot be interpreted as measured network latency. No synchronized cross-market execution claim follows.

| Scope | IRT | USDT |
|---|---:|---:|
| Pasted names with open status and a positive uncrossed two-sided book | 245 | 244 |
| All checked names with open status and a positive uncrossed two-sided book | 246 | 244 |
| Public margin pairs with both directions enabled | 66 | 65 |
| Distinct 2× UI pairs cross-checked including the earlier spot list | 13 | 24 |

**Exceptions matter.** The seven zero rows in both files were ACH and six box symbols. All seven had closed status on both quotes. USDT itself has no USDT/USDT pair. Outside the files, STRN showed open status with empty books, while RDNT had displayed bids and asks with closed status. A usable screen must check both fields. The 2× coverage counts above indicate only the pairs visible in the supplied text. Absence of the badge in those excerpts does not establish ineligibility.

### Box products

The options field `nobitex.indexFunds` contained eight entries. The pasted six were NXEQUAL, NXMETAL, NXSTORE, NXTOTAL, NXT70 and NXBALANCE. The two additional entries were NXTECH and **NXFIX**. NXTECH was closed in the snapshot. NXFIX was labeled Fixed Income, with a two-sided IRT book and an empty USDT book despite open status. NXFIX/IRT returned 58 daily rows, 42 with positive volume, including all 30 most recent completed days. Only 3 of 48 recent hourly rows showed positive volume. A fixed-income label cannot establish assured return, principal protection, redemption terms or USDT stability. Obtain product composition, NAV methodology, fees, market-making and redemption rules before evaluating any box as a benchmark. Zero prices must remain unavailable for valuation.

### Liquidity and history

Quote volume is the USDT market's reported `volumeDst`, rounded below. The day counts use a fixed **365 completed Tehran calendar days**, December 16, 2025 through December 15, 2026. A positive-volume day means at least some activity. The count supplies no execution guarantee at a specified size.

| USDT pair | Daily rows | Days with volume | Last 30 with volume | 24h quote volume, USDT | $500 as % of that volume | Public تعهدی |
|---|---:|---:|---:|---:|---:|---|
| BTC | 365 | 365 | 30 | 2,956,615 | 0.017% | Yes |
| XAUT | 365 | 365 | 30 | 176,316 | 0.28% | Yes |
| PAXG | 365 | 365 | 30 | 31,749 | 1.57% | No |
| SLVON | 247 | 52 | 30 | 3,312 | 15.1% | No |
| USOON | 65 | 61 | 30 | 4,143 | 12.1% | No |
| COPXON | 51 | 51 | 30 | 365 | 137% | No |
| TSM | 141 | 137 | 29 | 254 | 197% | No |
| SKHY | 141 | 134 | 29 | 217 | 231% | No |
| BABA | 141 | 138 | 30 | 14 | 3,551% | No |

The earlier snapshot's substantial TSM and SKHY displayed depth coexists with very little recent traded value. **One $500 side exceeded a full day's reported USDT turnover** for both, as well as COPXON and BABA. A passive order can sit unfilled and displayed liquidity can disappear. At a hypothetical 10% participation rate, $500 needs $5,000 of daily quote turnover to complete in one day. Only **63 of 244** open two-sided USDT markets cleared that descriptive screen. A $1,000 parent raises the requirement to $10,000 and leaves 52. Evaluate real parent size, duration, direction, stressed volume and exit independently. Never infer eligibility solely from these counts.

## 2. Reconciling the 2× interface with the 5× public field

The [margin market documentation](https://apidocs.nobitex.ir/margin_trade/مشاهده-بازارهای-معاملات-تعهدی) says the response can depend on user tier, market depth, access to private pools and individual restrictions. All 131 anonymous records showed `maxLeverage=5` and both buy and sell enabled. This includes all 26 pairs in the explicit margin paste and the 11 additional USDT pairs from the earlier screen. **The user's actual maximum remains unverified.** The 2× display and public 5× field may describe different scopes.

- [Delegation limits](https://apidocs.nobitex.ir/margin_trade/دریافت-محدودیت-وکالت-بر-اساس-بازار) are account-specific by side and leverage. The buy limit uses quote currency and the sell limit uses base units. Public pool utilization cannot replace these remaining amounts.
- Public `positionFeeRate` was 0.0005 for 130 pairs and 0.0003 for USDT/IRT. These correspond to 5 bp and 3 bp per applicable assessment on its fee basis. Actual daily renewal can depend on side and delegated value. Do not blindly multiply full portfolio NAV by this field or charge a perpetual futures funding series. Do not assume a missing fee is zero.
- For a research comparison, separate unlevered long-only, hedged exposure without increasing gross risk, and a distinct capped 2× stress case. Simulate restricted collateral, accrued fees, delegated inventory, adverse mark movement, liquidation, unavailable re-entry, loss on gaps and forced-close depth. A position-level 2× setting does not by itself define a portfolio budget. Retain the prior total-capital and child-size constraints. Require independent risk and eligibility review before considering any funded path.
- Public availability establishes neither user permission nor legal eligibility. The [roadmap's venue assessment](2026-12-16-trading-roadmap-review.md#venue-eligibility-comes-before-a-fee-comparison) remains applicable.

## 3. REST and WebSocket tests

**Units.** The IRT order book and `-rls` stats use raw rials. The IRT history probe returned values on the toman scale. BTC showed 128,750,000,170 in stats against 12,875,000,017 in an hourly candle. BABA showed 244,205,020 versus 24,420,502. COPXON and SLVON showed the same factor. Normalize by endpoint, verify against contemporaneous quotes and preserve the original numeric strings. A single blanket conversion risks a tenfold error. The pasted XAUT price of 1,074,999,984 toman per token is also consistent with the earlier 25,921,540 toman display for an 18-karat gram equivalent. Keep display units separate from settlement units and retain each catalog scale such as 1K_SHIB.

**Clocks and gaps.** [The history API](https://apidocs.nobitex.ir/market_data/دریافت-داده-های-ohlc) documents 500 candles per request and a seven-day window for 1, 5, 15 and 30 minute intervals. Daily probes used resolution D and timestamps from 2025-12-15 20:30 UTC through one second before 2026-12-15 20:30 UTC. Returned daily labels were at 20:30 UTC. BTC and XAUT returned 42 four-hour rows each over seven days with labels offset 30 minutes from UTC four-hour boundaries. Match by actual completed interval and availability, never by date string. At resolution 60 the recent 48-hour samples gave 48 positive-volume rows for BTC and XAUT, 40 for SLVON and 7 for BABA. NXMETALIRT returned no data. Final intraday rows can still be forming. No held-out strategy outcomes were evaluated.

**Transport.** In a 14-second public connection, all six channel subscriptions were acknowledged. I received 14 standard and 14 five-level BTCIRT snapshots, seven standard and two five-level XAUTUSDT snapshots, and one BTCUSDT trade. SLVONUSDT had no standard book update in that interval. [Nobitex documents](https://apidocs.nobitex.ir/websocket/websocket-orderbook-depth-channel) change-driven snapshots on selected markets. Silence alone cannot distinguish a quiet market from transport failure. Confirm liveness separately and require fresh evidence before any simulated fill.

**Reproduced adapter incompatibility.** The [current parser](../../gym-core/src/gym/adapters/nobitex.py#L226) treats the entire substring after the order-book prefix as a symbol. I passed identical fixture data through the actual parser. The standard BTCIRT channel produced `BTCTMN` and bid 12,875,000,021. The optional `BTCIRT-5-1000ms` variant produced `BTCIRT-5-1000MS` and bid 128,750,000,210. The suffix bypassed normal IRT conversion. The [current subscriber](../../gym-core/src/gym/adapters/nobitex.py#L275) uses standard channels and the [standalone recorder](../../gym-core/scripts/record_multi_venue_quotes.py#L243) uses bulk REST for Nobitex. This fixture does not establish corruption of existing history. Before enabling the optional channels, separate instrument, depth and interval, validate all supported combinations and verify price/quantity parity with the standard channel.

## 4. Documentation and access map

The following covers the thirteen supplied sections and the [documentation home](https://apidocs.nobitex.ir/). The public checks did not use an account or exercise any private operation.

| Official section | Consequence for this project |
|---|---|
| [Getting started](https://apidocs.nobitex.ir/getting-started) | Public books are accessible without credentials. Honor documented rate limits and backoff. |
| [Margin](https://apidocs.nobitex.ir/margin_trade/معاملات-تعهدی) | Market listings, pool state, available delegation, collateral and positions are separate. The [position list](https://apidocs.nobitex.ir/margin_trade/مشاهده-لیست-موقعیت-ها) and [individual position](https://apidocs.nobitex.ir/margin_trade/مشاهده-یک-موقعیت) pages specify TRADE even for GET with API keys. A READ-only workflow must mark those observations unavailable. |
| [Spot](https://apidocs.nobitex.ir/spot_trade/معاملات-اسپات) | The [status lookup](https://apidocs.nobitex.ir/spot_trade/مشاهده-وضعیت-سفارش) searches only open orders by client ID. A missing result cannot prove an earlier order failed. Reconcile order history and fills before treating an uncertain submission as resolved. |
| [Market data](https://apidocs.nobitex.ir/market_data/اطلاعات-بازار) | Separate stats, book depth, recent trades and historical bars. The stats global section is deprecated. Do not use it as an enduring external benchmark. |
| [Internal transfers](https://apidocs.nobitex.ir/internal_transfer/انتقال-داخلی) | Distinct from transfers between the user's own margin and spot wallets. A request alone does not establish a balance change. Exclude from the research agent. |
| [Withdrawals](https://apidocs.nobitex.ir/withdraw/برداشت) | Withdrawal state and network availability are separate from market availability. No withdrawal capability is needed for research. |
| [Rial withdrawals](https://apidocs.nobitex.ir/rial-withdraw/برداشت-ریالی) | A separate bank-settlement workflow. No automatic transfer or withdrawal permission belongs in the analytics process. |
| [Referrals](https://apidocs.nobitex.ir/referral/معرفی-دوستان) | A referral link or status cannot verify a personal trading discount. Require dated fee evidence. |
| [API keys](https://apidocs.nobitex.ir/api_key/کلید-api) | [Key guide](https://apidocs.nobitex.ir/api_key/api-key-guide) separates READ, TRADE, WITHDRAW and DEPOSIT permissions. Public collection needs none. Do not expand privileges to resolve missing research data. |
| [Authentication](https://apidocs.nobitex.ir/auth/احراز-هویت) | User login and private session controls are separate from public subscriptions. No credentials were requested, changed or used. |
| [Profit and loss](https://apidocs.nobitex.ir/portfolio/سود-و-زیان) | READ-scoped summaries include weekly daily changes, weekly cumulative totals, 30-day variants and the past month's total. Check enabled status, currency, external cash flows and reporting boundaries before comparison. Retain the independent fill ledger. |
| [WebSocket](https://apidocs.nobitex.ir/websocket/وب-سوکت) | [Connection rules](https://apidocs.nobitex.ir/websocket/websocket-connection) allow 450 channels per client. 490 open two-sided pairs would already exceed one client even before trades. Subscribe selectively. Keep REST recovery and record gaps. |
| [System settings](https://apidocs.nobitex.ir/options/system-options) | Store dated price and amount precision, minimums, scales and network flags. Validate market status separately. The options catalog includes more assets than the spot screens. |

## 5. Reading the CSV

One row per base symbol from the union of the two supplied lists, spot stats, IRT/USDT books and margin list, giving **280 rows**. The wider options catalog was used for metadata only. The first two groups preserve the pasted numbers and rounded base display. `dollar_display` is the secondary UI field. The API groups normalize local quote values to toman and leave USDT values unchanged. `last_update_ms` is the raw book timestamp. `ui_2x_seen` records only the provided excerpts. Blank public margin fields indicate no record in this response. `index_id` is a catalog identifier, not a portfolio weight. A zero value, a blank, a closed market and an empty book are deliberately distinct. The file captures public observations and UI evidence, without account details or inferred personal privileges.
