"""Append-only local experiment/attempt evidence; never a selection or funding gate."""
import json
import re
import sqlite3
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from ..adapters.run_store import load_verified_run, save_run
from ..adapters.sqlite_migrations import enable_wal, execute_schema, preflight_schema
from ..domain.bars import BarSpec
from ..domain.market_models import decimal, fields, instant, rate
from ..domain.model import iso, now_utc
from ..domain.registry import create_strategy
from ..domain.sim import CostModel
from ..domain.strategy import digest
from .data_portal import DataPortal
from .experiment_registry_schema import (
    JOURNAL_SCHEMAS,
    SCHEMA,
    schema_version,
    verify_schema,
)
from .paper import PaperDataUnavailable, paper
from .process_owner import process_status
from .research_protocol import ResearchProtocol, _engine_digest


class RegistryEventView:
    """Event operations on one explicitly scoped journal in a caller-owned transaction."""

    _events_table = "main.events"

    def __init__(self, conn, root, *, store, schema):
        if store not in ("demo", "live") or schema not in JOURNAL_SCHEMAS:
            raise ValueError("invalid scoped experiment journal")
        if not conn.in_transaction:
            raise ValueError("scoped journal requires an existing transaction")
        self.conn, self.root, self.store = conn, Path(root), store
        self._events_table = schema + ".events"

    def event_query(self, sql, parameters=()):
        """Resolve only the explicit, internal table placeholder; values stay bound."""
        if "{events}" not in sql:
            raise ValueError("scoped event query requires the journal table placeholder")
        return self.conn.execute(sql.replace("{events}", self._events_table), parameters)

    def append(self, kind, parent, value):
        if type(value) is not dict or set(value) & {"id", "kind", "parent", "store", "recorded_at", "seq", "events"}:
            raise ValueError("registry values cannot override reserved identity fields")
        body = {"kind": kind, "parent": parent, "store": self.store, "recorded_at": iso(now_utc()), **value}
        key = digest(body)
        self.event_query("INSERT INTO {events}(id,kind,parent,body) VALUES(?,?,?,?)", (key, kind, parent, json.dumps(body, default=str, allow_nan=False)))
        return {"id": key, **body}

    def read(self, key):
        if type(key) is not str or not re.fullmatch(r"[0-9a-f]{64}", key):
            raise ValueError("invalid registry ID")
        row = self.event_query("SELECT body FROM {events} WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("unknown registry ID")
        body = json.loads(row[0])
        if digest(body) != key or body["store"] != self.store:
            raise ValueError("registry digest/store mismatch")
        children = [self.read_record(r[0], r[1]) for r in self.event_query("SELECT id,body FROM {events} WHERE parent=? ORDER BY seq LIMIT 500", (key,))]
        return {"id": key, **body, "events": children}

    def read_record(self, key, encoded):
        body = json.loads(encoded)
        if digest(body) != key or body["store"] != self.store:
            raise ValueError("registry digest/store mismatch")
        return {"id": key, **body}


class ExperimentRegistry(RegistryEventView):
    def __init__(self, root, *, store):
        self.root, self.store = Path(root), store
        if store not in ("live", "demo"):
            raise ValueError("invalid experiment store")
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "experiments.sqlite3"
        if path.is_symlink():
            raise ValueError("experiment store must not be a link")
        self.conn = sqlite3.connect(path, timeout=5, isolation_level=None)
        try:
            # Preflight avoids changing an unsupported file's journal mode.
            # Only the second inspection, under the write lock, decides DDL.
            preflight_schema(self.conn, lambda conn: schema_version(conn, allow_empty=True))
            enable_wal(self.conn)
            self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("BEGIN IMMEDIATE")
            version = schema_version(self.conn, allow_empty=True)
            if not version:
                execute_schema(self.conn, SCHEMA)
            verify_schema(self.conn)
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            self.conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.conn.close()

    def listing(self):
        return {"schema": "experiment-registry/1", "records": [self.read(r[0]) for r in self.conn.execute(
            "SELECT id FROM events WHERE kind='EXPERIMENT' AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT 50", (self.store,))],
            "funded_authority": False, "independent_custody": False}

    def _result_census(self, through):
        # A stray result must not close some other registered attempt. Resolve
        # registration before choosing the latest matching outcome; otherwise a
        # newer wrong-parent observation can hide a valid earlier negative result.
        scoped = """WITH results AS (
            SELECT seq,parent,body FROM events WHERE kind='RESULT' AND seq<=?
            AND json_extract(body,'$.store')=?), eligible AS (
            SELECT r.seq,r.body FROM results r JOIN events a
            ON a.id=json_extract(r.body,'$.attempt_id') AND a.kind='ATTEMPT'
            AND a.parent IS r.parent AND a.seq<r.seq AND json_extract(a.body,'$.store')=?) """
        args = (through, self.store, self.store)
        states = dict(self.conn.execute(scoped + """, latest AS (
            SELECT MAX(seq) AS seq FROM eligible GROUP BY json_extract(body,'$.attempt_id'))
            SELECT json_extract(e.body,'$.state'),COUNT(*) FROM eligible e JOIN latest l ON e.seq=l.seq
            GROUP BY json_extract(e.body,'$.state')""", args))
        observations = dict(self.conn.execute(scoped + "SELECT json_extract(body,'$.state'),COUNT(*) FROM results GROUP BY json_extract(body,'$.state')", args))
        unlinked = self.conn.execute(scoped + "SELECT COUNT(*) FROM results r LEFT JOIN eligible e ON r.seq=e.seq WHERE e.seq IS NULL", args).fetchone()[0]
        repeated = self.conn.execute(scoped + "SELECT COUNT(*) FROM (SELECT 1 FROM eligible GROUP BY json_extract(body,'$.attempt_id') HAVING COUNT(*)>1)", args).fetchone()[0]
        return {"terminal_states": states, "result_observations_by_state": observations,
                "unlinked_result_records": unlinked, "repeated_result_attempts": repeated}

    def progress(self, request):
        fields(request, "limit")
        limit = request["limit"]
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("progress sample limit must be 1..100")
        self.conn.execute("BEGIN")
        try:
            through = self.conn.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE json_extract(body,'$.store')=?", (self.store,)).fetchone()[0]
            counts = dict(self.conn.execute("SELECT kind,COUNT(*) FROM events WHERE seq<=? AND json_extract(body,'$.store')=? GROUP BY kind", (through, self.store)))
            census = self._result_census(through)
            states = census["terminal_states"]
            rows = self.conn.execute("SELECT seq,id,body FROM events WHERE kind='RESULT' AND seq<=? AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT ?", (through, self.store, limit)).fetchall()
            samples, ready, traded, unavailable = [], 0, 0, 0
            for seq, key, encoded in rows:
                receipt = self.read_record(key, encoded)
                run_id = receipt.get("run_id")
                registered = self.conn.execute("""SELECT 1 FROM events WHERE kind='ATTEMPT' AND id=?
                    AND parent IS ? AND seq<? AND json_extract(body,'$.store')=?""",
                    (receipt["attempt_id"], receipt["parent"], seq, self.store)).fetchone() is not None
                row = {"attempt_id": receipt["attempt_id"], "state": receipt["state"], "run_id": run_id,
                       "reason": receipt.get("reason"), "registered_attempt": registered}
                if run_id:
                    try:
                        out = load_verified_run(self.root / "runs", run_id, store=self.store)
                        if out["outputs_digest"] != receipt.get("outputs_digest"):
                            raise ValueError("result receipt and saved run differ")
                        result = out["result"]
                        is_ready = result.get("session", {}).get("running_at") is not None
                        fills = result.get("fills", 0)
                        row.update(verification="VERIFIED_NATIVE", symbol=out["inputs"]["symbol"], strategy=out["inputs"]["strategy"],
                                   ready=is_ready, fills=fills, net_quote=result.get("end", {}).get("net"), quote=result.get("quote"))
                        ready += is_ready and registered
                        traded += fills > 0 and registered
                    except (ValueError, OSError):
                        row["verification"] = "UNAVAILABLE_OR_CHANGED"
                        unavailable += 1
                samples.append(row)
            at = self.conn.execute("SELECT json_extract(body,'$.recorded_at') FROM events WHERE seq=?", (through,)).fetchone()
            return {"schema": "campaign-progress/1", "store": self.store, "as_of": iso(now_utc()), "through": through,
                    "last_recorded_progress": at[0] if at else None, "defined_experiments": counts.get("EXPERIMENT", 0),
                    "registered_attempts": counts.get("ATTEMPT", 0), **census,
                    "completed": states.get("COMPLETED", 0), "unreported_attempts": max(0, counts.get("ATTEMPT", 0) - sum(states.values())),
                    "verified_sample": {"results_sampled": len(samples), "ready_runs": ready, "traded_runs": traded, "unavailable_runs": unavailable, "rows": samples},
                    "process_liveness": "UNKNOWN", "processes": process_status(self.root, store=self.store), "funded_authority": False,
                    "scope": "Terminal states match registered attempts in the same store and parent experiment. All result observations, including historical failures, repeated outcomes and unlinked records, are counted separately; observations are not independent trials. Readiness/trades cover registered records in the bounded newest result sample only. Progress timestamps do not prove liveness. External/frozen campaigns not registered here are outside these counts."}
        finally:
            self.conn.rollback()

    def page(self, request):
        fields(request, "kind parent after through limit")
        kind, parent = request["kind"], request["parent"]
        if kind not in (None, "EXPERIMENT", "ATTEMPT", "RESULT", "SELECTION", "WALK_FORWARD_REPORT", "EVIDENCE_PACKET", "RESEARCH_NOTES", "REPLAY_ANNOTATION", "REPLAY_CHECKPOINT", "PORTFOLIO_CHECKPOINT"):
            raise ValueError("invalid registry event kind")
        if parent is not None and (type(parent) is not str or not 1 <= len(parent) <= 160):
            raise ValueError("invalid registry parent")
        after, through, limit = request["after"], request["through"], request["limit"]
        if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("registry page requires after >= 0 and limit 1..100")
        if through is not None and (type(through) is not int or through < after):
            raise ValueError("invalid registry snapshot cursor")
        self.conn.execute("BEGIN")
        try:
            maximum = self.conn.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
            through = maximum if through is None else through
            if through > maximum or after > through:
                raise ValueError("registry snapshot cursor is beyond recorded events")
            rows = self.conn.execute("""SELECT seq,id,body FROM events WHERE seq>? AND seq<=?
                AND json_extract(body,'$.store')=? AND (? IS NULL OR kind=?) AND (? IS NULL OR parent=?)
                ORDER BY seq LIMIT ?""", (after, through, self.store, kind, kind, parent, parent, limit + 1)).fetchall()
            events, size = [], 0
            for seq, key, encoded in rows[:limit]:
                record = {"seq": seq, **self.read_record(key, encoded)}
                used = len(json.dumps(record, ensure_ascii=False).encode("utf-8"))
                if size + used > 262144:
                    if not events:
                        raise ValueError("single registry event exceeds page byte budget; inspect its saved ID")
                    break
                events.append(record)
                size += used
            more = len(rows) > len(events)
            return {"schema": "registry-page/1", "store": self.store, "through": through, "after": after,
                    "events": events, "next_after": events[-1]["seq"] if more and events else None,
                    "event_bytes": size, "funded_authority": False, "independent_custody": False}
        finally:
            self.conn.rollback()

    def _validate_request(self, request):
        fields(request, "hypothesis symbol strategy trials windows resolution cash scenarios final_evaluation_id")
        if type(request["hypothesis"]) is not str or not 1 <= len(request["hypothesis"].strip()) <= 500:
            raise ValueError("need a bounded experiment hypothesis")
        symbol = request["symbol"]
        if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", symbol):
            raise ValueError("invalid experiment symbol")
        trials, windows, scenarios = request["trials"], request["windows"], request["scenarios"]
        if any(type(x) is not list or not 1 <= len(x) <= 8 for x in (trials, windows, scenarios)) or len(trials) * len(windows) * len(scenarios) > 32:
            raise ValueError("need nonempty bounded selections with at most 32 attempted runs")
        if type(request["resolution"]) is not str:
            raise ValueError("resolution must be a string")
        spec = BarSpec(request["resolution"])
        if spec.resolution == "session":
            raise ValueError("experiments require fixed bar resolution")
        cash = decimal(request["cash"], "cash", positive=True)
        for params in trials:
            create_strategy(request["strategy"], params)
        periods, previous = [], None
        for window in windows:
            fields(window, "from to")
            start, end = instant(window["from"]), instant(window["to"])
            if not start < end <= now_utc() or end - start > timedelta(days=31) or (previous and start < previous):
                raise ValueError("need chronological disjoint historical windows of at most 31 days")
            if (end - start) // spec.step > 5000:
                raise ValueError("at most 5000 bars per experiment window")
            periods.append((start, end))
            previous = end
        costs = []
        for scenario in scenarios:
            fields(scenario, "fee_rate latency_ms outages")
            fee = rate(scenario["fee_rate"], "fee_rate")
            latency, outages = scenario["latency_ms"], scenario["outages"]
            if type(latency) is not int or not 0 <= latency <= 60000 or type(outages) is not list or len(outages) > 8:
                raise ValueError("scenario needs latency 0..60000ms and at most eight outages")
            excluded = []
            for outage in outages:
                fields(outage, "from to")
                start, end = instant(outage["from"]), instant(outage["to"])
                if not start < end or not any(a <= start < end <= b for a, b in periods):
                    raise ValueError("each outage must belong to one experiment window")
                excluded.append((start, end))
            costs.append((CostModel(fee_rate=fee, latency=timedelta(milliseconds=latency)), excluded))
        return symbol, spec, cash, periods, costs

    @staticmethod
    def _check_observation_budget(db, instrument, symbol, request, trials, periods):
        sources = {symbol}
        if instrument.base != "BTC":
            sources.add("BTC" + instrument.quote)
        references = {getattr(create_strategy(request["strategy"], params), "reference_symbol", None) for params in trials} - {None}
        sources.update(references)
        if instrument.quote == "TMN":
            sources.add("USDTTMN")
        for start, end in periods:
            count = 0
            for source in sorted(sources):
                begin = (start - timedelta(days=1) if source == "USDTTMN" and instrument.quote == "TMN"
                         else start - timedelta(seconds=120) if source in references else start)
                finish = end + timedelta(microseconds=1) if source in references else end
                count += db.c.execute(
                    "SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? AND ts_avail>=? AND ts_avail<? LIMIT ?)",
                    ("wallex:" + source, iso(begin), iso(finish), 100001 - count),
                ).fetchone()[0]
                if count > 100000:
                    raise ValueError("experiment observation budget exceeded; narrow windows")

    def run(self, db, request):
        symbol, spec, cash, periods, costs = self._validate_request(request)
        trials, scenarios = request["trials"], request["scenarios"]
        final = request["final_evaluation_id"]
        engine = _engine_digest()
        if final is not None:
            with ResearchProtocol(self.root, store=self.store) as protocol:
                final = protocol.evaluation(final)
            frozen = final["configuration"]
            if (any(frozen[key] != request[key] for key in ("symbol", "strategy", "resolution"))
                    or Decimal(frozen["cash"]) != cash or frozen["engine_digest"] != engine
                    or frozen["params"] not in [create_strategy(request["strategy"], params).params for params in trials]
                    or any(end > instant(frozen["selection_end"]) for _, end in periods)):
                raise ValueError("final evaluation does not match the experiment selection and engine")
        definition = self.append("EXPERIMENT", None, {"definition": request, "engine_digest": engine,
                                "final_evaluation_at_registration": final, "selection_is_exploratory": True})
        key = definition["id"]
        attempts = []
        # Register every planned attempt before market reads; a crash leaves visible unfinished attempts.
        for trial, params in enumerate(trials):
            for window, period in enumerate(periods):
                for scenario in range(len(scenarios)):
                    attempts.append((self.append("ATTEMPT", key, {"trial": trial, "window": window, "scenario": scenario, "state": "RESULT_PENDING"}), params, period, scenario))
        from .trial_ledger import TrialLedger
        with TrialLedger(self.root) as ledger:
            for attempt, params, (start, end), scenario in attempts:
                ledger.record(symbol=symbol, start=start, end=end, hypothesis=request["hypothesis"],
                              source="experiment", config_hash=digest({"params": params, "scenario": scenario}),
                              attempt_id=attempt["id"])
        if db.c.in_transaction:
            raise ValueError("experiment needs its own market snapshot")
        db.c.execute("BEGIN")
        try:
            instrument = DataPortal(db).instrument(symbol)
            self._check_observation_budget(db, instrument, symbol, request, trials, periods)
            for attempt, params, (start, end), scenario in attempts:
                cost, excluded = costs[scenario]
                try:
                    out = paper(db, symbol, start, end, resolution=spec.resolution, cash=cash, cost=cost,
                                store=self.store, strategy_id=request["strategy"], params=params,
                                outages=[(a, b) for a, b in excluded if start <= a < b <= end])
                    save_run(out, self.root / "runs")
                    self.append("RESULT", key, {"attempt_id": attempt["id"], "state": "COMPLETED", "run_id": out["run_id"],
                        "outputs_digest": out["outputs_digest"], "data_digest": out["inputs"]["data"],
                        "net_quote": out["result"]["end"] and out["result"]["end"]["net"], "baselines": out["baselines"]})
                except (ValueError, ArithmeticError) as error:
                    self.append("RESULT", key, {"attempt_id": attempt["id"], "state": "INCOMPLETE" if isinstance(error, PaperDataUnavailable) else "FAILED",
                                               "reason": "NO_QUALIFIED_DATA" if isinstance(error, PaperDataUnavailable) else "REPLAY_REJECTED"})
        finally:
            db.c.rollback()
        return {"schema": "experiment-registry/1", "experiment": self.read(key), "funded_authority": False}
