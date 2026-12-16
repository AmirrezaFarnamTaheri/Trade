# Roadmap E2: XAUT vs Global Gold (PAXG) Local-Premium & Convergence Study

**Generated (UTC):** `2026-12-16T20:40:08Z`
**Aligned Daily Sample:** `Wallex XAUTUSDT` vs `Binance PAXGUSDT` (`2024-08-06..2026-10-31`, `817` days)
**Spread Summary `log(local/global)`:** median `-9.0 bps`, p10 `-75.9 bps`, p90 `+71.6 bps`

## 1. Live Orderbook Round-Trip Costs (`multi_venue_quotes.sqlite3`, incl. `26 bps` fee)

| Market | `$250` L5 RT Cost | `$500` L5 RT Cost |
| --- | ---: | ---: |
| `nobitex:XAUTUSDT` | `42.1 bps` | `42.7 bps` |
| `nobitex:PAXGUSDT` | `50.5 bps` | `56.7 bps` |
| `wallex:XAUTUSDT` | `N/A` | `N/A` |

## 2. Convergence Mechanism Regression (`r_future ~ alpha + beta * spread_t`)
_Negative `beta_local` means local price rises when discounted; positive `beta_global` means global price falls instead._

| Horizon | `beta_local` (`t`) | `beta_global` (`t`) | Primary Adjuster |
| --- | ---: | ---: | --- |
| `1d` | `-0.379` (`-7.50`) | `+0.053` (`+1.14`) | Local moves |
| `3d` | `-0.590` (`-7.22`) | `+0.022` (`+0.29`) | Local moves |
| `7d` | `-0.781` (`-6.74`) | `-0.087` (`-0.76`) | Local moves |
| `14d` | `-0.935` (`-5.98`) | `-0.119` (`-0.78`) | Local moves |

## 3. Executable Discount-Capture Backtest (Wallex `XAUTUSDT`, `42.1 bps` RT cost)

| Entry Threshold | Entries | Total Net Return | Annualized Sharpe |
| --- | ---: | ---: | ---: |
| `-1.0%` | `19` | `+23.8%` | `0.65` |
| `-1.5%` | `8` | `+12.3%` | `0.50` |
| `-2.0%` | `4` | `+14.4%` | `1.05` |
