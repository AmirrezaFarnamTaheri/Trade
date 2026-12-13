"""Local non-authoritative Journal of external venue observations.

No money postings, settlement inference, venue writes or network credentials.
A closed/canceled status remains raw until separate account evidence verifies
its economic effect; disappearance from a listing never implies absence.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from ..adapters.sqlite_access import open_readonly_sqlite
from ..adapters.sqlite_migrations import (
    enable_wal,
    execute_schema,
    inspect_versioned_schema,
    preflight_schema,
)
from ..adapters.wallex_account_read import (
    ReadUncertain,
    parse_account_json,
    parse_fee_rates,
)
from ..adapters.wallex_order_evidence import (
    incremental_fills,
    merge_agreeing_order_observations,
    validate_order_evidence,
    validate_order_identity,
    validate_order_pages,
)
from ..contracts.account_receipt import service_receipts
from ..domain.account_observations import project_account
from ..domain.market_models import decimal, fields
from ..domain.research_arithmetic import research_decimal_context

SCHEMA = """
CREATE TABLE external_order_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    raw_status TEXT NOT NULL,
    filled_observed TEXT,
    settlement TEXT NOT NULL CHECK(settlement='UNKNOWN'),
    economic_effect TEXT NOT NULL CHECK(economic_effect='UNVERIFIED'),
    authority TEXT NOT NULL CHECK(authority='READ_ONLY')
);
CREATE INDEX external_order_lookup ON external_order_events(account_id, client_id, sequence);
CREATE TRIGGER external_orders_no_update BEFORE UPDATE ON external_order_events
BEGIN SELECT RAISE(ABORT, 'external observation events are immutable'); END;
CREATE TRIGGER external_orders_no_delete BEFORE DELETE ON external_order_events
BEGIN SELECT RAISE(ABORT, 'external observation events are immutable'); END;
PRAGMA user_version=1;
"""

SNAPSHOT_SCHEMA = """
CREATE TABLE external_account_snapshots (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    snapshot_json TEXT NOT NULL
);
CREATE INDEX external_account_lookup ON external_account_snapshots(account_id, sequence);
CREATE TRIGGER external_accounts_no_update BEFORE UPDATE ON external_account_snapshots
BEGIN SELECT RAISE(ABORT, 'external account snapshots are immutable'); END;
CREATE TRIGGER external_accounts_no_delete BEFORE DELETE ON external_account_snapshots
BEGIN SELECT RAISE(ABORT, 'external account snapshots are immutable'); END;
PRAGMA user_version=2;
"""

_SCHEMA_VERSIONS = {0: (), 1: (SCHEMA,), 2: (SCHEMA, SNAPSHOT_SCHEMA)}

_TRANSPORTS = {"MANUAL_IMPORT", "EXECUTOR_SERVICE_WINHTTP", "INTERACTIVE_USER_GET"}
_MAX_SNAPSHOT = 1_048_576


def _sanitize_balances(rows: list) -> dict:
    balances = {}
    for row in rows:
        if row.get("spendable") is not None or row.get("protectable") is not None:
            raise ValueError("observed balances cannot be money authority")
        asset = row["asset"]
        if not isinstance(asset, str) or asset.upper() in balances:
            raise ValueError("invalid or duplicate balance asset")
        balances[asset.upper()] = {"value": row["venue_value"], "locked": row["venue_locked"]}
    return balances


def _sanitize_orders(rows: list, account_id: str) -> list:
    orders = []
    for row in rows:
        if row.get("account_id") != account_id \
            or row.get("origin") != "EXTERNAL_MANUAL_UNVERIFIED" \
            or row.get("settlement") != "UNKNOWN" or row.get("economic_effect") != "UNVERIFIED" \
            or row.get("funded_trade") is not False:
            raise ValueError("not a sanitized external/manual order")
        orders.append({"client_id": row["client_id"], "status": row["raw_status"],
                       "symbol": row.get("symbol"), "filled": row.get("filled_observed")})
    return orders


def _sanitize_exposure(rows: list) -> list:
    exposure = []
    for row in rows:
        if row.get("managed") is not False or row.get("status") != "UNVERIFIED" \
            or row.get("spendable") is not None or row.get("protectable") is not None:
            raise ValueError("external exposure cannot be managed money")
        exposure.append({"account_id": row["account_id"], "product": row["raw_product"],
                         "obligation_asset": row.get("obligation_asset"), "obligation": row.get("obligation")})
    return exposure


def _sanitize_snapshot(snapshot: dict, fee_rates: dict | None, transport: str) -> dict:
    if not isinstance(snapshot, dict) or snapshot.get("state") != "OBSERVED" \
        or snapshot.get("authority") != "READ_ONLY" or snapshot.get("source") != "VENUE_EXTERNAL":
        raise ValueError("external Journal requires read-only venue observation")
    if snapshot.get("funded_authority", False) is not False \
        or snapshot.get("permission_status", "UNVERIFIED") != "UNVERIFIED":
        raise ValueError("external account authority must remain unverified")
    if any(not isinstance(snapshot.get(key), list) for key in ("balances", "orders", "exposure")):
        raise ValueError("invalid account snapshot collections")
    try:
        if transport not in _TRANSPORTS:
            raise ValueError("invalid external observation transport")
        balances = _sanitize_balances(snapshot["balances"])
        orders = _sanitize_orders(snapshot["orders"], snapshot["account_id"])
        exposure = _sanitize_exposure(snapshot["exposure"])
        clean = project_account(snapshot["account_id"], snapshot["observed_at"],
                                balances=balances, orders=orders, exposure=exposure)
        fees = None if fee_rates is None else parse_fee_rates({"success": True, "result": {
            symbol: {"makerFeeRate": row["maker"], "takerFeeRate": row["taker"]}
            for symbol, row in fee_rates.items()
        }})
    except (KeyError, TypeError, AttributeError, ReadUncertain):
        raise ValueError("invalid sanitized account snapshot") from None
    out = {**clean, "fee_rates": fees, "transport": transport,
           "permission_status": "UNVERIFIED", "funded_authority": False}
    orders_by_id = {row["client_id"]: row for row in clean["orders"]}
    if "order_pages" in snapshot:
        out["order_pages"] = validate_order_pages(snapshot["order_pages"])
    if "order_evidence" in snapshot:
        out["order_evidence"] = validate_order_evidence(snapshot["order_evidence"])
    detailed = _order_details(out)
    for row in detailed:
        linked = orders_by_id.get(row["client_id"])
        if linked is None or linked["symbol"] != row["symbol"] or linked["raw_status"] != row["raw_status"] or (
            linked["filled_observed"] is None or Decimal(linked["filled_observed"]) != Decimal(row["executed_qty"])
        ):
            raise ValueError("order evidence differs from account observation")
    if "service_receipts" in snapshot:
        if transport != "EXECUTOR_SERVICE_WINHTTP" or snapshot["account_id"] != "main":
            raise ValueError("service receipts require the main service account")
        out["service_receipts"] = service_receipts(snapshot["service_receipts"])
        if any(receipt["resource"] == "ORDER_STATUS" and receipt["client_id"] not in orders_by_id
               for receipt in out["service_receipts"]):
            raise ValueError("order receipt differs from account observation")
        pages = {("OPEN_ORDERS" if page["kind"] == "OPEN" else "ORDER_HISTORY",
                  str(page["requested_page"]), str(page["requested_per_page"])) for page in out.get("order_pages", [])}
        if any(receipt["resource"] in ("OPEN_ORDERS", "ORDER_HISTORY")
               and (receipt["resource"], receipt["page"], receipt["per_page"]) not in pages
               for receipt in out["service_receipts"]):
            raise ValueError("page receipt differs from account observation")
    return out


def _order_details(snapshot):
    return merge_agreeing_order_observations(
        snapshot.get("order_evidence", []), *(page["orders"] for page in snapshot.get("order_pages", [])))


def _decode_snapshot(account_id, row):
    if not isinstance(row[1], str) or len(row[1].encode("utf-8")) > _MAX_SNAPSHOT:
        raise ValueError("invalid persisted account snapshot")
    try:
        saved = parse_account_json(row[1].encode("utf-8"))
        if not isinstance(saved, dict) or saved.get("account_id") != account_id \
            or _utc(saved.get("observed_at")) != row[0]:
            raise ValueError("invalid persisted account snapshot")
        return _sanitize_snapshot(saved, saved.get("fee_rates"), saved.get("transport"))
    except ReadUncertain:
        raise ValueError("invalid persisted account snapshot") from None


def _utc(text: str) -> str:
    try:
        stamp = datetime.fromisoformat(text)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("invalid external observation time") from None
    if stamp.utcoffset() is None:
        raise ValueError("external observation time needs timezone")
    try:
        return stamp.astimezone(UTC).isoformat(timespec="microseconds")
    except OverflowError:
        raise ValueError("external observation time is out of range") from None


def _schema_version(conn):
    return inspect_versioned_schema(conn, _SCHEMA_VERSIONS,
                                    ValueError("unsupported external journal version, layout or immutability guards"))


def _balance_totals(snapshot, basis):
    totals = {}
    for row in snapshot["balances"]:
        if any(len(row[key]) > 80 for key in ("venue_value", "venue_locked")):
            raise ValueError("balance exceeds comparison precision bound")
        value, locked = Decimal(row["venue_value"]), Decimal(row["venue_locked"])
        if basis == "VALUE_IS_TOTAL" and locked > value:
            raise ValueError("locked balance exceeds declared total")
        totals[row["asset"]] = value if basis == "VALUE_IS_TOTAL" else value + locked
    return totals


def _reported_fill_deltas(fills, side, base, quote):
    expected = defaultdict(Decimal, {base: Decimal(0), quote: Decimal(0)})
    sign = 1 if side == "BUY" else -1
    for row in fills:
        qty, price, fee = (Decimal(row[k]) for k in ("quantity", "price", "fee"))
        expected[base] += sign * qty
        expected[quote] -= sign * qty * price
        expected[row["fee_asset"]] -= fee
    return expected


def _balance_residuals(old, new, expected):
    rows = []
    for asset in sorted(old.keys() | new.keys() | expected.keys()):
        delta = new[asset] - old[asset] if asset in old and asset in new else None
        target = expected.get(asset, Decimal(0))
        residual = None if delta is None else delta - target
        rows.append({"asset": asset, "expected_delta": format(target, "f"),
                     "observed_delta": None if delta is None else format(delta, "f"),
                     "residual": None if residual is None else format(residual, "f") if residual else "0"})
    return rows


def _validate_order_selection(orders, *, allow_empty=False):
    """Require bounded, distinct orders with explicit asset denominations."""
    if type(orders) is not list or not (0 if allow_empty else 1) <= len(orders) <= 64:
        raise ValueError("one through 64 explicitly selected orders required (zero only in a movement scenario)")
    seen = set()
    for order in orders:
        if type(order) is not dict or set(order) != {"client_id", "base_asset", "quote_asset"}:
            raise ValueError("explicit order identity and asset denominations required")
        ident = order["client_id"]
        if not isinstance(ident, str) or not 1 <= len(ident) <= 96 or ident in seen:
            raise ValueError("bounded distinct order identities required")
        seen.add(ident)
        base, quote = order["base_asset"], order["quote_asset"]
        if (any(not isinstance(asset, str) or not re.fullmatch(r"[A-Z0-9]{1,20}", asset)
                for asset in (base, quote)) or base == quote):
            raise ValueError("invalid or identical asset denominations")


_MOVEMENT_SIGNS = {"DEPOSIT": 1, "WITHDRAWAL": -1, "TRANSFER_IN": 1, "TRANSFER_OUT": -1,
                   "FINANCING_CREDIT": 1, "FINANCING_DEBIT": -1, "NONTRADE_FEE": -1}


def _validate_movements(rows, start, end):
    if type(rows) is not list or not 1 <= len(rows) <= 128:
        raise ValueError("one through 128 declared movements required")
    seen, movements = set(), []
    for row in rows:
        fields(row, "movement_id asset kind amount effective_at evidence_ref")
        ident = row["movement_id"]
        if not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", ident) or ident in seen:
            raise ValueError("bounded distinct movement identities required")
        seen.add(ident)
        asset, kind, evidence = (row[key] for key in ("asset", "kind", "evidence_ref"))
        if not isinstance(asset, str) or not re.fullmatch(r"[A-Z0-9]{1,20}", asset):
            raise ValueError("invalid movement asset")
        if not isinstance(kind, str) or kind not in _MOVEMENT_SIGNS:
            raise ValueError("unsupported movement kind")
        if not isinstance(evidence, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", evidence):
            raise ValueError("bounded movement evidence reference required")
        amount = decimal(row["amount"], "movement amount", positive=True)
        stamp = row["effective_at"]
        if not isinstance(stamp, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", stamp
        ):
            raise ValueError("movement effective time must be zoned ISO time with at most six fractional digits")
        at = _utc(stamp)
        if not start < at <= end:
            raise ValueError("movement effective time must be inside the comparison interval")
        movements.append({**row, "amount": format(amount, "f"), "effective_at": at})
    return sorted(movements, key=lambda row: (row["effective_at"], row["movement_id"]))


def _interval_summary(intervals, overall):
    missing = {"INSUFFICIENT_ORDER_EVIDENCE", "INCOMPLETE_BALANCE_EVIDENCE"}
    incomplete = sum(row["status"] in missing for row in intervals)
    unexplained = sum(row["status"] == "UNEXPLAINED_BALANCE_CHANGE" for row in intervals)
    if incomplete or overall["status"] in missing:
        status = "INCOMPLETE_INTERVAL_EVIDENCE"
    elif unexplained or overall["status"] == "UNEXPLAINED_BALANCE_CHANGE":
        status = "UNEXPLAINED_INTERVAL_CHANGE"
    else:
        status = overall["status"]
    return {"status": status, "intervals": intervals, "end_to_end": overall,
            "incomplete_interval_count": incomplete, "unexplained_interval_count": unexplained}


def _adjusted_movement_rows(fill_rows, movements):
    reported = {row["asset"]: row for row in fill_rows}
    with research_decimal_context(256):
        deltas = defaultdict(Decimal)
        for movement in movements:
            deltas[movement["asset"]] += _MOVEMENT_SIGNS[movement["kind"]] * Decimal(movement["amount"])
        rows = []
        for asset in sorted(reported.keys() | deltas.keys()):
            fill = reported.get(asset, {})
            fill_delta = Decimal(fill.get("expected_delta", "0"))
            expected = fill_delta + deltas[asset]
            observed = fill.get("observed_delta")
            residual = None if observed is None else Decimal(observed) - expected
            rows.append({"asset": asset, "reported_fill_delta": format(fill_delta, "f"),
                         "declared_movement_delta": format(deltas[asset], "f"),
                         "expected_delta": format(expected, "f"), "observed_delta": observed,
                         "residual": None if residual is None else format(residual, "f") if residual else "0"})
    return rows


def _movement_interval(report, movements):
    out = {key: report[key] for key in ("before_at", "after_at", "before_sha256", "after_sha256")}
    out.update(status="INSUFFICIENT_ORDER_EVIDENCE", assets=[],
               movement_ids=[row["movement_id"] for row in movements])
    if report["status"] == "INSUFFICIENT_ORDER_EVIDENCE":
        return out
    rows = _adjusted_movement_rows(report["assets"], movements)
    if any(row["residual"] is None for row in rows):
        status = "INCOMPLETE_BALANCE_EVIDENCE"
    elif any(Decimal(row["residual"]) != 0 for row in rows):
        status = "UNEXPLAINED_BALANCE_CHANGE"
    else:
        status = "MATCHES_DECLARED_ORDER_AND_MOVEMENT_DELTAS"
    return {**out, "status": status, "assets": rows}


def _movement_scenario(intervals, overall, movements):
    adjusted = [_movement_interval(row, [move for move in movements
                if row["before_at"] < move["effective_at"] <= row["after_at"]]) for row in intervals]
    return {**_interval_summary(adjusted, _movement_interval(overall, movements)),
            "declared_movements": movements, "movement_evidence_verified": False,
            "collection_complete": False, "settlement": "UNKNOWN", "economic_effect": "UNVERIFIED",
            "authority": "READ_ONLY", "funded_authority": False, "origin_authenticated": False,
            "snapshot_atomic": False}


class ExternalJournal:
    """Append-only display projection. This is NOT the Executor money ledger."""
    def __init__(self, path: Path, *, readonly: bool = False):
        path = Path(path)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("external journal must be a regular unsymlinked file")
        self.readonly = readonly
        if readonly:
            if not path.is_file():
                raise ValueError("external journal unavailable")
            self.conn = open_readonly_sqlite(path)
            try:
                self.conn.execute("BEGIN")
                if _schema_version(self.conn) != 2:
                    raise ValueError("external journal requires its current schema for inspection")
            except BaseException:
                self.conn.close()
                raise
            return
        self.conn = sqlite3.connect(path)
        try:
            self.conn.execute("PRAGMA busy_timeout=5000")
            preflight_schema(self.conn, _schema_version)
            enable_wal(self.conn)
            self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("BEGIN IMMEDIATE")
            version = _schema_version(self.conn)
            if version in (0, 1):
                execute_schema(self.conn, (SCHEMA if version == 0 else "") + SNAPSHOT_SCHEMA)
            if _schema_version(self.conn) != 2:
                raise ValueError("external journal migration incomplete")
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            self.conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.conn.close()

    def record(self, snapshot: dict, *, fee_rates: dict | None = None,
               transport: str = "MANUAL_IMPORT") -> int:
        """Atomically append the snapshot and order changes; return changed order count."""
        if self.readonly:
            raise ValueError("external journal is read-only")
        snapshot = _sanitize_snapshot(snapshot, fee_rates, transport)
        serialized = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(serialized.encode("utf-8")) > _MAX_SNAPSHOT:
            raise ValueError("external account snapshot exceeds size limit")
        account = snapshot["account_id"]
        observed_at = _utc(snapshot["observed_at"])
        written, previously_seen = 0, set()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if _schema_version(self.conn) != 2:
                raise ValueError("external journal schema changed")
            previous_at = self.conn.execute(
                "SELECT MAX(observed_at) FROM ("
                "SELECT observed_at FROM external_account_snapshots WHERE account_id=? UNION ALL "
                "SELECT observed_at FROM external_order_events WHERE account_id=?)", (account, account),
            ).fetchone()[0]
            if previous_at is not None and observed_at < previous_at:
                raise ValueError("stale external account snapshot")
            for item in snapshot["orders"]:
                ident, status = item["client_id"], item["raw_status"]
                amount = None if item["filled_observed"] is None else Decimal(item["filled_observed"])
                previous = self.conn.execute(
                    "SELECT observed_at,raw_status,filled_observed FROM external_order_events "
                    "WHERE account_id=? AND client_id=? ORDER BY sequence DESC LIMIT 1",
                    (account, ident),
                ).fetchone()
                if previous is not None:
                    previously_seen.add(ident)
                    if observed_at < previous[0]:
                        raise ValueError("stale external order observation")
                    prev_amount = Decimal(previous[2]) if previous[2] is not None else None
                    if amount is not None and prev_amount is not None and amount < prev_amount:
                        raise ValueError("regressed cumulative fill observation")
                    if status == previous[1] and (
                        amount is None or (prev_amount is not None and amount == prev_amount)
                    ):
                        continue
                    if amount is None and prev_amount is not None:
                        amount = prev_amount
                self.conn.execute(
                    "INSERT INTO external_order_events(account_id,client_id,observed_at,raw_status,"
                    "filled_observed,settlement,economic_effect,authority) VALUES(?,?,?,?,?,?,?,?)",
                    (account, ident, observed_at, status,
                     None if amount is None else format(amount, "f"), "UNKNOWN", "UNVERIFIED", "READ_ONLY"),
                )
                written += 1
            self._verify_order_history(snapshot, previously_seen)
            self.conn.execute(
                "INSERT INTO external_account_snapshots(account_id,observed_at,snapshot_json) VALUES(?,?,?)",
                (account, observed_at, serialized),
            )
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        return written

    def latest_snapshot(self, account_id: str = "main", *, at: datetime | None = None) -> dict | None:
        """Read the newest account receipt available at a historical cutoff."""
        try:
            cutoff = _utc(at.isoformat()) if at is not None else None
            row = self.conn.execute(
                "SELECT observed_at,snapshot_json FROM external_account_snapshots WHERE account_id=? "
                "AND (? IS NULL OR observed_at<=?) ORDER BY observed_at DESC, sequence DESC LIMIT 1",
                (account_id, cutoff, cutoff),
            ).fetchone()
        except sqlite3.Error:
            raise ValueError("persisted account snapshot unavailable") from None
        if row is None:
            return None
        return _decode_snapshot(account_id, row)

    def _exact_snapshot(self, account_id, at):
        rows = self.conn.execute(
            "SELECT DISTINCT snapshot_json FROM external_account_snapshots "
            "WHERE account_id=? AND observed_at=? LIMIT 2", (account_id, at),
        ).fetchall()
        if not rows:
            raise ValueError("exact external snapshot unavailable")
        if len(rows) != 1:
            raise ValueError("ambiguous external snapshot cutoff")
        raw = rows[0][0]
        return _decode_snapshot(account_id, (at, raw)), hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def compare_reported_fills(self, *, account_id, before_at, after_at, balance_basis,
                               client_id=None, base_asset=None, quote_asset=None, orders=None):
        """Compare saved receipts against an explicit set of reported orders.

        Orders share one before/after balance interval, so aggregate their
        signed deltas before computing residuals. No missing fill is zero.
        This does not establish an exclusive cause or venue settlement.
        """
        batch = orders is not None
        if batch:
            if any(value is not None for value in (client_id, base_asset, quote_asset)):
                raise ValueError("use either one order or an explicit order set")
        else:
            orders = [{"client_id": client_id, "base_asset": base_asset, "quote_asset": quote_asset}]
        _validate_order_selection(orders)
        return self._compare_selected_fills(account_id, before_at, after_at, balance_basis, orders, batch=batch)

    def _compare_selected_fills(self, account_id, before_at, after_at, balance_basis, orders, *, batch=True):
        if not self.readonly:
            raise ValueError("balance comparison requires a read-only journal snapshot")
        if not isinstance(account_id, str) or not 1 <= len(account_id) <= 96:
            raise ValueError("bounded account and order identities required")
        before_at, after_at = _utc(before_at), _utc(after_at)
        if before_at >= after_at:
            raise ValueError("balance comparison needs increasing observation times")
        if balance_basis not in ("VALUE_IS_TOTAL", "VALUE_PLUS_LOCKED"):
            raise ValueError("explicit balance basis required")
        before, before_hash = self._exact_snapshot(account_id, before_at)
        after, after_hash = self._exact_snapshot(account_id, after_at)
        report = {"account_id": account_id, "before_at": before_at, "after_at": after_at,
                  "before_sha256": before_hash, "after_sha256": after_hash, "balance_basis": balance_basis,
                  "settlement": "UNKNOWN", "economic_effect": "UNVERIFIED", "authority": "READ_ONLY",
                  "funded_authority": False, "origin_authenticated": False, "snapshot_atomic": False,
                  "status": "INSUFFICIENT_ORDER_EVIDENCE", "newly_reported_fills": None, "assets": []}
        first, last = ({row["client_id"]: row for row in _order_details(s)} for s in (before, after))
        observed = []
        with research_decimal_context(256):
            expected = defaultdict(Decimal)
            for order in orders:
                ident, base, quote = (order[key] for key in ("client_id", "base_asset", "quote_asset"))
                fills = None
                if ident in first and ident in last:
                    if last[ident]["symbol"] != base + quote:
                        raise ValueError("declared denominations do not match order symbol")
                    fills = incremental_fills(first[ident], last[ident])
                observed.append({**order, "newly_reported_fills": None if fills is None else len(fills)})
                if fills is not None:
                    for asset, delta in _reported_fill_deltas(fills, last[ident]["side"], base, quote).items():
                        expected[asset] += delta
            if batch:
                report["orders"] = observed
                report["collection_complete"] = False
            else:
                report.update(orders[0])
            if any(row["newly_reported_fills"] is None for row in observed):
                return report
            old, new = (_balance_totals(s, balance_basis) for s in (before, after))
            rows = _balance_residuals(old, new, expected)
        count = sum(row["newly_reported_fills"] for row in observed)
        report.update(newly_reported_fills=count, assets=rows)
        if any(row["residual"] is None for row in rows):
            report["status"] = "INCOMPLETE_BALANCE_EVIDENCE"
        elif any(Decimal(row["residual"]) != 0 for row in rows):
            report["status"] = "UNEXPLAINED_BALANCE_CHANGE"
        else:
            report["status"] = ("MATCHES_DECLARED_FILL_DELTAS" if count else
                                "NO_NEW_REPORTED_FILLS" if orders else "NO_ORDERS_SELECTED")
        return report

    def compare_fill_intervals(self, *, account_id, checkpoints, balance_basis, orders, declared_movements=None):
        """Keep interval residuals visible even when the end-to-end balance matches."""
        if not self.readonly:
            raise ValueError("balance comparison requires a read-only journal snapshot")
        if type(checkpoints) is not list or not 2 <= len(checkpoints) <= 33:
            raise ValueError("two through 33 explicit balance checkpoints required")
        times = [_utc(value) for value in checkpoints]
        if any(before >= after for before, after in zip(times, times[1:])):
            raise ValueError("balance checkpoints must be strictly increasing")
        _validate_order_selection(orders, allow_empty=declared_movements is not None)
        movements = None if declared_movements is None else _validate_movements(declared_movements, times[0], times[-1])
        intervals = [self._compare_selected_fills(account_id, before, after, balance_basis, orders)
                     for before, after in zip(times, times[1:])]
        overall = (intervals[0] if len(intervals) == 1 else
                   self._compare_selected_fills(account_id, times[0], times[-1], balance_basis, orders))
        report = {"account_id": account_id, "checkpoints": times, "balance_basis": balance_basis,
                  **_interval_summary(intervals, overall),
                  "collection_complete": False, "settlement": "UNKNOWN", "economic_effect": "UNVERIFIED",
                  "authority": "READ_ONLY", "funded_authority": False, "origin_authenticated": False,
                  "snapshot_atomic": False}
        if movements is not None:
            report["movement_scenario"] = _movement_scenario(intervals, overall, movements)
        return report

    def _verify_order_history(self, snapshot, previously_seen):
        """Check the latest known terms and latest complete fill witness.

        Search backwards only for previously observed IDs. Sparse snapshots
        cannot erase prior evidence. All checks run inside the append lock.
        """
        details = {row["client_id"]: row for row in _order_details(snapshot)
                   if row["client_id"] in previously_seen}
        symbols = {row["client_id"]: row["symbol"] for row in snapshot["orders"]
                   if row["client_id"] in previously_seen and row["symbol"] is not None}
        need_terms = set(details)
        need_fills = {key for key, row in details.items() if row["fills"]}
        if not (symbols or need_terms or need_fills):
            return
        account_id = snapshot["account_id"]
        cursor = self.conn.execute(
            "SELECT observed_at,snapshot_json FROM external_account_snapshots WHERE account_id=? "
            "ORDER BY sequence DESC", (account_id,))
        try:
            for stored in cursor:
                old = _decode_snapshot(account_id, stored)
                for row in old["orders"]:
                    key = row["client_id"]
                    if key in symbols and row["symbol"] is not None:
                        if symbols.pop(key) != row["symbol"]:
                            raise ValueError("historical order symbol changed; separate review required")
                for row in _order_details(old):
                    key = row["client_id"]
                    if key in need_terms:
                        validate_order_identity(row, details[key])
                        need_terms.remove(key)
                    if key in need_fills and row["fills"]:
                        incremental_fills(row, details[key])
                        need_fills.remove(key)
                if not (symbols or need_terms or need_fills):
                    break
        finally:
            cursor.close()

    def events(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT sequence,account_id,client_id,observed_at,raw_status,filled_observed,"
            "settlement,economic_effect,authority FROM external_order_events ORDER BY sequence"
        ).fetchall()
        keys = ("sequence", "account_id", "client_id", "observed_at", "raw_status",
                "filled_observed", "settlement", "economic_effect", "authority")
        return [dict(zip(keys, row)) for row in rows]
