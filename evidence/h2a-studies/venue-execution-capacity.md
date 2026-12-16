# Lean `$10,000` Economic Go/No-Go Study (`BTC`, `ETH`, `XAUT`, `PAXG`, `USDT`)

**Generated (UTC):** `2026-12-16T14:18:33Z`

Read-only evaluation on local Wallex (`market.db`), Nobitex (`multi_venue_quotes.sqlite3`), and Yahoo `GC=F` (`GC_F.json`) before committing engineering time to new frameworks or margin engines.

## 1. Staggered L5 Order-Book Capacity & Walk Cost (`$100`, `$250`, `$500`)

- Sampled on a fixed **15-minute UTC grid** (backward as-of within `<= 300s`), walking displayed L5 levels on **both** buy & sell sides.
- Base fees: Wallex USDT `26 bps` RT (`60 bps` TMN); Nobitex USDT `26 bps` base / `18.2 bps` `-30%` tier (`50 bps` / `35 bps` TMN).

| Venue | Symbol | Grid Window | Slice | Both-Side Fill Rate | Med RT Cost (Base) | P90 RT Cost (Base) | Med RT (-30% Tier) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Wallex | `BTCUSDT` | 9d (`865`) | `$100` | 482/865 (`55.7%`) | `59.4 bps` | `113.0 bps` | n/a |
| Wallex | `BTCUSDT` | 9d (`865`) | `$250` | 471/865 (`54.5%`) | `61.7 bps` | `125.1 bps` | n/a |
| Wallex | `BTCUSDT` | 9d (`865`) | `$500` | 393/865 (`45.4%`) | `63.6 bps` | `125.9 bps` | n/a |
| Wallex | `ETHUSDT` | 9d (`865`) | `$100` | 462/865 (`53.4%`) | `61.9 bps` | `121.5 bps` | n/a |
| Wallex | `ETHUSDT` | 9d (`865`) | `$250` | 415/865 (`48.0%`) | `63.6 bps` | `144.6 bps` | n/a |
| Wallex | `ETHUSDT` | 9d (`865`) | `$500` | 292/865 (`33.8%`) | `73.3 bps` | `200.3 bps` | n/a |
| Wallex | `XAUTUSDT` | 9d (`865`) | `$100` | 477/865 (`55.1%`) | `51.2 bps` | `71.6 bps` | n/a |
| Wallex | `XAUTUSDT` | 9d (`865`) | `$250` | 464/865 (`53.6%`) | `53.2 bps` | `74.6 bps` | n/a |
| Wallex | `XAUTUSDT` | 9d (`865`) | `$500` | 415/865 (`48.0%`) | `54.0 bps` | `77.1 bps` | n/a |
| Wallex | `PAXGUSDT` | 9d (`865`) | `$100` | `0/865 (0.0%)` | n/a | n/a | n/a |
| Wallex | `PAXGUSDT` | 9d (`865`) | `$250` | `0/865 (0.0%)` | n/a | n/a | n/a |
| Wallex | `PAXGUSDT` | 9d (`865`) | `$500` | `0/865 (0.0%)` | n/a | n/a | n/a |
| Wallex | `USDTTMN` | 9d (`865`) | `$100` | 448/865 (`51.8%`) | `67.4 bps` | `102.9 bps` | n/a |
| Wallex | `USDTTMN` | 9d (`865`) | `$250` | 385/865 (`44.5%`) | `70.0 bps` | `112.2 bps` | n/a |
| Wallex | `USDTTMN` | 9d (`865`) | `$500` | 314/865 (`36.3%`) | `69.0 bps` | `101.9 bps` | n/a |
| Wallex | `SLVONUSDT` | 9d (`865`) | `$100` | 359/865 (`41.5%`) | `164.5 bps` | `240.8 bps` | n/a |
| Wallex | `SLVONUSDT` | 9d (`865`) | `$250` | 193/865 (`22.3%`) | `166.7 bps` | `243.9 bps` | n/a |
| Wallex | `SLVONUSDT` | 9d (`865`) | `$500` | 85/865 (`9.8%`) | `181.0 bps` | `232.2 bps` | n/a |
| Wallex | `USOONUSDT` | 9d (`865`) | `$100` | 441/865 (`51.0%`) | `137.0 bps` | `220.2 bps` | n/a |
| Wallex | `USOONUSDT` | 9d (`865`) | `$250` | 391/865 (`45.2%`) | `158.9 bps` | `241.1 bps` | n/a |
| Wallex | `USOONUSDT` | 9d (`865`) | `$500` | 321/865 (`37.1%`) | `166.8 bps` | `256.1 bps` | n/a |
| Wallex | `COPXONUSDT` | 9d (`865`) | `$100` | 252/865 (`29.1%`) | `226.1 bps` | `311.7 bps` | n/a |
| Wallex | `COPXONUSDT` | 9d (`865`) | `$250` | 103/865 (`11.9%`) | `226.4 bps` | `309.0 bps` | n/a |
| Wallex | `COPXONUSDT` | 9d (`865`) | `$500` | 52/865 (`6.0%`) | `213.3 bps` | `311.5 bps` | n/a |
| Nobitex | `BTCUSDT` | 2133 slots | `$100` | 1211/2133 (`56.8%`) | `37.6 bps` | `47.5 bps` | `29.8 bps` |
| Nobitex | `BTCUSDT` | 2133 slots | `$250` | 1160/2133 (`54.4%`) | `38.8 bps` | `48.4 bps` | `31.0 bps` |
| Nobitex | `BTCUSDT` | 2133 slots | `$500` | 1053/2133 (`49.4%`) | `39.6 bps` | `49.5 bps` | `31.8 bps` |
| Nobitex | `ETHUSDT` | 2133 slots | `$100` | 1204/2133 (`56.4%`) | `40.9 bps` | `49.5 bps` | `33.1 bps` |
| Nobitex | `ETHUSDT` | 2133 slots | `$250` | 1164/2133 (`54.6%`) | `41.9 bps` | `50.7 bps` | `34.1 bps` |
| Nobitex | `ETHUSDT` | 2133 slots | `$500` | 1037/2133 (`48.6%`) | `43.2 bps` | `52.6 bps` | `35.4 bps` |
| Nobitex | `XAUTUSDT` | 2133 slots | `$100` | 1169/2133 (`54.8%`) | `41.1 bps` | `51.6 bps` | `33.3 bps` |
| Nobitex | `XAUTUSDT` | 2133 slots | `$250` | 1082/2133 (`50.7%`) | `42.8 bps` | `53.9 bps` | `35.0 bps` |
| Nobitex | `XAUTUSDT` | 2133 slots | `$500` | 882/2133 (`41.4%`) | `44.3 bps` | `55.6 bps` | `36.5 bps` |
| Nobitex | `PAXGUSDT` | 2133 slots | `$100` | 1178/2133 (`55.2%`) | `46.4 bps` | `58.2 bps` | `38.6 bps` |
| Nobitex | `PAXGUSDT` | 2133 slots | `$250` | 1128/2133 (`52.9%`) | `51.3 bps` | `63.6 bps` | `43.5 bps` |
| Nobitex | `PAXGUSDT` | 2133 slots | `$500` | 973/2133 (`45.6%`) | `56.3 bps` | `69.6 bps` | `48.5 bps` |
| Nobitex | `USDTTMN` | 2133 slots | `$100` | 1184/2133 (`55.5%`) | `55.0 bps` | `67.7 bps` | `40.0 bps` |
| Nobitex | `USDTTMN` | 2133 slots | `$250` | 1114/2133 (`52.2%`) | `55.8 bps` | `67.8 bps` | `40.8 bps` |
| Nobitex | `USDTTMN` | 2133 slots | `$500` | 960/2133 (`45.0%`) | `56.8 bps` | `67.8 bps` | `41.8 bps` |

