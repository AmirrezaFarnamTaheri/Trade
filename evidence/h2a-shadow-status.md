# H2A Prospective Dual-Venue Shadow Status

- **Updated (UTC):** `2026-12-16T16:50:38Z`
- **Cohort:** `H2A_FROZEN_2026_12_16` (`config_hash=9cce8e2dafdd...`, `SHADOW_PAPER_ONLY_ZERO_EXECUTION`)
- **Ledger DB:** `D:\GitHub\Trade\data\live\h2a_shadow.sqlite3`
- **Latest Completed Bar:** `2026-12-15` (`1` days recorded)

## 0. Prospective Qualification Scorecard

| Arm | Days | Cum Return | Alpha vs STATIC_15 | MaxDD | Total Fills | Cum Cost | Cum Route Saving | Gate Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `H2A_15` | `1/90` | `-0.08%` | `-4.9 bps` | `0.08%` | 1 | `$8.03` | `$9.95` | `COLLECTING (1/90 days) — ZERO LIVE AUTHORITY` |
| `H2A_20` | `1/90` | `-0.11%` | `-8.4 bps` | `0.11%` | 1 | `$11.71` | `$14.98` | `COLLECTING (1/90 days) — ZERO LIVE AUTHORITY` |
| `STATIC_15` | `1/90` | `-0.03%` | `+0.0 bps` | `0.03%` | 2 | `$9.94` | `$46.24` | `COLLECTING (1/90 days) — ZERO LIVE AUTHORITY` |

## 1. Latest Arm Positions (`$10,000` Shadow Capital)

| Arm | Vol Target | Target BTC / Gold | Realized BTC / Gold | Post NAV | Cash | BTC Qty | XAUT Qty | Fills | Est. Cost | Route Saving |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `H2A_15` | `15%` | `0.0% / 32.1%` | `0.0% / 32.1%` | `$9,992.49` | `$6,784.04` | `0.000000` | `0.8819` | 1 | `$8.03` | `$9.95` |
| `H2A_20` | `20%` | `0.0% / 42.8%` | `0.0% / 42.8%` | `$9,988.98` | `$5,712.06` | `0.000000` | `1.1756` | 1 | `$11.71` | `$14.98` |
| `STATIC_15` | `15%` | `14.7% / 32.1%` | `14.8% / 32.1%` | `$9,997.37` | `$5,313.64` | `0.033789` | `0.8819` | 2 | `$9.94` | `$46.24` |

## 2. Recent Completed Observations

| Bar Date (UTC) | BTC Close | BTC 50d MA | BTC > MA50 | XAUT Close | Vol BTC | Vol XAUT | Corr |
| --- | ---: | ---: | :---: | ---: | ---: | ---: | ---: |
| `2026-12-15` | `$44,200.00` | `$62,984.07` | `NO` | `$3,685.27` | `63.7%` | `29.1%` | `+0.29` |

## 3. Recent Smart-Routed Shadow Fills

| Date | Arm | Symbol | Side | Venue | Notional | Raw VWAP | Eff Price | `$250` Slice Eff | Alt Venue | Saving |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: |
| `2026-12-15` | `STATIC_15` | `XAUTUSDT` | `BUY` | `wallex` | `$3,211.78` | `$3,641.73` | `$3,646.47` | `$3,643.01` | `nobitex` | `+31.0 bps` |
| `2026-12-15` | `STATIC_15` | `BTCUSDT` | `BUY` | `nobitex` | `$1,468.49` | `$43,460.04` | `$43,516.54` | `$43,516.54` | `wallex` | `+247.1 bps` |
| `2026-12-15` | `H2A_20` | `XAUTUSDT` | `BUY` | `wallex` | `$4,282.37` | `$3,642.59` | `$3,647.33` | `$3,643.01` | `nobitex` | `+35.0 bps` |
| `2026-12-15` | `H2A_15` | `XAUTUSDT` | `BUY` | `wallex` | `$3,211.78` | `$3,641.73` | `$3,646.47` | `$3,643.01` | `nobitex` | `+31.0 bps` |
