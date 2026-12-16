# Phase 6: Literature-Backed ML/DL/Econometric Upgrades vs `Baseline H2A`

**Generated (UTC):** `2026-12-16T18:30:32Z`
**Core Proxy Sample:** `Binance BTCUSDT + PAXGUSDT` (`2020-08-28..2026-10-31`, `2256` days; HAR BTC train from `2017-08-17`)
**Real Wallex Transfer Sample:** `Wallex BTCUSDT + XAUTUSDT` (`2024-08-06..2026-10-31`, `817` days)

## 1. Unified OOS Leaderboard (`2022–2026`, `65 bps` RT, `15%` Vol Target)

| Strategy | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr | Placebo `p` | Wallex `817d` Sharpe | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `Baseline H2A (MA50, CC)` | `+17.1%` | `1.26` | `21.6%` | `-12.5%` | `11.0x` | `0.020` | `1.23` | **BASELINE** |
| `P6-DirectUtility-Linear` | `+13.3%` | `1.02` | `22.2%` | `-13.5%` | `3.5x` | `0.661` | `1.07` | KILL |
| `P6-DirectUtility-GP` | `+14.6%` | `1.12` | `19.0%` | `-9.0%` | `3.5x` | `0.226` | `1.10` | KILL |
| `H2A-CPD-Soft` | `+16.7%` | `1.25` | `21.3%` | `-12.2%` | `11.0x` | `0.020` | `1.26` | VARIANT |
| `H2A-CPD-Hard` | `+17.1%` | `1.26` | `21.6%` | `-12.5%` | `11.0x` | `0.020` | `1.23` | VARIANT |
| `H2A-MetaLabel-Size` | `+12.4%` | `0.99` | `21.8%` | `-12.8%` | `9.7x` | `0.166` | `1.24` | KILL |
| `H2A-MetaLabel-Filter` | `+12.5%` | `0.99` | `22.4%` | `-13.3%` | `11.8x` | `0.126` | `1.15` | KILL |
| `H2A-HAR-RV` | `+17.4%` | `1.15` | `23.1%` | `-12.7%` | `16.4x` | `0.020` | `1.23` | KILL |
| `H2A-HAR-RS` | `+16.9%` | `1.13` | `23.0%` | `-12.7%` | `16.4x` | `0.023` | `1.23` | KILL |
| `H2A-MoreiraMuir-Cap1` | `+17.5%` | `1.32` | `20.2%` | `-10.3%` | `12.2x` | `0.017` | `1.23` | VARIANT |

## Track 1 & Track 3 Diagnostics

- `P6-DirectUtility-Linear 2022`: b=`+0.82`, w=`[+1.40,+0.49,-0.49,-0.55]`
- `P6-DirectUtility-Linear 2026`: b=`+0.12`, w=`[+0.78,+0.11,-0.03,-0.08]`
- `P6-DirectUtility-GP 2022`: b=`+0.80`, w=`[+1.40,+0.45,-0.47,-0.59]`,phi=0.79
- `P6-DirectUtility-GP 2026`: b=`+0.12`, w=`[+0.81,+0.10,-0.00,-0.12]`,phi=0.66
- **Meta-Labeling Non-Overlapping OOS AUC (2022–2026):** `0.581`

## Track 4 Statistical Volatility Forecast Diagnostics (`2022–2026` OOS)

- `BTC HAR-RV` (Next-14d log-vol): OOS `R² = +0.0273`, Spearman `IC = +0.3985`
- `BTC HAR-RS` (Downside/Upside): OOS `R² = -0.0221`, Spearman `IC = +0.3571`
- `PAXG HAR-RV`: OOS `R² = +0.2242`, Spearman `IC = +0.5008`
- `PAXG HAR-RS`: OOS `R² = +0.2477`, Spearman `IC = +0.4936`

## Track 2: 13-Coin Liquid Cross-Sectional Panel ML (Net of Live Nobitex `$250` L5 Costs)

### 2A. Measured Live Nobitex `$250` L5 Round-Trip Cost (`multi_venue_quotes.sqlite3`)

| Coin | Median `$250` L5 RT Cost | Coin | Median `$250` L5 RT Cost |
| --- | ---: | --- | ---: |
| `ADAUSDT` | `60.1 bps` | `ATOMUSDT` | `248.4 bps` |
| `BCHUSDT` | `73.8 bps` | `BNBUSDT` | `53.2 bps` |
| `BTCUSDT` | `39.0 bps` | `DOGEUSDT` | `52.4 bps` |
| `DOTUSDT` | `88.1 bps` | `ETHUSDT` | `41.6 bps` |
| `LINKUSDT` | `57.7 bps` | `LTCUSDT` | `59.7 bps` |
| `SOLUSDT` | `48.7 bps` | `TRXUSDT` | `51.3 bps` |
| `XRPUSDT` | `46.3 bps` | `` |  |

### 2B. Purged Non-Overlapping OOS `2022–2026` Across Rebalance Horizons (`7d..30d`)

| Model | Horizon | Mean CS-IC (`t`) | Top-3 Net CAGR | Top-3 Net Sharpe | EW-13 Net Sharpe | L/S `تعهدی` Net Sharpe |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Panel-Ridge` | `7d` | `+0.0763` (`+3.51`) | `-14.3%` | `-0.07` | `0.21` | `-1.44` |
| `Panel-Ridge` | `14d` | `+0.1152` (`+3.78`) | `+28.1%` | `0.70` | `0.25` | `0.41` |
| `Panel-Ridge` | `21d` | `+0.0768` (`+2.06`) | `+8.1%` | `0.41` | `0.28` | `-0.35` |
| `Panel-Ridge` | `30d` | `+0.0926` (`+2.08`) | `+5.4%` | `0.36` | `0.25` | `-0.03` |
| `Panel-HGBT` | `7d` | `+0.0783` (`+3.90`) | `-7.3%` | `0.14` | `0.21` | `-1.22` |
| `Panel-HGBT` | `14d` | `+0.0848` (`+2.98`) | `+5.2%` | `0.36` | `0.25` | `-0.07` |
| `Panel-HGBT` | `21d` | `+0.0659` (`+1.84`) | `+20.1%` | `0.59` | `0.28` | `-0.61` |
| `Panel-HGBT` | `30d` | `+0.0800` (`+1.91`) | `+12.3%` | `0.43` | `0.25` | `0.04` |

### 2C. Real Wallex 13-Coin Transfer (`2022-03-18..2026-12-09`, `1727` days, `21d` horizon)

- `Panel-Ridge (21d)`: CS-IC `+0.0558` (`t=+1.20`), Top-3 Net Sharpe **`0.54`** vs EW-13 `0.46`
- `Panel-HGBT (21d)`: CS-IC `-0.0179` (`t=-0.46`), Top-3 Net Sharpe **`0.43`** vs EW-13 `0.46`