## 2. Multi-Year `$10,000` Core Spot Portfolio Replay (Wallex `1d` Bars, Next-Open Execution)

- Common span across `BTCUSDT`, `ETHUSDT`, `XAUTUSDT`: **`2024-08-06` .. `2026-12-09`** (`856` daily bars).
- Decision at close `t`, executed at **next-day open `t+1`** (no lookahead). Monthly rebalance uses a `5%` drift band.

### Cost Scenario: `45 bps` Round-Trip

| Strategy | Final ($) | Net Ret | CAGR | Ann. Profit | Sharpe | Max DD | Avg Gross | Turn/yr | Cost ($) | By Year |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Idle USDT (0%) | `$10,000` | `+0.0%` | `+0.0%` | `$+0` | `0.00` | `0.0%` | `0%` | `0.00x` | `$0` | 2024:+0%, 2025:+0%, 2026:+0% |
| Buy & Hold BTCUSDT | `$8,656` | `-13.4%` | `-6.0%` | `$-574` | `0.09` | `64.6%` | `100%` | `0.43x` | `$22` | 2024:+67%, 2025:-6%, 2026:-45% |
| Buy & Hold XAUTUSDT (Gold) | `$15,585` | `+55.9%` | `+20.9%` | `$+2,386` | `0.84` | `35.9%` | `100%` | `0.43x` | `$22` | 2024:+9%, 2025:+66%, 2026:-13% |
| 50/50 BTC + XAUT (Monthly 5% band) | `$11,173` | `+11.7%` | `+4.9%` | `$+501` | `0.31` | `41.1%` | `92%` | `4.45x` | `$234` | 2024:+25%, 2025:+27%, 2026:-29% |
| InvVol-15% BTC + XAUT | `$11,763` | `+17.6%` | `+7.2%` | `$+753` | `0.50` | `28.9%` | `61%` | `4.45x` | `$234` | 2024:+10%, 2025:+30%, 2026:-18% |
| InvVol-15% BTC + ETH + XAUT | `$10,782` | `+7.8%` | `+3.3%` | `$+334` | `0.28` | `29.0%` | `52%` | `3.99x` | `$210` | 2024:+11%, 2025:+20%, 2026:-20% |
| Downside-Scaled BTC + XAUT | `$11,668` | `+16.7%` | `+6.8%` | `$+713` | `0.49` | `28.9%` | `58%` | `5.08x` | `$267` | 2024:+10%, 2025:+30%, 2026:-18% |
| Static Matched-Exp (0.95x InvVol) | `$11,687` | `+16.9%` | `+6.9%` | `$+720` | `0.50` | `27.6%` | `58%` | `4.18x` | `$220` | 2024:+10%, 2025:+29%, 2026:-17% |

