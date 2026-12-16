# Phase 2A Economic Signal Verification & Placebo/CPCV Audit

**Generated (UTC):** `2026-12-16T14:22:05Z`

Read-only audit of **H1 (Local Iran Discount)** and **H2 (Global Funding & Trend Rotation)** using exact `00:00 UTC` bars, next-open fills, non-overlapping episodes, 500-shift placebos, and Purged CPCV.

## 1. Forensic Lookahead Audit (`XAUTUSDT` vs. `GC=F`, `2024-10-30..2026-11-18`)

Tests whether Part 3A's apparent edge survives switching from same-day close (`X_t`) to causal **next-day open (`open_{t+1}`)** and **non-overlapping** episodes.

| Filter | Horizon | Alignment | N (Indep) | Gross Local Ret | Net @ 55 bps | Uncond. Net | 500-Shift p |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Discount <= -1.0% | `1d` | Same-Day Close (t -> t+h) | 61 | `+69.1 bps` | `+14.1 bps` | `-47.5 bps` | `0.002` |
| Discount <= -1.0% | `1d` | Next-Day Open (t+1 -> t+1+h) | 61 | `+56.3 bps` | `+1.3 bps` | `-47.7 bps` | `0.004` |
| Discount <= -1.0% | `1d` | 24h-Delayed Close (t+1 -> t+1+h) | 61 | `+54.1 bps` | `-0.9 bps` | `-48.0 bps` | `0.012` |
| Discount <= -1.0% | `3d` | Same-Day Close (t -> t+h) | 32 | `+149.1 bps` | `+94.1 bps` | `-32.0 bps` | `0.002` |
| Discount <= -1.0% | `3d` | Next-Day Open (t+1 -> t+1+h) | 32 | `+129.9 bps` | `+74.9 bps` | `-32.5 bps` | `0.006` |
| Discount <= -1.0% | `3d` | 24h-Delayed Close (t+1 -> t+1+h) | 32 | `+103.1 bps` | `+48.1 bps` | `-32.3 bps` | `0.036` |
| Discount <= -1.0% | `7d` | Same-Day Close (t -> t+h) | 23 | `+161.4 bps` | `+106.4 bps` | `+2.6 bps` | `0.040` |
| Discount <= -1.0% | `7d` | Next-Day Open (t+1 -> t+1+h) | 23 | `+100.1 bps` | `+45.1 bps` | `+2.2 bps` | `0.238` |
| Discount <= -1.0% | `7d` | 24h-Delayed Close (t+1 -> t+1+h) | 23 | `+77.3 bps` | `+22.3 bps` | `+1.6 bps` | `0.389` |
| Discount <= -1.5% | `1d` | Same-Day Close (t -> t+h) | 25 | `+109.4 bps` | `+54.4 bps` | `-47.5 bps` | `0.002` |
| Discount <= -1.5% | `1d` | Next-Day Open (t+1 -> t+1+h) | 25 | `+89.4 bps` | `+34.4 bps` | `-47.7 bps` | `0.004` |
| Discount <= -1.5% | `1d` | 24h-Delayed Close (t+1 -> t+1+h) | 25 | `+49.0 bps` | `-6.0 bps` | `-48.0 bps` | `0.084` |
| Discount <= -1.5% | `3d` | Same-Day Close (t -> t+h) | 16 | `+237.8 bps` | `+182.8 bps` | `-32.0 bps` | `0.002` |
| Discount <= -1.5% | `3d` | Next-Day Open (t+1 -> t+1+h) | 16 | `+193.8 bps` | `+138.8 bps` | `-32.5 bps` | `0.006` |
| Discount <= -1.5% | `3d` | 24h-Delayed Close (t+1 -> t+1+h) | 16 | `+109.4 bps` | `+54.4 bps` | `-32.3 bps` | `0.078` |
| Discount <= -1.5% | `7d` | Same-Day Close (t -> t+h) | 12 | `+224.7 bps` | `+169.7 bps` | `+2.6 bps` | `0.058` |
| Discount <= -1.5% | `7d` | Next-Day Open (t+1 -> t+1+h) | 12 | `+155.4 bps` | `+100.4 bps` | `+2.2 bps` | `0.134` |
| Discount <= -1.5% | `7d` | 24h-Delayed Close (t+1 -> t+1+h) | 12 | `+82.2 bps` | `+27.2 bps` | `+1.6 bps` | `0.399` |

## 2. Hypothesis H1: Exact `00:00 UTC` Local Iran Discount (`Wallex` vs. `Binance`)

Strict **next-day open (`t+1`)** execution, non-overlapping episodes, and `Wallex volume > 0` filter.

