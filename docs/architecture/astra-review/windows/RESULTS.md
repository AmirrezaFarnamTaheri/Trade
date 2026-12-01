# Five-quarter paper replay

Five consecutive completed UTC calendar quarters ending September 2026, using the local market database. Each arm starts each quarter with 1,000 USDT. The benchmark for portfolio comparisons buys at the same first open and marks at the same last open. The 13-asset benchmark buys equal USDT amounts once. Cash earns zero. Portfolio and matched passive arms retain terminal holdings. BTC catalog arms use their own close-based entry and terminal sale convention and cold-start indicators each quarter. Slow targets have pre-quarter history. The sessions are separate quarterly starts. Linking their returns describes a reset scenario and omits the costs of liquidating and transferring positions between quarters.

## Arm comparison

| Arm | 25 Q3 % | 25 Q4 % | 26 Q1 % | 26 Q2 % | 26 Q3 % | Linked % | Worst within-quarter drawdown % | Fills |
|---|---|---|---|---|---|---|---|---|
| S1_S5_BAND | +12.75 | +2.85 | -0.23 | -2.00 | +5.92 | +20.09 | 8.93 | 157 |
| S1_S5_RAW | +13.23 | +3.59 | +0.03 | -2.16 | +7.31 | +23.19 | 8.56 | 499 |
| S1_S5_40 | +4.69 | +0.93 | +0.82 | -0.89 | +2.10 | +7.80 | 4.27 | 65 |
| S1_S5_GATED | +10.52 | +1.89 | +0.18 | -1.82 | +5.19 | +16.51 | 8.93 | 184 |
| RAW_DOUBLE_FEE | +12.55 | +3.30 | -0.21 | -2.40 | +7.11 | +21.29 | 8.61 | 498 |
| BAND_DOUBLE_FEE | +9.86 | +2.23 | +0.43 | -1.85 | +5.42 | +16.71 | 9.80 | 91 |
| BREADTH_HALF | +12.75 | +3.12 | -0.08 | -1.68 | +3.64 | +18.37 | 8.93 | 323 |
| FIXED_HALF | +12.76 | +2.98 | -0.05 | -3.04 | +24.33 | +39.91 | 9.15 | 193 |
| CASH | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC_OPEN_HOLD | +7.10 | -22.78 | -24.04 | -11.40 | +42.27 | -20.81 | 33.69 | 5 |
| EQUAL13_OPEN_HOLD | +31.70 | -27.21 | -23.33 | -19.40 | +51.22 | -10.43 | 34.96 | 65 |
| BTC:toman-premium | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:lead-lag | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:ema-trend | -12.90 | +0.00 | -3.32 | +0.10 | +11.06 | -6.38 | 14.37 | 18 |
| BTC:sma-reversion | +0.77 | -11.00 | -21.45 | -23.03 | +6.85 | -42.06 | 29.47 | 38 |
| BTC:sma-cross | -11.22 | -12.08 | -3.99 | -5.19 | +5.20 | -25.26 | 13.99 | 18 |
| BTC:bollinger-reversion | +6.88 | -8.31 | -18.44 | -17.06 | +0.00 | -33.71 | 28.94 | 18 |
| BTC:ema-confirmed | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:relative-momentum | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:rsi-rebound | +0.00 | -8.74 | -14.09 | -7.95 | +0.00 | -27.83 | 19.51 | 6 |
| BTC:macd-cross | -0.55 | -7.37 | -1.27 | -12.59 | +4.69 | -16.77 | 13.42 | 22 |
| BTC:trix-cross | -4.17 | -4.50 | +0.00 | -7.96 | -0.85 | -16.48 | 8.83 | 8 |
| BTC:keltner-breakout | -4.95 | +0.00 | +0.00 | -2.77 | -8.98 | -15.89 | 8.98 | 8 |
| BTC:trend-pullback | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:adaptive-channel | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:donchian-breakout | -11.88 | +0.00 | -7.14 | -1.99 | -0.70 | -20.35 | 11.88 | 14 |
| BTC:compression-breakout | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:slow-s1-trend | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 0.00 | 0 |
| BTC:signal-blend | -4.95 | +0.00 | -2.36 | -2.77 | -3.66 | -13.07 | 8.23 | 8 |
| BTC_HOLD | +8.27 | -26.44 | -23.84 | -14.30 | +38.79 | -27.86 | 33.25 | 10 |

