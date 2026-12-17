# Roadmap E4 & E8: Nobitex `تعهدی` Bear Hedge, Leverage Sensitivity, and Dollar-Neutral Factor

**Generated (UTC):** `2026-12-17T12:33:34Z`
**OOS Window:** `2022-01-01..2026-10-31` (`1765` days) | **Nobitex Margin Pairs:** `13/13`

## 1. Track A1 — Bear-Regime `تعهدی` Short BTC Hedge & Leverage Sensitivity (`E4` + `E8`)

| Strategy / Arm | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Placebo `p` | Liqs / Financing |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `Baseline H2A (1.0x Spot, 65 bps)` | `+17.1%` | `1.26` | `21.6%` | `-12.5%` | `0.005` | 0 liq / 0.0% fin |
| `H2A + Bear Short BTC (-0.15x, 5bps/d)` | `+18.8%` | `1.10` | `26.6%` | `-16.2%` | `0.025` | 0 liq / 12.4% fin |
| `H2A + Bear Short BTC (-0.25x, 5bps/d)` | `+16.7%` | `0.94` | `29.0%` | `-17.7%` | `0.030` | 0 liq / 21.4% fin |
| `H2A + Bear Short BTC (-0.35x, 5bps/d)` | `+14.4%` | `0.77` | `32.5%` | `-19.6%` | `0.055` | 0 liq / 31.0% fin |
| `H2A + Bear Short BTC (-0.50x, 5bps/d)` | `+10.6%` | `0.54` | `37.6%` | `-22.8%` | `0.117` | 0 liq / 45.7% fin |
| `H2A Leveraged (1.5x cap, 5bps/d)` | `+25.5%` | `1.03` | `39.1%` | `-26.8%` | `0.035` | 0 liq / 46.3% fin |
| `H2A Leveraged (2.0x cap, 5bps/d)` | `+26.8%` | `0.87` | `50.7%` | `-38.7%` | `0.047` | 0 liq / 97.2% fin |

## 2. Track A2 — Dollar-Neutral `Panel-Ridge` (Long Top-3 / Short Bottom-3, `13` Nobitex `تعهدی` Coins)

| Horizon / Blend | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Placebo `p` | Turnover / Fin |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `Dollar-Neutral 14d (fin=5bps/d)` | `+2.2%` | `0.21` | `37.9%` | `-18.0%` | `0.339` | 23.5x/yr |
| `Dollar-Neutral 14d (fin=0bps/d)` | `+12.0%` | `0.60` | `31.6%` | `-10.2%` | `0.095` | 23.5x/yr |
| `Dollar-Neutral 21d (fin=5bps/d)` | `-9.4%` | `-0.28` | `52.6%` | `-29.6%` | `0.835` | 19.3x/yr |
| `Dollar-Neutral 21d (fin=0bps/d)` | `-0.8%` | `0.09` | `40.4%` | `-22.9%` | `0.514` | 19.3x/yr |
| `Dollar-Neutral 30d (fin=5bps/d)` | `-21.5%` | `-0.86` | `72.7%` | `-42.7%` | `0.983` | 12.5x/yr |
| `Dollar-Neutral 30d (fin=0bps/d)` | `-14.0%` | `-0.49` | `63.4%` | `-37.2%` | `0.900` | 12.5x/yr |
| `Blend 80% H2A / 20% DN-14d` | `+14.7%` | `1.32` | `19.4%` | `-8.8%` | `0.005` | corr=-0.159 |
| `Blend 70% H2A / 30% DN-14d` | `+13.4%` | `1.23` | `19.0%` | `-7.1%` | `0.005` | corr=-0.159 |
