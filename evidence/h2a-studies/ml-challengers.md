# Phase 3: Earn-Your-Complexity ML, Volatility & Convex Optimizer Audit

**Generated (UTC):** `2026-12-16T14:51:47Z`
**Primary Proxy Sample:** `Binance BTCUSDT + PAXGUSDT` (`2020-08-28..2026-10-31`, `2256` days)
**Breadth Basket (`9` coins >= 2020-08):** `BTCUSDT, ETHUSDT, BNBUSDT, XRPUSDT, ADAUSDT, LINKUSDT, LTCUSDT, DOGEUSDT, TRXUSDT`
**Expanding Ridge Folds (14d purge gap):** `2022(n_tr=377,s_hat=0.318), 2023(n_tr=742,s_hat=0.313), 2024(n_tr=1107,s_hat=0.261), 2025(n_tr=1473,s_hat=0.199), 2026(n_tr=1838,s_hat=0.188)`
**Expanding HGBT Folds (14d purge gap):** `2022(n_tr=377,s_hat=0.610), 2023(n_tr=742,s_hat=0.472), 2024(n_tr=1107,s_hat=0.359), 2025(n_tr=1473,s_hat=0.244), 2026(n_tr=1838,s_hat=0.247)`

## 1. Baseline Verification & 5-Year Expanding OOS Comparison (`2022–2026`, `65 bps` RT)

- **Baseline H2A Check:** Full-period Sharpe = **`1.33`** (Phase 2B target `~1.33`), OOS `2022–2026` Sharpe = **`1.26`** (Phase 2B target `1.26`).

| Strategy | Full Sharpe | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr | Placebo Mean | Placebo `p` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Static InvVol-15%` | `0.97` | `+14.6%` | `0.93` | `25.2%` | `-16.4%` | `5.3x` | `0.93` | `1.000` |
| `Baseline H2A (MA50, CC)` | `1.33` | `+17.1%` | `1.26` | `21.6%` | `-12.5%` | `11.0x` | `0.89` | `0.018` |
| `H2A-Smooth (MA30/50/75/100)` | `1.19` | `+16.1%` | `1.22` | `20.0%` | `-10.0%` | `8.4x` | `0.93` | `0.022` |
| `H2A-Smooth (MA20/50/100)` | `1.17` | `+15.5%` | `1.18` | `20.8%` | `-10.5%` | `10.1x` | `0.90` | `0.020` |
| `H2A-YangZhang (MA50, YZ)` | `1.35` | `+15.5%` | `1.25` | `17.5%` | `-11.3%` | `10.2x` | `0.86` | `0.020` |
| `H2A-DownsideVol (MA50, DS)` | `1.25` | `+17.8%` | `1.12` | `24.7%` | `-13.5%` | `13.3x` | `0.80` | `0.020` |
| `H2A-Smooth+YangZhang` | `1.23` | `+14.7%` | `1.21` | `15.9%` | `-8.9%` | `8.1x` | `0.91` | `0.034` |
| `Phase3-Ridge (Smooth, OOS)` | `0.81` | `+13.4%` | `0.96` | `20.3%` | `-9.6%` | `6.3x` | `0.96` | `0.459` |
| `Phase3-Ridge (Binary, OOS)` | `0.72` | `+12.2%` | `0.86` | `22.8%` | `-10.1%` | `11.1x` | `0.81` | `0.385` |
| `Phase3-HGBT (Smooth, OOS)` | `0.75` | `+12.4%` | `0.90` | `23.7%` | `-13.9%` | `7.5x` | `0.92` | `0.529` |
| `Phase3-HGBT (Binary, OOS)` | `0.53` | `+8.7%` | `0.63` | `23.8%` | `-12.5%` | `10.2x` | `0.81` | `0.844` |

## 2. Real-Venue Wallex Transfer Test (`BTCUSDT + XAUTUSDT`, `65 bps` RT)

Zero Wallex training: Binance-trained Ridge/HGBT gates applied directly to Wallex `1d` OHLCV (`2024-08-06..2026-10-31`, `817` days).

| Strategy | CAGR | Sharpe | MaxDD | Avg Gross | Turn/yr |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Static InvVol-15%` | `+13.9%` | `0.88` | `21.8%` | `61%` | `4.3x` |
| `Baseline H2A (MA50, CC)` | `+16.8%` | `1.23` | `14.5%` | `52%` | `10.4x` |
| `H2A-Smooth (MA30/50/75/100)` | `+15.3%` | `1.16` | `13.9%` | `51%` | `8.1x` |
| `H2A-YangZhang (MA50, YZ)` | `+12.2%` | `1.13` | `11.5%` | `41%` | `8.7x` |
| `H2A-DownsideVol (MA50, DS)` | `+25.3%` | `1.33` | `18.9%` | `69%` | `14.4x` |
| `H2A-Smooth+YangZhang` | `+11.0%` | `1.08` | `10.6%` | `40%` | `6.4x` |
| `Phase3-Ridge (Smooth, Xfer)` | `+11.3%` | `0.81` | `20.6%` | `56%` | `7.6x` |
| `Phase3-Ridge (Binary, Xfer)` | `+10.7%` | `0.74` | `21.0%` | `58%` | `13.3x` |
| `Phase3-HGBT (Smooth, Xfer)` | `+14.7%` | `1.02` | `18.6%` | `55%` | `10.2x` |
| `Phase3-HGBT (Binary, Xfer)` | `+9.5%` | `0.66` | `23.7%` | `57%` | `13.9x` |