### H1 Pair: `Wallex BTCUSDT` vs `Binance BTCUSDT` (`2019-12-19..2026-10-31`, `2491` causal days, cost `60 bps`)

| Threshold | Horizon | N (Indep) | ΔWallex Gross | -ΔBinance | Net @ Cost | Uncond. Net | 500-Shift p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<= -0.5%` | `1d` | 234 | `+204.8 bps` | `-0.1 bps` | `+144.8 bps` | `-53.2 bps` | `0.002` |
| `<= -0.5%` | `3d` | 137 | `+196.3 bps` | `-21.8 bps` | `+136.3 bps` | `-39.2 bps` | `0.006` |
| `<= -0.5%` | `7d` | 80 | `+166.5 bps` | `-5.5 bps` | `+106.5 bps` | `-10.5 bps` | `0.148` |
| `<= -1.0%` | `1d` | 171 | `+263.7 bps` | `-4.1 bps` | `+203.7 bps` | `-53.2 bps` | `0.002` |
| `<= -1.0%` | `3d` | 100 | `+281.6 bps` | `-24.6 bps` | `+221.6 bps` | `-39.2 bps` | `0.020` |
| `<= -1.0%` | `7d` | 56 | `+237.7 bps` | `+68.6 bps` | `+177.7 bps` | `-10.5 bps` | `0.088` |
| `<= -1.5%` | `1d` | 130 | `+310.3 bps` | `-22.2 bps` | `+250.3 bps` | `-53.2 bps` | `0.002` |
| `<= -1.5%` | `3d` | 82 | `+340.1 bps` | `-9.2 bps` | `+280.1 bps` | `-39.2 bps` | `0.008` |
| `<= -1.5%` | `7d` | 49 | `+317.9 bps` | `+66.0 bps` | `+257.9 bps` | `-10.5 bps` | `0.064` |
| `<= -2.0%` | `1d` | 96 | `+381.0 bps` | `-29.9 bps` | `+321.0 bps` | `-53.2 bps` | `0.002` |
| `<= -2.0%` | `3d` | 67 | `+413.9 bps` | `+26.0 bps` | `+353.9 bps` | `-39.2 bps` | `0.014` |
| `<= -2.0%` | `7d` | 43 | `+337.1 bps` | `+94.6 bps` | `+277.1 bps` | `-10.5 bps` | `0.060` |

- **Self-financing `$10k` replay (`<= -1.0%`, max 7d):** Net `+4638.2%` (CAGR `+73.8%`), Sharpe `3.22`, MaxDD `4.5%`, Trades `99`.
- **Self-financing `$10k` replay (`<= -1.5%`, max 7d):** Net `+3659.4%` (CAGR `+68.1%`), Sharpe `3.08`, MaxDD `2.2%`, Trades `80`.
- **Purged CPCV (`6` blocks, `7d` purge, 8-config grid):** Median OOS Sharpe `2.94`, OOS > 0: `100%`, **PBO: `0.15`**.

### H1 Pair: `Wallex ETHUSDT` vs `Binance ETHUSDT` (`2020-01-18..2026-10-31`, `2458` causal days, cost `60 bps`)

| Threshold | Horizon | N (Indep) | ΔWallex Gross | -ΔBinance | Net @ Cost | Uncond. Net | 500-Shift p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<= -0.5%` | `1d` | 244 | `+259.0 bps` | `-8.6 bps` | `+199.0 bps` | `-55.7 bps` | `0.002` |
| `<= -0.5%` | `3d` | 144 | `+227.7 bps` | `-52.1 bps` | `+167.7 bps` | `-46.9 bps` | `0.002` |
| `<= -0.5%` | `7d` | 83 | `+232.6 bps` | `+8.2 bps` | `+172.6 bps` | `-28.5 bps` | `0.032` |
| `<= -1.0%` | `1d` | 188 | `+331.2 bps` | `-17.3 bps` | `+271.2 bps` | `-55.7 bps` | `0.002` |
| `<= -1.0%` | `3d` | 109 | `+314.1 bps` | `-51.9 bps` | `+254.1 bps` | `-46.9 bps` | `0.006` |
| `<= -1.0%` | `7d` | 62 | `+323.1 bps` | `-23.0 bps` | `+263.1 bps` | `-28.5 bps` | `0.036` |
| `<= -1.5%` | `1d` | 152 | `+379.4 bps` | `-36.9 bps` | `+319.4 bps` | `-55.7 bps` | `0.002` |
| `<= -1.5%` | `3d` | 93 | `+384.0 bps` | `-19.4 bps` | `+324.0 bps` | `-46.9 bps` | `0.012` |
| `<= -1.5%` | `7d` | 53 | `+363.0 bps` | `+47.6 bps` | `+303.0 bps` | `-28.5 bps` | `0.042` |
| `<= -2.0%` | `1d` | 130 | `+419.0 bps` | `-52.9 bps` | `+359.0 bps` | `-55.7 bps` | `0.002` |
| `<= -2.0%` | `3d` | 85 | `+406.8 bps` | `-33.4 bps` | `+346.8 bps` | `-46.9 bps` | `0.012` |
| `<= -2.0%` | `7d` | 53 | `+349.9 bps` | `+23.7 bps` | `+289.9 bps` | `-28.5 bps` | `0.052` |

