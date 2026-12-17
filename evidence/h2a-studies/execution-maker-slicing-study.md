# Execution Microstructure Study: Child Slicing & Maker-vs-Taker Shortfall

**Generated (UTC):** `2026-12-17T12:36:17Z`
**Source:** `data/live/multi_venue_quotes.sqlite3` (last `3,500` consecutive ~60s L5 orderbooks per market)

## 1. L5 Orderbook Capacity & `$3,000` Sweep vs TWAP Child Slicing

| Market | Size | Two-Sided Fit | Median RT (`26 bps` fee) | p90 RT |
| --- | ---: | ---: | ---: | ---: |
| `nobitex:BTCUSDT` | `$100` | `99.7%` | `36.0 bps` | `45.2 bps` |
| `nobitex:BTCUSDT` | `$250` | `97.9%` | `37.0 bps` | `46.0 bps` |
| `nobitex:BTCUSDT` | `$500` | `90.7%` | `37.7 bps` | `46.8 bps` |
| `nobitex:BTCUSDT` | `$1000` | `72.0%` | `38.3 bps` | `47.4 bps` |
| `nobitex:BTCUSDT` | `$3000` | `12.8%` | `37.2 bps` | `47.2 bps` |
| `nobitex:ETHUSDT` | `$100` | `99.2%` | `39.2 bps` | `47.1 bps` |
| `nobitex:ETHUSDT` | `$250` | `96.5%` | `40.2 bps` | `48.4 bps` |
| `nobitex:ETHUSDT` | `$500` | `89.5%` | `41.5 bps` | `49.8 bps` |
| `nobitex:ETHUSDT` | `$1000` | `72.5%` | `42.6 bps` | `51.5 bps` |
| `nobitex:ETHUSDT` | `$3000` | `7.7%` | `47.4 bps` | `60.1 bps` |
| `nobitex:XAUTUSDT` | `$100` | `99.4%` | `40.6 bps` | `50.2 bps` |
| `nobitex:XAUTUSDT` | `$250` | `94.0%` | `42.1 bps` | `52.0 bps` |
| `nobitex:XAUTUSDT` | `$500` | `74.2%` | `43.5 bps` | `52.7 bps` |
| `nobitex:XAUTUSDT` | `$1000` | `42.7%` | `44.8 bps` | `54.9 bps` |
| `nobitex:XAUTUSDT` | `$3000` | `2.6%` | `47.2 bps` | `55.2 bps` |
| `nobitex:SOLUSDT` | `$100` | `99.1%` | `44.8 bps` | `61.2 bps` |
| `nobitex:SOLUSDT` | `$250` | `90.0%` | `47.4 bps` | `68.5 bps` |
| `nobitex:SOLUSDT` | `$500` | `60.1%` | `50.5 bps` | `73.0 bps` |
| `nobitex:SOLUSDT` | `$1000` | `25.8%` | `55.3 bps` | `76.3 bps` |
| `nobitex:SOLUSDT` | `$3000` | `3.6%` | `78.5 bps` | `96.0 bps` |
| `nobitex:XRPUSDT` | `$100` | `98.8%` | `41.3 bps` | `50.5 bps` |
| `nobitex:XRPUSDT` | `$250` | `88.8%` | `43.3 bps` | `54.4 bps` |
| `nobitex:XRPUSDT` | `$500` | `54.2%` | `44.3 bps` | `57.3 bps` |
| `nobitex:XRPUSDT` | `$1000` | `24.9%` | `47.1 bps` | `61.8 bps` |
| `nobitex:XRPUSDT` | `$3000` | `0.7%` | `59.1 bps` | `73.1 bps` |