### Cost Scenario: `65 bps` Round-Trip

| Strategy | Final ($) | Net Ret | CAGR | Ann. Profit | Sharpe | Max DD | Avg Gross | Turn/yr | Cost ($) | By Year |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Idle USDT (0%) | `$10,000` | `+0.0%` | `+0.0%` | `$+0` | `0.00` | `0.0%` | `0%` | `0.00x` | `$0` | 2024:+0%, 2025:+0%, 2026:+0% |
| Buy & Hold BTCUSDT | `$8,647` | `-13.5%` | `-6.0%` | `$-578` | `0.09` | `64.6%` | `100%` | `0.43x` | `$32` | 2024:+67%, 2025:-6%, 2026:-45% |
| Buy & Hold XAUTUSDT (Gold) | `$15,570` | `+55.7%` | `+20.8%` | `$+2,379` | `0.84` | `35.9%` | `100%` | `0.43x` | `$32` | 2024:+8%, 2025:+66%, 2026:-13% |
| 50/50 BTC + XAUT (Monthly 5% band) | `$11,090` | `+10.9%` | `+4.5%` | `$+466` | `0.30` | `41.3%` | `92%` | `4.42x` | `$337` | 2024:+25%, 2025:+26%, 2026:-30% |
| InvVol-15% BTC + XAUT | `$11,670` | `+16.7%` | `+6.8%` | `$+713` | `0.48` | `29.1%` | `61%` | `4.43x` | `$337` | 2024:+10%, 2025:+30%, 2026:-18% |
| InvVol-15% BTC + ETH + XAUT | `$10,701` | `+7.0%` | `+2.9%` | `$+299` | `0.26` | `29.3%` | `52%` | `3.97x` | `$302` | 2024:+11%, 2025:+20%, 2026:-20% |
| Downside-Scaled BTC + XAUT | `$11,563` | `+15.6%` | `+6.4%` | `$+668` | `0.47` | `29.1%` | `58%` | `5.05x` | `$385` | 2024:+10%, 2025:+29%, 2026:-19% |
| Static Matched-Exp (0.95x InvVol) | `$11,599` | `+16.0%` | `+6.5%` | `$+683` | `0.48` | `27.8%` | `58%` | `4.16x` | `$317` | 2024:+10%, 2025:+28%, 2026:-18% |

### Cost Scenario: `100 bps` Round-Trip

