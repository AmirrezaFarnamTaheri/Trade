"""REST catalog, metadata, structured-fee, seeding, and candle helpers for Collector."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from datetime import datetime
from decimal import Decimal

import aiohttp

from ..adapters import wallex
from ..adapters.public_venue_metadata import (
    FEE_SCHEDULE,
    MARKET_RULES,
    record_public_venue_metadata,
)
from ..domain.instruments.public_spot import public_market_rule_projection
from ..domain.model import InstrumentId, iso, levels, loads
from .collector_policy import (
    CATALOG_PATH,
    MAX_ASSETS,
    MIN_ASSETS,
    REST_REQUESTS_PER_SECOND,
    RULE_KEYS,
    RULES_PATH,
    STRUCTURED_FEE_PATH,
)


def _value(m: dict, snake: str, camel: str | None = None):
    return m.get(snake) if snake in m else m.get(camel or snake)


def _positive_decimal(value) -> Decimal:
    try:
        n = Decimal(str(value or 0))
    except ArithmeticError:
        return Decimal(0)
    return n if n.is_finite() and n > 0 else Decimal(0)


def parse_asset_count(value: str) -> int | None:
    if value == "all":
        return None
    try:
        count = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}") from None
    if not MIN_ASSETS <= count <= MAX_ASSETS:
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}")
    return count


def select_universe(markets: list[dict], asset_count: int | None) -> tuple[list[str], dict]:
    """Observe all supported spot listings, or rank a bounded non-risky subset."""
    if asset_count is not None and (type(asset_count) is not int or not MIN_ASSETS <= asset_count <= MAX_ASSETS):
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}")
    active = [m for m in markets if m.get("symbol") and _value(m, "base_asset", "baseAsset")
              and m.get("is_spot") is True and _value(m, "quote_asset", "quoteAsset") in {"TMN", "USDT"}]
    safe = [m for m in active if "isRisky" not in (m.get("flags") or [])]
    fx_market = next((m for m in active if str(m.get("symbol")).upper() == "USDTTMN"), {})
    fx = _positive_decimal(fx_market.get("price"))
    by_base: dict[str, list[dict]] = {}
    candidates = active if asset_count is None else safe
    for m in candidates:
        by_base.setdefault(_value(m, "base_asset", "baseAsset"), []).append(m)
    if asset_count is None and len(by_base) > MAX_ASSETS:
        raise ValueError(f"all-asset collection exceeds capacity {MAX_ASSETS}; select a ranked count or explicit --watch list")

    def score(item):
        base, rows = item
        total = Decimal(0)
        for m in rows:
            volume = _positive_decimal(m.get("quote_volume_24h"))
            quote = _value(m, "quote_asset", "quoteAsset")
            total += volume / fx if quote == "TMN" and fx > 0 else volume if quote == "USDT" else 0
        return -total, base

    ranked = [base for base, _ in sorted(by_base.items(), key=score)]
    if "USDT" in by_base:
        ranked = ["USDT", *(b for b in ranked if b != "USDT")]
    bases = ranked[:asset_count]
    rank = {base: i for i, base in enumerate(bases)}
    selected = sorted(
        (m for m in candidates if _value(m, "base_asset", "baseAsset") in rank),
        key=lambda m: (rank[_value(m, "base_asset", "baseAsset")], 0 if _value(m, "quote_asset", "quoteAsset") == "TMN" else 1),
    )
    symbols = list(dict.fromkeys(str(m["symbol"]).upper() for m in selected))
    return symbols, {
        "mode": "all-spot" if asset_count is None else "ranked-spot",
        "requested_assets": asset_count,
        "selected_assets": bases,
        "available_safe_assets": len({_value(m, "base_asset", "baseAsset") for m in safe}),
        "observed_markets": len(symbols),
        "websocket_shards": (len(symbols) + wallex.MAX_CHANNELS // 3 - 1) // (wallex.MAX_CHANNELS // 3),
        "rest_requests_per_second": REST_REQUESTS_PER_SECOND,
        "excludes": ["not active spot", "unsupported quote"] + (["isRisky"] if asset_count is not None else []),
    }


class RestRate:
    def __init__(self, requests_per_second: int = 4, *, monotonic=None, sleep=None):
        self._clock = monotonic or (lambda: time.monotonic())
        self._sleep = sleep or (lambda delay: asyncio.sleep(delay))
        self.floor = 1 / requests_per_second
        self.interval = self.floor
        self.next = 0.0
        self.recover_at = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        while True:
            async with self.lock:
                now = self._clock()
                delay = self.next - now
                if delay <= 0:
                    self.next = now + self.interval
                    return
            await self._sleep(delay)

    async def penalize(self):
        async with self.lock:
            self.interval = min(self.interval * 2, 5.0)
            self.recover_at = self._clock() + 60

    async def reward(self):
        async with self.lock:
            now = self._clock()
            if self.interval > self.floor and now >= self.recover_at:
                self.interval = max(self.floor, self.interval / 2)
                self.recover_at = now + 60



class _CollectorCatalogMixin:
    """Catalog discovery, trade rules, structured fees, and REST seeding for Collector."""

    async def rest_text(self, session, path: str, **params) -> str:
        """Conservative global pacing; 429 halves the session rate before retrying."""
        for attempt in range(4):
            await self.rest_rate.wait()
            try:
                response = await wallex.get_text(session, path, **params)
            except aiohttp.ClientResponseError as e:
                if e.status != 429:
                    raise
                await self.rest_rate.penalize()
                if attempt == 3:
                    raise
                retry_after = (e.headers or {}).get("Retry-After")
                try:
                    delay = max(float(retry_after or 0), 2 ** attempt)
                except ValueError:
                    delay = 2 ** attempt
                self.quality(self._now_utc(), params.get("symbol"), "RATE_LIMIT",
                             f"{path} returned 429; retry in {delay:g}s; interval={self.rest_rate.interval:g}s")
                await asyncio.sleep(delay)
            else:
                await self.rest_rate.reward()
                return response
        raise AssertionError("unreachable")

    def retained_catalog(self, at):
        """Recover observation selection only; metadata versions are not fresh catalogue receipts."""
        rows = self.db.c.execute("""SELECT i.symbol,i.base,i.quote,s.spec FROM instruments i
            JOIN instrument_specs s ON s.instrument_id=i.instrument_id
            WHERE i.venue='wallex' AND s.source=? AND s.valid_from<=?
            AND (s.valid_to IS NULL OR s.valid_to>?) ORDER BY i.symbol LIMIT 1001""",
            ("rest:" + CATALOG_PATH, iso(at), iso(at))).fetchall()
        if (not rows or len(rows) > 1000 or any(type(value) is not str for row in rows for value in row)
                or sum(len(row[3].encode("utf-8")) for row in rows) > wallex.MAX_BODY):
            return []
        result = []
        try:
            for symbol, base, quote, raw in rows:
                row = loads(raw)
                if (not isinstance(row, dict) or row.get("symbol") != symbol or symbol != base + quote
                        or not symbol.isascii() or not symbol.isalnum() or not 2 <= len(symbol) <= 24
                        or _value(row, "base_asset", "baseAsset") != base or _value(row, "quote_asset", "quoteAsset") != quote
                        or type(row.get("is_spot")) is not bool):
                    raise ValueError("retained catalogue identity or eligibility is invalid")
                result.append(row)
        except (ValueError, TypeError):
            self.quality(at, None, "SOURCE_ERROR", "retained catalogue metadata is invalid; selection remains unavailable")
            return []
        return result

    async def load_catalog(self, session):
        received = True
        try:
            raw = await self.rest_text(session, CATALOG_PATH)
            now = self._now_utc()
            await self._archive_one("rest:" + CATALOG_PATH, raw, now)
            rows = loads(raw)["result"]["markets"]
            if not isinstance(rows, list):
                raise ValueError("catalog markets is not a list")
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError) as e:
            now = self._now_utc()
            self.quality(now, None, "SOURCE_ERROR", f"catalog: {type(e).__name__}: {e}")
            rows = self.retained_catalog(now)
            if not rows:
                return
            received = False
            self.quality(now, None, "CATALOG_RETAINED", "Observation selection recovered from retained metadata; current catalogue freshness is UNKNOWN")
        catalog = {}
        for m in rows:
            if not isinstance(m, dict) or not isinstance(m.get("symbol"), str) or not m["symbol"].strip():
                self.quality(now, None, "SOURCE_ERROR", "catalog row missing symbol")
                continue
            catalog[m["symbol"].upper()] = m
        rows = list(catalog.values())
        self.catalog, self.catalog_received_at = catalog, now if received else None
        self.catalog_source = "PUBLIC_REST" if received else "RETAINED_METADATA"
        if received:
            rules = await self.trade_rules(session)
            self._store_catalog(catalog, max(now, self._now_utc()), True, rules)
        if self.explicit_symbols is None:
            symbols, self.universe = select_universe(rows, self.asset_count)
        else:
            symbols = self.explicit_symbols
            self.universe = {"mode": "explicit", "requested_assets": None, "selected_assets": [],
                             "observed_markets": len(symbols), "rest_requests_per_second": REST_REQUESTS_PER_SECOND}
        requested = list(dict.fromkeys(s.upper() for s in [*symbols, *self.add_symbols]))
        missing = list(dict.fromkeys([s for s in requested if s not in catalog]
                                     + [s for s in self.remove_symbols if s not in catalog]))
        for s in missing:
            self.quality(now, s, "SOURCE_ERROR", f"symbol missing from {CATALOG_PATH}")
        symbols = [s for s in requested if s in catalog and s not in self.remove_symbols]
        self.universe["added_markets"] = [s for s in self.add_symbols if s in symbols]
        self.universe["removed_markets"] = [s for s in requested if s in self.remove_symbols and s in catalog]
        self.universe["remove_requests"] = sorted(self.remove_symbols)
        self.universe["custom_note"] = "custom additions are observed only and bypass ranking filters"
        self.configure(symbols, catalog)

    async def trade_rules(self, session) -> dict:
        """Order limits per market, or {} when unreadable (stored specs then keep the limits they had)."""
        try:
            raw = await self.rest_text(session, RULES_PATH)
            received_at = self._now_utc()
            ref = await self._archive_one("rest:" + RULES_PATH, raw, received_at)
            symbols = loads(raw)["result"]["symbols"]
            parsed = {s.upper(): {k: m[k] for k in RULE_KEYS if m.get(k) not in (None, "")}
                      for s, m in symbols.items() if isinstance(m, dict)}
            await self._capture_public_metadata(MARKET_RULES, received_at, ref, raw,
                                                lambda: public_market_rule_projection(symbols))
            self.rules_received_at = received_at
            return parsed
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.quality(self._now_utc(), None, "SOURCE_ERROR", f"trade rules: {type(e).__name__}: {e}")
            return {}

    async def _capture_public_metadata(self, kind, received_at, raw_ref, raw, project):
        try:
            body = project()
            async with self.market_write_lock:
                conn = self.db.c
                timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
                conn.execute("PRAGMA busy_timeout=0")
                try:
                    record_public_venue_metadata(
                        conn, "wallex", kind, received_at=received_at, known_from=max(received_at, self._now_utc()),
                        raw_ref=raw_ref, raw=raw, body=body,
                    )
                finally:
                    conn.execute(f"PRAGMA busy_timeout={timeout}")
        except (sqlite3.Error, ValueError, TypeError, ArithmeticError) as error:
            self.quality(self._now_utc(), None, "SOURCE_ERROR", f"metadata {kind}: {type(error).__name__}: {error}")

    def _with_rules(self, symbol, row, rules):
        found = rules.get(symbol)
        if found is not None:
            return {**row, **found}
        # Unreadable or unlisted this time: keep limits already known, but only where the row has none of its own.
        prior = self.db.c.execute("select spec from instrument_specs where instrument_id=? and valid_to is null",
                                  (f"wallex:{symbol}",)).fetchone()
        known = loads(prior[0]) if prior else {}
        return {**{k: known[k] for k in RULE_KEYS if k in known}, **row}

    def _store_catalog(self, catalog, now, received, rules=None):
        for s, m in catalog.items():
            m = self._with_rules(s, m, rules or {}) if received else m
            base, quote = _value(m, "base_asset", "baseAsset"), _value(m, "quote_asset", "quoteAsset")
            if not base or not quote:
                self.quality(now, s, "SOURCE_ERROR", "catalog row missing base/quote")
                continue
            inst = InstrumentId.wallex(s, base, quote)
            names = {"en": m.get("name_en") or m.get("enName") or s,
                     "fa": m.get("name_fa") or m.get("faName") or s}
            if received:
                self.db.upsert_instrument(inst, names, m, "rest:" + CATALOG_PATH, now)

    async def structured_fees(self, session) -> dict | None:
        """Fetch and persist Wallex /v2/structured-fee maker/taker tiers; non-fatal when unreachable."""
        from .market_quality import parse_structured_fee

        try:
            raw = await self.rest_text(session, STRUCTURED_FEE_PATH)
            received_at = self._now_utc()
            ref = await self._archive_one("rest:" + STRUCTURED_FEE_PATH, raw, received_at)
            payload = loads(raw)
            await self._capture_public_metadata(
                FEE_SCHEDULE, received_at, ref, raw,
                lambda: parse_structured_fee(payload, fetched_at=received_at, named_levels_only=True),
            )
            vintage = parse_structured_fee(payload, fetched_at=received_at)
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as e:
            self.quality(self._now_utc(), None, "SOURCE_ERROR", f"structured fees: {type(e).__name__}: {e}")
            return None
        try:
            target = self.db_path.parent / "structured_fees.json"
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(vintage, sort_keys=True), encoding="utf-8")
            tmp.replace(target)
        except OSError as e:
            self.quality(self._now_utc(), None, "SOURCE_ERROR", f"structured fees write: {type(e).__name__}: {e}")
        return vintage

    async def refresh_catalog(self, session):
        """Store the venue's current listing facts. The observed markets stay as chosen at start."""
        try:
            raw = await self.rest_text(session, CATALOG_PATH)
            now = self._now_utc()
            await self._archive_one("rest:" + CATALOG_PATH, raw, now)
            catalog = {m["symbol"].upper(): m for m in loads(raw)["result"]["markets"]
                       if isinstance(m, dict) and isinstance(m.get("symbol"), str) and m["symbol"].strip()}
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError) as e:
            self.quality(self._now_utc(), None, "SOURCE_ERROR", f"catalog refresh: {type(e).__name__}: {e}")
            return
        rules = await self.trade_rules(session)
        async with self.market_write_lock:
            self._store_catalog(catalog, max(now, self._now_utc()), True, rules)
        await self.structured_fees(session)
        self.catalog, self.catalog_received_at, self.catalog_source = catalog, now, "PUBLIC_REST"

    async def seed(self, session, symbols=None, trades=True):
        """Rate-limited REST snapshots after subscribe/reconnect and for a bounded stale batch."""
        for s in symbols or list(self.insts):
            if s in self.seeding:
                continue
            self.seeding.add(s)
            epoch = self._market_epochs.get(s)
            now = self._now_utc()
            try:
                raw = await self.rest_text(session, "/v1/depth", symbol=s)
                now = self._now_utc()
                ref = await self._archive_one(f"rest:/v1/depth?symbol={s}", raw, now)
                if epoch != self._market_epochs.get(s):
                    continue
                res = loads(raw)["result"]
                now_available = max(now, self._now_utc())
                self.on_depth(s, "bid", levels(res["bid"]), now_available, ref, received=now, epoch=epoch)
                self.on_depth(s, "ask", levels(res["ask"]), now_available, ref, received=now, epoch=epoch)
                if trades:
                    prev = self.last_trade_ts.get(s)
                    raw = await self.rest_text(session, "/v1/trades", symbol=s)
                    now = self._now_utc()
                    ref = await self._archive_one(f"rest:/v1/trades?symbol={s}", raw, now)
                    if epoch != self._market_epochs.get(s):
                        continue
                    rows = loads(raw)["result"]["latestTrades"]
                    self._seed_trades(s, rows, max(now, self._now_utc()), ref, prev, received_at=now, epoch=epoch)
            except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, ArithmeticError) as e:
                self.quality(now, s, "SOURCE_ERROR", f"REST seed: {type(e).__name__}: {e}")
            finally:
                self.seeding.discard(s)


    async def fetch_candles(self, session, symbol: str, resolution: str, start: datetime, end: datetime) -> int:
        """Venue candles for the trade-bar cross-check; raw responses go to the segment like every other source."""
        try:
            raw = await self.rest_text(session, "/v1/udf/history", symbol=symbol, resolution=wallex.UDF_RESOLUTIONS[resolution],
                                      **{"from": int(start.timestamp()), "to": int(end.timestamp())})
            received = self._now_utc()
            await self._archive_one("rest:/v1/udf/history", raw, received)
            candles = wallex.parse_udf(raw)
        except (TimeoutError, aiohttp.ClientError, ValueError) as e:
            self.quality(self._now_utc(), symbol, "SOURCE_ERROR", f"udf history: {type(e).__name__}: {e}")
            self.candle_errors += 1
            return 0
        async with self.market_write_lock:
            self.db.upsert_candles(symbol, resolution, candles, max(received, self._now_utc()))
        return len(candles)