### One-Way `$3,000` Sweep vs Child Slicing (`13 bps` taker fee vs arrival mid)
- **`nobitex:BTCUSDT`** (3500 books): Sweep `$3k`: `18.9 bps` (`89` windows) | `6x$500`: `17.8 bps` (`188` windows) | `12x$250`: `18.2 bps` (`217` windows)
- **`nobitex:ETHUSDT`** (3500 books): Sweep `$3k`: `21.9 bps` (`91` windows) | `6x$500`: `18.9 bps` (`183` windows) | `12x$250`: `19.2 bps` (`198` windows)
- **`nobitex:XAUTUSDT`** (3500 books): Sweep `$3k`: `20.7 bps` (`42` windows) | `6x$500`: `20.7 bps` (`157` windows) | `12x$250`: `20.2 bps` (`183` windows)
- **`nobitex:SOLUSDT`** (3500 books): Sweep `$3k`: `35.8 bps` (`36` windows) | `6x$500`: `23.9 bps` (`111` windows) | `12x$250`: `21.1 bps` (`165` windows)
- **`nobitex:XRPUSDT`** (3500 books): Sweep `$3k`: `21.5 bps` (`10` windows) | `6x$500`: `19.5 bps` (`100` windows) | `12x$250`: `21.0 bps` (`161` windows)

## 2. Passive Maker Limit (`bid_0`) + Taker Fallback vs Immediate Taker (`$250` BUY, one-way bps vs arrival mid)

| Market | Wait | Fill Rate | Taker (`13bps`) | Maker+FB Std (`10/13`, `Save`) | Maker+FB Disc (`7/9`, `Save`) | Unfilled Adverse Drift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `nobitex:BTCUSDT` | `5m` | `42.6%` | `18.7` | `19.2` (`-0.5`) | `15.7` (`-0.9`) | `+9.7` |
| `nobitex:BTCUSDT` | `15m` | `63.3%` | `18.7` | `19.1` (`-0.4`) | `15.7` (`-1.0`) | `+22.7` |
| `nobitex:BTCUSDT` | `30m` | `75.0%` | `18.8` | `18.2` (`+0.5`) | `15.0` (`-0.2`) | `+36.7` |
| `nobitex:ETHUSDT` | `5m` | `34.7%` | `20.2` | `21.4` (`-1.2`) | `17.7` (`-1.6`) | `+9.5` |
| `nobitex:ETHUSDT` | `15m` | `55.9%` | `20.2` | `22.2` (`-2.1`) | `18.8` (`-2.6`) | `+24.4` |
| `nobitex:ETHUSDT` | `30m` | `67.8%` | `20.2` | `22.9` (`-2.7`) | `19.5` (`-3.4`) | `+41.4` |
| `nobitex:XAUTUSDT` | `5m` | `12.6%` | `21.0` | `19.9` (`+1.1`) | `16.0` (`+1.0`) | `+0.6` |
| `nobitex:XAUTUSDT` | `15m` | `26.1%` | `21.0` | `18.9` (`+2.1`) | `15.2` (`+1.8`) | `+2.4` |
| `nobitex:XAUTUSDT` | `30m` | `38.0%` | `21.0` | `18.2` (`+2.8`) | `14.6` (`+2.4`) | `+5.0` |
| `nobitex:SOLUSDT` | `5m` | `24.9%` | `25.9` | `24.7` (`+1.1`) | `21.0` (`+0.9`) | `+5.0` |
| `nobitex:SOLUSDT` | `15m` | `49.2%` | `25.9` | `23.9` (`+2.1`) | `20.3` (`+1.6`) | `+17.0` |
| `nobitex:SOLUSDT` | `30m` | `62.0%` | `25.9` | `22.8` (`+3.1`) | `19.4` (`+2.5`) | `+29.1` |
| `nobitex:XRPUSDT` | `5m` | `28.1%` | `22.5` | `22.2` (`+0.3`) | `18.4` (`+0.0`) | `+5.8` |
| `nobitex:XRPUSDT` | `15m` | `50.1%` | `22.5` | `21.8` (`+0.7`) | `18.3` (`+0.1`) | `+15.9` |
| `nobitex:XRPUSDT` | `30m` | `63.8%` | `22.4` | `21.4` (`+1.0`) | `18.1` (`+0.4`) | `+28.5` |