| Strategy | Final ($) | Net Ret | CAGR | Ann. Profit | Sharpe | Max DD | Avg Gross | Turn/yr | Cost ($) | By Year |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Idle USDT (0%) | `$10,000` | `+0.0%` | `+0.0%` | `$+0` | `0.00` | `0.0%` | `0%` | `0.00x` | `$0` | 2024:+0%, 2025:+0%, 2026:+0% |
| Buy & Hold BTCUSDT | `$8,632` | `-13.7%` | `-6.1%` | `$-584` | `0.09` | `64.6%` | `100%` | `0.43x` | `$50` | 2024:+66%, 2025:-6%, 2026:-45% |
| Buy & Hold XAUTUSDT (Gold) | `$15,542` | `+55.4%` | `+20.7%` | `$+2,368` | `0.83` | `35.9%` | `100%` | `0.43x` | `$50` | 2024:+8%, 2025:+66%, 2026:-13% |
| 50/50 BTC + XAUT (Monthly 5% band) | `$10,946` | `+9.5%` | `+3.9%` | `$+404` | `0.28` | `41.6%` | `92%` | `4.39x` | `$513` | 2024:+24%, 2025:+26%, 2026:-30% |
| InvVol-15% BTC + XAUT | `$11,509` | `+15.1%` | `+6.2%` | `$+644` | `0.44` | `29.4%` | `61%` | `4.40x` | `$514` | 2024:+10%, 2025:+29%, 2026:-19% |
| InvVol-15% BTC + ETH + XAUT | `$10,560` | `+5.6%` | `+2.4%` | `$+239` | `0.22` | `29.7%` | `52%` | `3.95x` | `$462` | 2024:+11%, 2025:+19%, 2026:-20% |
| Downside-Scaled BTC + XAUT | `$11,383` | `+13.8%` | `+5.7%` | `$+591` | `0.43` | `29.5%` | `58%` | `5.01x` | `$587` | 2024:+10%, 2025:+28%, 2026:-19% |
| Static Matched-Exp (0.95x InvVol) | `$11,446` | `+14.5%` | `+5.9%` | `$+618` | `0.44` | `28.1%` | `58%` | `4.14x` | `$484` | 2024:+9%, 2025:+28%, 2026:-18% |

## 3. `XAUT` Local Discount -> Future Local Selling Bid Test ("Which Leg Moves?")

Tests whether buying local `XAUT` at a discount vs. reference earns net USDT when exiting at the **future local price** (not merely gap closure from reference falling).

### 3A. Historical Daily `XAUTUSDT` vs `Global Gold Futures (GC=F)` (`2024-10-30..2026-11-18`, `517` causal days)

| Signal Filter | Horizon | N | Gap Change (`d_{t+h}-d_t`) | Gross Local Exit (`X_{t+h}/X_t-1`) | Net @ 55 bps | Net @ 77 bps | Uncond. Net @ 55 bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cheapest Decile | `1d` | 52 | `+76.4 bps` | `+79.1 bps` | `+24.1 bps` | `+2.1 bps` | `-48.1 bps` |
| Cheapest Decile | `3d` | 52 | `+106.5 bps` | `+171.3 bps` | `+116.3 bps` | `+94.3 bps` | `-32.8 bps` |
| Cheapest Decile | `7d` | 52 | `+139.9 bps` | `+293.7 bps` | `+238.7 bps` | `+216.7 bps` | `+0.6 bps` |
| Cheapest Decile | `14d` | 52 | `+159.8 bps` | `+316.2 bps` | `+261.2 bps` | `+239.2 bps` | `+67.2 bps` |
| Discount <= -1.0% | `1d` | 61 | `+67.9 bps` | `+69.1 bps` | `+14.1 bps` | `-7.9 bps` | `-48.1 bps` |
| Discount <= -1.0% | `3d` | 61 | `+94.5 bps` | `+154.3 bps` | `+99.3 bps` | `+77.3 bps` | `-32.8 bps` |
| Discount <= -1.0% | `7d` | 61 | `+125.2 bps` | `+268.1 bps` | `+213.1 bps` | `+191.1 bps` | `+0.6 bps` |
| Discount <= -1.0% | `14d` | 61 | `+150.1 bps` | `+300.3 bps` | `+245.3 bps` | `+223.3 bps` | `+67.2 bps` |
| Discount <= -1.5% | `1d` | 25 | `+99.7 bps` | `+109.4 bps` | `+54.4 bps` | `+32.4 bps` | `-48.1 bps` |
| Discount <= -1.5% | `3d` | 25 | `+163.2 bps` | `+178.3 bps` | `+123.3 bps` | `+101.3 bps` | `-32.8 bps` |
| Discount <= -1.5% | `7d` | 25 | `+184.3 bps` | `+281.5 bps` | `+226.5 bps` | `+204.5 bps` | `+0.6 bps` |
| Discount <= -1.5% | `14d` | 25 | `+232.3 bps` | `+272.8 bps` | `+217.8 bps` | `+195.8 bps` | `+67.2 bps` |
| Discount <= -2.0% | `1d` | 13 | `+174.4 bps` | `+120.8 bps` | `+65.8 bps` | `+43.8 bps` | `-48.1 bps` |
| Discount <= -2.0% | `3d` | 13 | `+239.3 bps` | `+133.9 bps` | `+78.9 bps` | `+56.9 bps` | `-32.8 bps` |
| Discount <= -2.0% | `7d` | 13 | `+240.3 bps` | `+33.5 bps` | `-21.5 bps` | `-43.5 bps` | `+0.6 bps` |
| Discount <= -2.0% | `14d` | 13 | `+282.8 bps` | `+108.7 bps` | `+53.7 bps` | `+31.7 bps` | `+67.2 bps` |

