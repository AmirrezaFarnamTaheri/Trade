# Lower-turnover control on the long Binance holdout

This fixed-rule comparison tests whether trading less often helps on the same six-year archive. It is an additional comparison on the same holdout, with no claim of independent replication.

- Use the same BTCUSDT, ETHUSDT and XRPUSDT five-minute source and cost assumptions as the one-hour experiment.
- Once per UTC day, compute the trailing 30-calendar-day return using closing trades from completed days. Go long when that return is positive, stay in cash otherwise. Rebalance only when the sign changes. Require both reference close prices to have valid trades. Use the first trade in the bar opening at 00:05 UTC when it is present. If either the signal or the execution reference is unavailable, leave inventory as it is and try again the next day.
- Start the test with 100 USDT per asset. Reinvest cash within its own asset sleeve. Compare against staying in cash, buying and holding all capital, and a static fraction for each asset fixed by its 2023 mean time in market. Use 2022 data to warm up the 2023 control and 2023 data to warm up the 2024 test. Never fit a timing parameter on 2024–2025.
- Report terminal P&L after simulated liquidation, net results by year, maximum drawdown on daily marked equity, actual average gross exposure, and number of filled transitions. Show the same metrics at 30 and 60 basis points round trip. Static exposure was set on validation. It can differ from realized test exposure.