- **Self-financing `$10k` replay (`<= -1.0%`, max 7d):** Net `+21428.3%` (CAGR `+118.0%`), Sharpe `3.46`, MaxDD `11.9%`, Trades `112`.
- **Self-financing `$10k` replay (`<= -1.5%`, max 7d):** Net `+18297.8%` (CAGR `+113.1%`), Sharpe `3.44`, MaxDD `4.7%`, Trades `93`.
- **Purged CPCV (`6` blocks, `7d` purge, 8-config grid):** Median OOS Sharpe `3.06`, OOS > 0: `100%`, **PBO: `0.30`**.

### H1 Pair: `Wallex PAXGUSDT` vs `Binance PAXGUSDT` (`2022-08-03..2026-10-31`, `1551` causal days, cost `60 bps`)

| Threshold | Horizon | N (Indep) | ΔWallex Gross | -ΔBinance | Net @ Cost | Uncond. Net | 500-Shift p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<= -0.5%` | `1d` | 340 | `+45.2 bps` | `-0.3 bps` | `-14.8 bps` | `-56.7 bps` | `0.002` |
| `<= -0.5%` | `3d` | 195 | `+58.8 bps` | `+8.2 bps` | `-1.2 bps` | `-41.5 bps` | `0.012` |
| `<= -0.5%` | `7d` | 121 | `+77.4 bps` | `-34.0 bps` | `+17.4 bps` | `-19.9 bps` | `0.054` |
| `<= -1.0%` | `1d` | 178 | `+60.7 bps` | `+4.0 bps` | `+0.7 bps` | `-56.7 bps` | `0.002` |
| `<= -1.0%` | `3d` | 103 | `+87.5 bps` | `+17.4 bps` | `+27.5 bps` | `-41.5 bps` | `0.002` |
| `<= -1.0%` | `7d` | 68 | `+100.1 bps` | `-23.3 bps` | `+40.1 bps` | `-19.9 bps` | `0.056` |
| `<= -1.5%` | `1d` | 102 | `+66.5 bps` | `+7.1 bps` | `+6.5 bps` | `-56.7 bps` | `0.002` |
| `<= -1.5%` | `3d` | 66 | `+106.8 bps` | `+13.6 bps` | `+46.8 bps` | `-41.5 bps` | `0.008` |
| `<= -1.5%` | `7d` | 41 | `+166.9 bps` | `-43.7 bps` | `+106.9 bps` | `-19.9 bps` | `0.010` |
| `<= -2.0%` | `1d` | 61 | `+60.8 bps` | `+0.5 bps` | `+0.8 bps` | `-56.7 bps` | `0.002` |
| `<= -2.0%` | `3d` | 41 | `+82.9 bps` | `-10.5 bps` | `+22.9 bps` | `-41.5 bps` | `0.042` |
| `<= -2.0%` | `7d` | 33 | `+137.7 bps` | `-45.4 bps` | `+77.7 bps` | `-19.9 bps` | `0.040` |

- **Self-financing `$10k` replay (`<= -1.0%`, max 7d):** Net `+238.9%` (CAGR `+31.9%`), Sharpe `0.69`, MaxDD `34.3%`, Trades `93`.
- **Self-financing `$10k` replay (`<= -1.5%`, max 7d):** Net `+230.7%` (CAGR `+31.2%`), Sharpe `0.68`, MaxDD `34.3%`, Trades `57`.
- **Purged CPCV (`6` blocks, `7d` purge, 8-config grid):** Median OOS Sharpe `0.81`, OOS > 0: `85%`, **PBO: `0.35`**.

### H1 Pair: `Wallex XAUTUSDT` vs `Binance PAXGUSDT` (`2024-10-05..2026-10-31`, `757` causal days, cost `55 bps`)

| Threshold | Horizon | N (Indep) | ΔWallex Gross | -ΔBinance | Net @ Cost | Uncond. Net | 500-Shift p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<= -0.5%` | `1d` | 124 | `+38.7 bps` | `-11.3 bps` | `-16.3 bps` | `-49.2 bps` | `0.002` |
| `<= -0.5%` | `3d` | 71 | `+45.1 bps` | `-25.9 bps` | `-9.9 bps` | `-36.7 bps` | `0.092` |
| `<= -0.5%` | `7d` | 42 | `+61.7 bps` | `-24.1 bps` | `+6.7 bps` | `-11.5 bps` | `0.337` |
| `<= -1.0%` | `1d` | 49 | `+30.5 bps` | `-19.6 bps` | `-24.5 bps` | `-49.2 bps` | `0.076` |
| `<= -1.0%` | `3d` | 27 | `+60.3 bps` | `-65.7 bps` | `+5.3 bps` | `-36.7 bps` | `0.138` |
| `<= -1.0%` | `7d` | 18 | `+222.5 bps` | `-82.7 bps` | `+167.5 bps` | `-11.5 bps` | `0.004` |
| `<= -1.5%` | `1d` | 23 | `+72.3 bps` | `-16.4 bps` | `+17.3 bps` | `-49.2 bps` | `0.010` |
| `<= -1.5%` | `3d` | 12 | `+164.0 bps` | `-49.7 bps` | `+109.0 bps` | `-36.7 bps` | `0.012` |
| `<= -1.5%` | `7d` | 8 | `+339.8 bps` | `-89.6 bps` | `+284.8 bps` | `-11.5 bps` | `0.004` |
| `<= -2.0%` | `1d` | 10 | `+99.9 bps` | `-19.4 bps` | `+44.9 bps` | `-49.2 bps` | `0.022` |
| `<= -2.0%` | `3d` | 5 | `+276.9 bps` | `-71.4 bps` | `+221.9 bps` | `-36.7 bps` | `0.012` |
| `<= -2.0%` | `7d` | 4 | `+442.8 bps` | `-105.5 bps` | `+387.8 bps` | `-11.5 bps` | `0.008` |