### 3A. Historical Daily `XAUTUSDT` vs `Wallex PAXGUSDT` (`2024-10-05..2026-12-09`, `796` causal days)

| Signal Filter | Horizon | N | Gap Change (`d_{t+h}-d_t`) | Gross Local Exit (`X_{t+h}/X_t-1`) | Net @ 55 bps | Net @ 77 bps | Uncond. Net @ 55 bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cheapest Decile | `1d` | 80 | `+109.8 bps` | `-25.2 bps` | `-80.2 bps` | `-102.2 bps` | `-50.0 bps` |
| Cheapest Decile | `3d` | 80 | `+145.4 bps` | `-5.8 bps` | `-60.8 bps` | `-82.8 bps` | `-39.7 bps` |
| Cheapest Decile | `7d` | 80 | `+207.8 bps` | `+69.0 bps` | `+14.0 bps` | `-8.0 bps` | `-19.2 bps` |
| Cheapest Decile | `14d` | 80 | `+185.6 bps` | `+85.6 bps` | `+30.6 bps` | `+8.6 bps` | `+12.4 bps` |
| Discount <= -1.0% | `1d` | 146 | `+100.4 bps` | `-13.1 bps` | `-68.1 bps` | `-90.1 bps` | `-50.0 bps` |
| Discount <= -1.0% | `3d` | 146 | `+126.7 bps` | `+13.3 bps` | `-41.7 bps` | `-63.7 bps` | `-39.7 bps` |
| Discount <= -1.0% | `7d` | 146 | `+169.2 bps` | `+42.6 bps` | `-12.4 bps` | `-34.4 bps` | `-19.2 bps` |
| Discount <= -1.0% | `14d` | 146 | `+156.1 bps` | `+66.0 bps` | `+11.0 bps` | `-11.0 bps` | `+12.4 bps` |
| Discount <= -1.5% | `1d` | 87 | `+111.0 bps` | `-24.9 bps` | `-79.9 bps` | `-101.9 bps` | `-50.0 bps` |
| Discount <= -1.5% | `3d` | 87 | `+140.5 bps` | `-12.3 bps` | `-67.3 bps` | `-89.3 bps` | `-39.7 bps` |
| Discount <= -1.5% | `7d` | 87 | `+196.2 bps` | `+59.6 bps` | `+4.6 bps` | `-17.4 bps` | `-19.2 bps` |
| Discount <= -1.5% | `14d` | 87 | `+180.1 bps` | `+72.8 bps` | `+17.8 bps` | `-4.2 bps` | `+12.4 bps` |
| Discount <= -2.0% | `1d` | 44 | `+123.9 bps` | `-19.3 bps` | `-74.3 bps` | `-96.3 bps` | `-50.0 bps` |
| Discount <= -2.0% | `3d` | 44 | `+141.5 bps` | `-0.9 bps` | `-55.9 bps` | `-77.9 bps` | `-39.7 bps` |
| Discount <= -2.0% | `7d` | 44 | `+232.8 bps` | `+102.1 bps` | `+47.1 bps` | `+25.1 bps` | `-19.2 bps` |
| Discount <= -2.0% | `14d` | 44 | `+210.2 bps` | `+80.3 bps` | `+25.3 bps` | `+3.3 bps` | `+12.4 bps` |

### 3B. Live Paired Wallex vs. Nobitex `XAUTUSDT` (2026-11-24..2026-12-09)
- Aligned pairs (`<= 60s` skew): **`7490`** · Wallex ask < Nobitex bid: `939` · Nobitex ask < Wallex bid: `1231`.
- Wallex vs Nobitex `XAUTUSDT` 10th-percentile discount threshold: `-18.8 bps`.