### Full Wallex Horizon (`2024-08-06..2026-12-09`, `856` days, Zero-Fit Variants)

| Strategy | CAGR | Sharpe | MaxDD | Turn/yr |
| --- | ---: | ---: | ---: | ---: |
| `Static InvVol-15%` | `+6.8%` | `0.48` | `29.1%` | `4.4x` |
| `Baseline H2A (MA50, CC)` | `+14.8%` | `1.10` | `14.5%` | `10.2x` |
| `H2A-Smooth (MA30/50/75/100)` | `+13.3%` | `1.03` | `15.6%` | `8.0x` |
| `H2A-YangZhang (MA50, YZ)` | `+10.6%` | `0.98` | `12.0%` | `8.5x` |
| `H2A-Smooth+YangZhang` | `+9.5%` | `0.92` | `13.0%` | `6.3x` |

## 3. 2×2 Allocator Attribution (`Simple 5% Deadband` vs `Convex L1 Optimizer`, OOS `2022–2026`)

Comparing `Baseline H2A` and top OOS challenger `H2A-YangZhang (MA50, YZ)` across `65 bps` (Wallex) and `45 bps` (Nobitex) RT costs.

| Signal | Allocator | Cost (RT) | OOS CAGR | OOS Sharpe | OOS MaxDD | Turn/yr |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `Baseline H2A` | `Simple 5% Deadband` | `65 bps` | `+17.1%` | `1.26` | `21.6%` | `11.0x` |
| `Baseline H2A` | `Convex L1 (H=14d)` | `65 bps` | `+3.1%` | `0.56` | `8.3%` | `0.2x` |
| `Baseline H2A` | `Convex L1 (H=30d)` | `65 bps` | `+5.5%` | `0.73` | `13.1%` | `1.4x` |
| `Baseline H2A` | `Simple 5% Deadband` | `45 bps` | `+17.8%` | `1.31` | `21.3%` | `11.3x` |
| `Baseline H2A` | `Convex L1 (H=14d)` | `45 bps` | `+2.5%` | `0.49` | `8.4%` | `0.5x` |
| `Baseline H2A` | `Convex L1 (H=30d)` | `45 bps` | `+10.1%` | `1.05` | `14.0%` | `2.8x` |
| `H2A-YangZhang (MA50, YZ)` | `Simple 5% Deadband` | `65 bps` | `+15.5%` | `1.25` | `17.5%` | `10.2x` |
| `H2A-YangZhang (MA50, YZ)` | `Convex L1 (H=14d)` | `65 bps` | `+3.8%` | `0.66` | `7.8%` | `0.2x` |
| `H2A-YangZhang (MA50, YZ)` | `Convex L1 (H=30d)` | `65 bps` | `+5.7%` | `0.77` | `12.6%` | `1.6x` |
| `H2A-YangZhang (MA50, YZ)` | `Simple 5% Deadband` | `45 bps` | `+16.2%` | `1.30` | `17.2%` | `10.4x` |
| `H2A-YangZhang (MA50, YZ)` | `Convex L1 (H=14d)` | `45 bps` | `+4.1%` | `0.73` | `8.3%` | `0.5x` |
| `H2A-YangZhang (MA50, YZ)` | `Convex L1 (H=30d)` | `45 bps` | `+8.4%` | `0.98` | `12.0%` | `2.9x` |

## 4. `$10,000` Risk / Return Frontier (OOS `2022–2026`, `~4.8 yrs`)

