"""Leaf limits and endpoint policy shared by collector composition and helpers."""

CATALOG_PATH = "/hector/web/v1/markets"
# The catalogue above carries listing facts but no order limits; those live here (minNotional refused a live
# order with error 1003 on 2026-11-14). Merged into each stored spec so the simulator enforces them.
RULES_PATH = "/v1/markets"
STRUCTURED_FEE_PATH = "/v2/structured-fee"
RULE_KEYS = ("stepSize", "tickSize", "minQty", "minNotional")
CANDLE_REFRESH_S = 60
CATALOG_REFRESH_S = 6 * 3600  # each refresh stores a new version of every market: its row carries price and volume
CANDLE_BATCH = 10
RESEED_BATCH = 5
REST_REQUESTS_PER_SECOND = 4
BYBIT_REFERENCE_INTERVAL_S = 30
BYBIT_REFERENCE_MAX_DELAY_S = 300
MIN_ASSETS = 1
MAX_ASSETS = 500
MAX_PENDING_WRITES = 4096