## Subperiods and attribution

Blocks start on quarter day one. Weekly means seven days and biweekly means fourteen. The horizon summary below uses complete blocks of that length. The CSV also retains each short final block with its actual length. Months are calendar months. All blocks inherit positions from the quarterly simulation. Returns compound within each block. Asset contributions below are gross USDT price P&L on opening inventory. Every engine day reconciles asset contributions less posted fees to the NAV change within 0.0001 USDT.

### Quarter starting 2025-07-01

Banded portfolio returned +12.75% with 73.7% average invested, 8.57% drawdown, 77 fills and 5.42 USDT fees.

| Horizon | Positive / complete | Median % | Worst % (start) | Best % (start) | Lowest asset P&L in worst block | Fees there |
|---|---|---|---|---|---|---|
| 3d | 18/30 | +0.62 | -6.60 (2025-08-24) | +8.06 (2025-08-21) | TRXUSDT -25.48 | 0.16 |
| 7d | 9/13 | +1.65 | -5.68 (2025-07-29) | +7.28 (2025-08-05) | ETHUSDT -19.97 | 0.76 |
| 14d | 5/6 | +3.68 | -5.31 (2025-08-26) | +5.75 (2025-08-12) | TRXUSDT -30.33 | 0.58 |
| month | 3/3 | +3.87 | +2.88 (2025-09-01) | +5.52 (2025-07-01) | SOLUSDT -19.37 | 1.59 |
| quarter | 1/1 | +12.75 | +12.75 (2025-07-01) | +12.75 (2025-07-01) | SOLUSDT -19.37 | 5.42 |

Calendar months in order returned +5.52%, +3.87%, +2.88%.

Quarter asset P&L in USDT, descending: BNBUSDT +50.35, ETHUSDT +48.74, TRXUSDT +23.00, XAUTUSDT +17.67, BCHUSDT +12.29, BTCUSDT +7.92, AAVEUSDT +4.87, LTCUSDT -1.91, LINKUSDT -4.05, XRPUSDT -6.58, SOLUSDT -19.37.

### Quarter starting 2025-10-01

Banded portfolio returned +2.85% with 41.0% average invested, 8.93% drawdown, 21 fills and 2.29 USDT fees.

| Horizon | Positive / complete | Median % | Worst % (start) | Best % (start) | Lowest asset P&L in worst block | Fees there |
|---|---|---|---|---|---|---|
| 3d | 18/30 | +0.15 | -5.50 (2025-10-10) | +5.11 (2025-10-01) | BNBUSDT -48.33 | 0.13 |
| 7d | 7/13 | +0.36 | -3.10 (2025-10-15) | +7.29 (2025-10-01) | BNBUSDT -51.72 | 0.07 |
| 14d | 3/6 | +0.18 | -4.89 (2025-10-15) | +9.20 (2025-10-01) | BNBUSDT -42.93 | 0.15 |
| month | 2/3 | +0.11 | -0.40 (2025-11-01) | +3.15 (2025-10-01) | BNBUSDT -21.28 | 0.29 |
| quarter | 1/1 | +2.85 | +2.85 (2025-10-01) | +2.85 (2025-10-01) | TRXUSDT -3.95 | 2.29 |

Calendar months in order returned +3.15%, -0.40%, +0.11%.

Quarter asset P&L in USDT, descending: XAUTUSDT +30.81, BNBUSDT +6.77, BCHUSDT -0.35, BTCUSDT -2.46, TRXUSDT -3.95.

### Quarter starting 2026-01-01

Banded portfolio returned -0.23% with 32.3% average invested, 6.41% drawdown, 15 fills and 1.76 USDT fees.

| Horizon | Positive / complete | Median % | Worst % (start) | Best % (start) | Lowest asset P&L in worst block | Fees there |
|---|---|---|---|---|---|---|
| 3d | 16/30 | +0.08 | -4.62 (2026-01-31) | +1.67 (2026-01-28) | XAUTUSDT -41.77 | 0.10 |
| 7d | 6/12 | +0.01 | -3.13 (2026-01-29) | +3.01 (2026-01-22) | XAUTUSDT -15.82 | 0.25 |
| 14d | 4/6 | +0.32 | -2.68 (2026-01-29) | +3.61 (2026-01-15) | BCHUSDT -14.70 | 0.25 |
| month | 2/3 | +1.45 | -3.51 (2026-03-01) | +1.92 (2026-01-01) | XAUTUSDT -35.11 | 0.47 |
| quarter | 0/1 | -0.23 | -0.23 (2026-01-01) | -0.23 (2026-01-01) | BCHUSDT -17.23 | 1.76 |