| Condition | Horizon | N | Same-Venue Wallex Exit (`bid_{t+h}/ask_t - 1 - 26bps`) | Unconditional Wallex Exit |
| --- | ---: | ---: | ---: | ---: |
| Wallex cheapest decile | `1h` | 694 | `-37.2 bps` | `-47.5 bps` |
| Wallex cheapest decile | `4h` | 527 | `-28.3 bps` | `-43.3 bps` |
| Wallex cheapest decile | `12h` | 586 | `-0.4 bps` | `-27.5 bps` |
| Wallex cheapest decile | `24h` | 557 | `+37.9 bps` | `+2.7 bps` |

## 4. Nobitex Liquidity Pools & `تعهدی` Margin Hurdle Screen

### 4A. Nobitex Liquidity Pool Yields (`venue_liquidity_pools`)

| Currency | Samples | Latest APR | Median APR | Latest Util % | Latest Capacity |
| --- | ---: | ---: | ---: | ---: | ---: |
| `USDT` | 1389 | `2.64%` | `2.64%` | `93.2%` | `7,000,000.00` |
| `BTC` | 1389 | `3.78%` | `3.78%` | `100.0%` | `40.00` |
| `ETH` | 1389 | `4.16%` | `4.16%` | `100.0%` | `450.00` |
| `XAUT` | 1389 | `2.18%` | `2.18%` | `100.0%` | `100.00` |
| `SOL` | 1389 | `2.28%` | `2.28%` | `100.0%` | `6,000.00` |
| `DOT` | 1389 | `21.11%` | `21.11%` | `100.0%` | `20,000.00` |
| `T` | 1389 | `16.23%` | `16.23%` | `100.0%` | `200,000.00` |
| `DEXE` | 1389 | `9.21%` | `9.21%` | `90.7%` | `50,000.00` |
| `PUMP` | 1389 | `9.12%` | `9.12%` | `100.0%` | `6,000,000.00` |
| `XRP` | 1389 | `6.87%` | `6.87%` | `91.2%` | `280,000.00` |
| `DOGS` | 1389 | `6.81%` | `6.81%` | `81.3%` | `2,500,000,000.00` |
| `API3` | 1389 | `6.80%` | `6.80%` | `100.0%` | `8,000.00` |
| `GRAM` | 1389 | `6.59%` | `6.59%` | `70.2%` | `20,000.00` |

### 4B. `تعهدی` Margin Analytical Break-Even Hurdle (Before Building Margin Engine)

Using Part 1 actual `$250`-slice L5 round-trip execution costs + public position fees:

| Venue & Pair | `$250` RT Walk Cost | Position Fee (RT) | Total 1x Short Hurdle | 2x L/S Pair-Trade Hurdle | Note |
| --- | ---: | ---: | ---: | ---: | --- |
| Nobitex `BTCUSDT` | `38.8 bps` | `10 bps` (`5/side`) | **`48.8 bps`** | **`97.6 bps`** | Plus renewal fee + pool availability |
| Wallex `BTCUSDT` | `61.7 bps` | `~35 bps` + `0.09%/d` | **`96.7 bps` + `32.85%/yr`** | **`193.3 bps` + carry** | 21d forced reopen |
| Nobitex `ETHUSDT` | `41.9 bps` | `10 bps` (`5/side`) | **`51.9 bps`** | **`103.7 bps`** | Plus renewal fee + pool availability |
| Wallex `ETHUSDT` | `63.6 bps` | `~35 bps` + `0.09%/d` | **`98.6 bps` + `32.85%/yr`** | **`197.1 bps` + carry** | 21d forced reopen |
| Nobitex `XAUTUSDT` | `42.8 bps` | `10 bps` (`5/side`) | **`52.8 bps`** | **`105.6 bps`** | Plus renewal fee + pool availability |
| Wallex `XAUTUSDT` | `53.2 bps` | `~35 bps` + `0.09%/d` | **`88.2 bps` + `32.85%/yr`** | **`176.3 bps` + carry** | 21d forced reopen |

- **Engineering verdict:** Do **NOT** build the 9–16 day dual-venue margin simulation engine (`P2.1/P2.2`) until a spot/signal hypothesis first proves it can beat `45–65 bps` (spot) and `55–110 bps` (hedged/short) with real capacity.