| Strategy | Vol Target | Cost (RT) | OOS Final `$10k` | OOS CAGR | Ann. `$` Profit | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Baseline H2A (MA50, CC)` | `15%` | `45 bps` | `$22,081` | `+17.8%` | `$+1,781/yr` | `1.31` | `21.3%` | `-12.1%` | `11.3x` |
| `Baseline H2A (MA50, CC)` | `15%` | `65 bps` | `$21,422` | `+17.1%` | `$+1,708/yr` | `1.26` | `21.6%` | `-12.5%` | `11.0x` |
| `Baseline H2A (MA50, CC)` | `15%` | `100 bps` | `$20,315` | `+15.8%` | `$+1,580/yr` | `1.18` | `22.0%` | `-13.2%` | `10.6x` |
| `Baseline H2A (MA50, CC)` | `20%` | `45 bps` | `$23,726` | `+19.6%` | `$+1,958/yr` | `1.26` | `23.0%` | `-11.6%` | `12.9x` |
| `Baseline H2A (MA50, CC)` | `20%` | `65 bps` | `$23,002` | `+18.8%` | `$+1,881/yr` | `1.22` | `23.2%` | `-12.0%` | `12.6x` |
| `Baseline H2A (MA50, CC)` | `20%` | `100 bps` | `$21,786` | `+17.5%` | `$+1,749/yr` | `1.15` | `23.6%` | `-12.7%` | `12.1x` |
| `Baseline H2A (MA50, CC)` | `25%` | `45 bps` | `$24,026` | `+19.9%` | `$+1,989/yr` | `1.23` | `23.0%` | `-11.3%` | `13.1x` |
| `Baseline H2A (MA50, CC)` | `25%` | `65 bps` | `$23,303` | `+19.1%` | `$+1,913/yr` | `1.19` | `23.3%` | `-11.7%` | `12.8x` |
| `Baseline H2A (MA50, CC)` | `25%` | `100 bps` | `$22,089` | `+17.8%` | `$+1,782/yr` | `1.12` | `23.6%` | `-12.3%` | `12.4x` |
| `Baseline H2A (MA50, CC)` | `35%` | `45 bps` | `$23,484` | `+19.3%` | `$+1,932/yr` | `1.18` | `23.0%` | `-11.3%` | `13.1x` |
| `Baseline H2A (MA50, CC)` | `35%` | `65 bps` | `$22,774` | `+18.6%` | `$+1,857/yr` | `1.14` | `23.3%` | `-11.7%` | `12.8x` |
| `Baseline H2A (MA50, CC)` | `35%` | `100 bps` | `$21,582` | `+17.3%` | `$+1,726/yr` | `1.07` | `23.6%` | `-12.3%` | `12.3x` |
| `Baseline H2A (MA50, CC)` | `Unscaled` | `45 bps` | `$22,906` | `+18.7%` | `$+1,871/yr` | `1.13` | `23.0%` | `-11.3%` | `13.3x` |
| `Baseline H2A (MA50, CC)` | `Unscaled` | `65 bps` | `$22,202` | `+17.9%` | `$+1,795/yr` | `1.09` | `23.3%` | `-11.7%` | `13.0x` |
| `Baseline H2A (MA50, CC)` | `Unscaled` | `100 bps` | `$21,020` | `+16.6%` | `$+1,662/yr` | `1.02` | `23.6%` | `-12.3%` | `12.5x` |

## 5. Earn-Your-Complexity Verdict Table

Criteria to beat `Baseline H2A` (Binance OOS Sharpe `1.26`, Wallex Sharpe `1.23`): strictly higher OOS Sharpe on **both** Binance and Wallex, placebo `p < 0.05`, and no turnover/DD blowup.

| Challenger | Binance OOS ΔSharpe | Wallex ΔSharpe | Placebo `p` | Verdict |
| --- | ---: | ---: | ---: | --- |
| `H2A-Smooth (MA30/50/75/100)` | `-0.05` | `-0.06` | `0.022` | **KILL** |
| `H2A-YangZhang (MA50, YZ)` | `-0.01` | `-0.10` | `0.020` | **KILL** |
| `H2A-DownsideVol (MA50, DS)` | `-0.14` | `+0.10` | `0.020` | **KILL** |
| `H2A-Smooth+YangZhang` | `-0.05` | `-0.15` | `0.034` | **KILL** |
| `Phase3-Ridge (Smooth, OOS)` | `-0.30` | `-0.42` | `0.459` | **KILL** |
| `Phase3-Ridge (Binary, OOS)` | `-0.40` | `-0.49` | `0.385` | **KILL** |
| `Phase3-HGBT (Smooth, OOS)` | `-0.36` | `-0.20` | `0.529` | **KILL** |
| `Phase3-HGBT (Binary, OOS)` | `-0.63` | `-0.57` | `0.844` | **KILL** |