Calendar months in order returned +1.92%, +1.45%, -3.51%.

Quarter asset P&L in USDT, descending: XAUTUSDT +23.71, TRXUSDT -7.03, BCHUSDT -17.23.

### Quarter starting 2026-04-01

Banded portfolio returned -2.00% with 23.2% average invested, 4.86% drawdown, 23 fills and 2.05 USDT fees.

| Horizon | Positive / complete | Median % | Worst % (start) | Best % (start) | Lowest asset P&L in worst block | Fees there |
|---|---|---|---|---|---|---|
| 3d | 16/30 | +0.02 | -2.80 (2026-05-28) | +1.01 (2026-05-25) | TRXUSDT -25.23 | 0.19 |
| 7d | 6/13 | +0.00 | -2.82 (2026-05-27) | +1.25 (2026-05-20) | TRXUSDT -23.66 | 0.19 |
| 14d | 4/6 | +0.44 | -4.29 (2026-05-27) | +1.03 (2026-04-29) | TRXUSDT -38.69 | 0.27 |
| month | 1/3 | -0.35 | -2.22 (2026-06-01) | +0.57 (2026-04-01) | TRXUSDT -21.80 | 0.44 |
| quarter | 0/1 | -2.00 | -2.00 (2026-04-01) | -2.00 (2026-04-01) | BTCUSDT -11.71 | 2.05 |

Calendar months in order returned +0.57%, -0.35%, -2.22%.

Quarter asset P&L in USDT, descending: XAUTUSDT +4.56, TRXUSDT -10.83, BTCUSDT -11.71.

### Quarter starting 2026-07-01

Banded portfolio returned +5.92% with 21.1% average invested, 5.41% drawdown, 21 fills and 1.55 USDT fees.

| Horizon | Positive / complete | Median % | Worst % (start) | Best % (start) | Lowest asset P&L in worst block | Fees there |
|---|---|---|---|---|---|---|
| 3d | 8/30 | +0.00 | -3.28 (2026-09-08) | +4.76 (2026-09-17) | LINKUSDT -19.32 | 0.00 |
| 7d | 3/13 | +0.00 | -2.40 (2026-09-09) | +5.33 (2026-09-16) | LINKUSDT -19.88 | 0.07 |
| 14d | 3/6 | +0.95 | +0.00 (2026-07-01) | +2.81 (2026-09-09) | cash | 0.00 |
| month | 2/3 | +0.34 | +0.00 (2026-07-01) | +5.56 (2026-09-01) | cash | 0.00 |
| quarter | 1/1 | +5.92 | +5.92 (2026-07-01) | +5.92 (2026-07-01) | LTCUSDT -4.03 | 1.55 |

Calendar months in order returned +0.00%, +0.34%, +5.56%.

Quarter asset P&L in USDT, descending: LINKUSDT +32.07, SOLUSDT +18.57, BNBUSDT +7.51, ETHUSDT +6.61, LTCUSDT -4.03.

## Reproduction and limits

From the repository root run `gym-core/.venv/Scripts/python.exe docs/architecture/astra-review/windows/run.py`. The script opens SQLite read-only and takes one snapshot. The receipt records commit, panel digest, candle span by symbol and engine receipts. An updated or corrected store can yield a different digest. Reproduction requires equivalent input candles. The daily and period ledgers include all arms. Calendar dates identify marks. Close-based catalog rows use bar start as their session label. Short-window drawdowns use daily marks and omit intraday excursions.

The raw arm uses the engine path without the deadband or its final gross-weight adjustment. The banded doubled-fee arm also widens the no-trade band from 3.2 to 6.4 percentage points. These comparisons measure the bundled policies. BTC close-based results assume synthetic quotes. All results omit market impact and actual fills. The modern fixed universe introduces selection risk. Signal availability and venue provenance require a separate point-in-time universe replay.

The two experimental exposure overlays top up a slow target below 50% by distributing its shortfall equally across the 13 assets before the band. The fixed variant does this daily. The breadth variant requires 60% of symbols above their closes 30 days earlier, with all 13 available. The deadband can suppress the requested top-up. Both were designed after examining these same quarters. Their ranks are exploratory.
