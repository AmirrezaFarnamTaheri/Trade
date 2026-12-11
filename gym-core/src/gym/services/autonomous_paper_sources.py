"""Immutable native market snapshots and bounded causal replay preflight."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.store import MIGRATIONS, MarketDB
from ..domain.autonomous_paper import MAX_BOOK_ROWS, MAX_SNAPSHOT_BYTES, SCHEMA_V2
from ..domain.bars import BarSpec, qualified
from ..domain.decision_workflow import amount, integer
from ..domain.market_models import instant
from ..domain.model import QualityLimits, iso
from .data_portal import DataPortal
from .local_data_files import read_pinned


def file_digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def source_location(*, market_root, adapted_manifest, adapted_manifest_sha256):
    if (market_root is None) == (adapted_manifest is None):
        raise ValueError("exactly one native market root or adapted manifest is required")
    if market_root is not None:
        if adapted_manifest_sha256 is not None:
            raise ValueError("native market input cannot use an adaptation manifest hash")
        return {"kind": "NATIVE_MARKET_DB", "path": str(Path(market_root).resolve())}
    from ..domain.decision_contracts import digest_ref

    digest_ref(adapted_manifest_sha256, "adapted manifest")
    return {"kind": "ADAPTED_LOCAL_DATA", "path": str(Path(adapted_manifest).resolve()),
            "manifest_sha256": adapted_manifest_sha256}


def _backup_native(source, destination):
    if source.is_symlink() or not source.is_file():
        raise ValueError("native market input requires an existing regular market.db")
    with closing(MarketDB(source, readonly=True).c) as origin, closing(sqlite3.connect(destination)) as copied:
        origin.execute("BEGIN")
        size = origin.execute("PRAGMA page_count").fetchone()[0] * origin.execute("PRAGMA page_size").fetchone()[0]
        if size > MAX_SNAPSHOT_BYTES:
            raise ValueError("native market snapshot exceeds 512 MiB; use a bounded adapted archive")
        origin.backup(copied)
    return {"clock_basis": "NATIVE_STORED_AVAILABILITY", "observed_data_authenticated": False,
            "quote_model": "NATIVE_ARCHIVE_ROWS"}


def freeze_source(root, location):
    directory = Path(root) / "autonomous-inputs"
    if directory.is_symlink():
        raise ValueError("autonomous input directory cannot be a link")
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="freeze-", dir=directory) as temporary:
        snapshot = Path(temporary) / "market.db"
        if location["kind"] == "NATIVE_MARKET_DB":
            provenance = _backup_native(Path(location["path"]) / "market.db", snapshot)
        else:
            from .autonomous_paper_adaptation import project_adapted_market

            provenance = project_adapted_market(location, snapshot)
        with closing(sqlite3.connect(snapshot)) as copied:
            if copied.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("frozen native market snapshot failed integrity verification")
            copied.execute("PRAGMA journal_mode=DELETE")
        size = snapshot.stat().st_size
        if size > MAX_SNAPSHOT_BYTES:
            raise ValueError("adapted market snapshot exceeds 512 MiB")
        sha = file_digest(snapshot)
        target = directory / (sha + ".sqlite3")
        if target.is_symlink():
            raise ValueError("frozen market artifact cannot be a link")
        try:
            os.link(snapshot, target)
        except FileExistsError:
            if file_digest(target) != sha:
                raise ValueError("frozen market artifact has conflicting bytes") from None
        with target.open("rb") as handle:
            os.fsync(handle.fileno())
        if os.name == "posix":
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    return {"location": location, "snapshot_sha256": sha, "bytes": size,
            "artifact": "autonomous-inputs/" + sha + ".sqlite3", **provenance}


@contextmanager
def frozen_market(root, source):
    path = Path(root) / "autonomous-inputs" / (source["snapshot_sha256"] + ".sqlite3")
    try:
        _, captured = read_pinned(path, source["snapshot_sha256"], MAX_SNAPSHOT_BYTES)
    except ValueError:
        raise ValueError("frozen market source is missing or changed") from None
    if len(captured) != source["bytes"]:
        raise ValueError("frozen market source is missing or changed")
    database = _MemoryMarketDB(captured)
    try:
        yield database
    finally:
        database.c.close()


class _MemoryMarketDB(MarketDB):
    """Native query interface over the exact verified bytes, with no second path read."""

    def __init__(self, captured):
        self.c = sqlite3.connect(":memory:", isolation_level=None)
        try:
            self.c.deserialize(captured)
            self.c.execute("PRAGMA query_only=ON")
            self.schema_version = self.c.execute("PRAGMA user_version").fetchone()[0]
            if self.schema_version not in (6, 7, len(MIGRATIONS)):
                raise ValueError("unsupported frozen native market schema")
        except BaseException:
            self.c.close()
            raise


def market_preflight(database, request):
    _validate_native_clocks(database, request)
    start, end = instant(request["from"]), instant(request["to"])
    total, reports = 0, []
    for account in request["accounts"]:
        portal = DataPortal(database, venue=account["venue"])
        rows = []
        for symbol in account["symbols"]:
            instrument = portal.instrument(symbol)
            stored = database.c.execute("SELECT kind FROM instruments WHERE instrument_id=?",
                                       (portal.instrument_key(symbol),)).fetchone()
            if stored != ("SPOT",) or instrument.kind != "SPOT" or instrument.quote != account["quote_asset"]:
                raise ValueError("native instrument cannot cross its declared spot account/currency scope")
            count = database.c.execute("SELECT COUNT(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? "
                "AND ts_avail>=? AND ts_avail<? LIMIT ?)",
                (portal.instrument_key(symbol), iso(start), iso(end), MAX_BOOK_ROWS + 1)).fetchone()[0]
            total += count
            if total > MAX_BOOK_ROWS:
                raise ValueError("autonomous portfolio observation workload exceeds 200000 rows")
            terms = _terms_cover(portal, symbol, start, end)
            rows.append({"symbol": symbol, "observations": count, "terms_cover_window": terms,
                         **_decision_freshness(portal, symbol, start, end, request["resolution"])})
        report = {"markets": rows, "reason": "MISSING_INSTRUMENT_TERMS" if not all(row["terms_cover_window"] for row in rows)
                  else "NO_MARKET_OBSERVATIONS" if not all(row["observations"] for row in rows) else None}
        if request["schema"] == SCHEMA_V2:
            _shared_source_preflight(portal, account, start, end, report)
        reports.append(report)
    return reports


def _shared_source_preflight(portal, account, start, end, report):
    from .portfolio_replay.opening_inventory import opening_marks
    from .rules import RuleService

    for symbol in account["symbols"]:
        duplicate = portal.db.c.execute("SELECT ts_avail FROM book_top WHERE instrument_id=? AND ts_avail>=? "
            "AND ts_avail<? GROUP BY ts_avail HAVING COUNT(*)>1 LIMIT 1",
            (portal.instrument_key(symbol), iso(start), iso(end))).fetchone()
        if duplicate:
            raise ValueError("shared execution requires unambiguous stored book receipt clocks")
    instruments = {symbol: portal.instrument(symbol) for symbol in account["symbols"]}
    try:
        marked = opening_marks(portal, instruments, account["opening_holdings"], start, RuleService(portal.db).load(start)[1])
        report["opening_inventory"] = {"status": "MARKED", "assets": marked}
    except ValueError as error:
        if str(error) != "opening inventory requires a fresh strictly prior qualified mark":
            raise
        report["opening_inventory"] = {"status": "UNVALUED", "assets": account["opening_holdings"]}
        report["reason"] = report["reason"] or "NO_FRESH_PRIOR_OPENING_MARK"


def _validate_native_clocks(database, request):
    """Reject noncanonical ordering keys before any SQL clock comparison."""
    @lru_cache(maxsize=4096)
    def canonical(stamp):
        try:
            parsed = instant(stamp)
            if iso(parsed) == stamp:
                return parsed
        except (TypeError, ValueError):
            pass
        raise ValueError("native market clocks require canonical fixed-width UTC timestamps")

    count = 0
    keys = sorted({account["venue"] + ":" + symbol for account in request["accounts"] for symbol in account["symbols"]})
    for stamps in _stored_ordering_clocks(database, keys):
        for stamp in stamps:
            if stamp is not None:
                count += 1
                if count > 2_000_000:
                    raise ValueError("native archive clock-validation workload exceeds 2000000 values")
                canonical(stamp)
    _clock_relations(database, keys)


def _stored_ordering_clocks(database, keys):
    yield from database.c.execute("SELECT ts FROM regime_events")
    for key in keys:
        yield from database.c.execute("SELECT valid_from,valid_to FROM instrument_specs WHERE instrument_id=?", (key,))
        columns = "ts_avail,ts_recv,ts_event,ts_pub" if database.schema_version >= 8 else "ts_avail"
        yield from database.c.execute(f"SELECT {columns} FROM book_top WHERE instrument_id=?", (key,))


def _clock_relations(database, keys):
    if database.schema_version < 8:
        return
    for key in keys:
        invalid = database.c.execute("SELECT 1 FROM book_top WHERE instrument_id=? AND (ts_recv>ts_avail "
            "OR clock_status NOT IN ('EVENT_CLOCK_PROVEN','EVENT_CLOCK_UNPROVEN') "
            "OR (clock_status='EVENT_CLOCK_PROVEN' AND (ts_event IS NULL OR ts_event>ts_avail))) LIMIT 1", (key,)).fetchone()
        if invalid:
            raise ValueError("native market availability cannot precede receipt or proven event clocks")


def _decision_freshness(portal, symbol, start, end, resolution):
    spec, latest = BarSpec(resolution), {}
    for top in portal.iter_tops(symbol, start, end):
        if qualified(top):
            close = spec.bucket(top.ts_avail) + spec.step
            if close <= end:
                latest[close] = top.ts_avail
    fresh = sum((close - available).total_seconds() <= QualityLimits().stale_s
                for close, available in latest.items())
    return {"qualified_closed_bar_candidates": len(latest), "fresh_prior_quotes_at_bar_close": fresh,
            "decision_quote_freshness_seconds": QualityLimits().stale_s}


def _terms_cover(portal, symbol, start, end):
    rows = portal.db.c.execute("SELECT valid_from,valid_to,spec FROM instrument_specs WHERE instrument_id=? "
        "AND valid_from<? AND (valid_to IS NULL OR valid_to>?) ORDER BY valid_from,rowid",
        (portal.instrument_key(symbol), iso(end), iso(start))).fetchall()
    through = start
    for begin, finish, encoded in rows:
        if instant(begin) > through:
            return False
        terms = json.loads(encoded)
        if type(terms) is not dict:
            return False
        try:
            precision = terms.get("stepSize")
            if type(precision) is str and precision.isdigit() and len(precision) <= 2:
                precision = int(precision)
            integer(precision, "native quantity precision", 0, 18)
            amount(str(terms["minQty"]), "native minimum quantity")
            amount(str(terms["minNotional"]), "native minimum notional")
        except (KeyError, ValueError):
            return False
        through = max(through, instant(finish) if finish is not None else end)
    return through >= end