- **Self-financing `$10k` replay (`<= -1.0%`, max 7d):** Net `+13.7%` (CAGR `+5.9%`), Sharpe `0.75`, MaxDD `7.7%`, Trades `19`.
- **Self-financing `$10k` replay (`<= -1.5%`, max 7d):** Net `+17.3%` (CAGR `+7.4%`), Sharpe `1.19`, MaxDD `3.6%`, Trades `9`.
- **Purged CPCV (`6` blocks, `7d` purge, 8-config grid):** Median OOS Sharpe `0.73`, OOS > 0: `75%`, **PBO: `0.70`**.

## 3. Hypothesis H2: Global Funding & Trend-Regime Rotation (`BTC <-> Gold <-> USDT`)

### 6.2-Year Global Proxy (`Binance BTC + PAXG`, `60 bps`) (`2020-08-28..2026-10-31`, `2256` days)

| Strategy | Final ($) | Net Ret | CAGR | Sharpe | Max DD | Avg Gross | Turn/yr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Static InvVol-15% (BTC + Gold) | `$23,896` | `+139.0%` | `+15.2%` | `0.97` | `25.1%` | `79%` | `5.27x` |
| Static Matched-Exp (0.89x) | `$22,628` | `+126.3%` | `+14.1%` | `1.00` | `22.7%` | `70%` | `4.66x` |
| Trend-Gated BTC + Perm Gold | `$28,152` | `+181.5%` | `+18.3%` | `1.34` | `21.5%` | `70%` | `11.11x` |
| Funding-Tilted InvVol | `$28,812` | `+188.1%` | `+18.7%` | `1.26` | `25.6%` | `78%` | `18.03x` |

- **Purged CPCV (`6` blocks, `14d` purge):** Median selected OOS Sharpe `1.55`, OOS > 0: `100%`, PBO: `0.00`.

### 2.2-Year Real Wallex (`Wallex BTC + XAUT`, `60 bps`) (`2024-08-06..2026-12-09`, `856` days)

| Strategy | Final ($) | Net Ret | CAGR | Sharpe | Max DD | Avg Gross | Turn/yr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Static InvVol-15% (BTC + Gold) | `$11,693` | `+16.9%` | `+6.9%` | `0.48` | `29.0%` | `61%` | `4.43x` |
| Static Matched-Exp (0.84x) | `$11,443` | `+14.4%` | `+5.9%` | `0.48` | `24.8%` | `51%` | `3.61x` |
| Trend-Gated BTC + Perm Gold | `$13,874` | `+38.7%` | `+15.0%` | `1.11` | `14.4%` | `51%` | `10.21x` |
| Funding-Tilted InvVol | `$14,891` | `+48.9%` | `+18.5%` | `1.22` | `15.1%` | `57%` | `16.08x` |

- **Purged CPCV (`6` blocks, `14d` purge):** Median selected OOS Sharpe `1.17`, OOS > 0: `100%`, PBO: `0.05`.
