"""Durable outcome availability and consume-once preregistered paper evaluations."""
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal, localcontext
from pathlib import Path

from ..adapters.run_store import save_run
from ..adapters.sqlite_migrations import enable_wal, execute_schema
from ..domain.bars import BarSpec
from ..domain.market_models import decimal, fields, rate
from ..domain.model import iso, now_utc, parse_ts
from ..domain.periods import instant
from ..domain.registry import create_strategy
from ..domain.sim import CostModel
from ..domain.strategy import digest
from .paper import paper
from .reports import economic_report
from .research_grounding import MetricUnavailable, _number, resolve_run_metric
from .research_observations import (
    REFERENCE_FIELDS,
    EvidenceUnavailable,
    identifier,
    numeric_value,
    require_usable,
    select_observation,
    validate_evidence,
    validate_supersession,
)


def _engine_digest():
    root = Path(__file__).resolve().parents[1]
    return digest({str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in sorted(root.rglob("*.py")) if "__pycache__" not in p.parts})


class ResearchProtocol:
    def __init__(self, root, *, store="live", clock=now_utc):
        self.root, self.store, self.clock = Path(root), store, clock
        if store not in ("live", "demo"):
            raise ValueError("invalid research store")
        path = self.root / "research_protocol.sqlite3"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("research protocol requires a regular file")
        self.conn = sqlite3.connect(path, timeout=5, isolation_level=None)
        try:
            enable_wal(self.conn)
            self.conn.execute("PRAGMA synchronous=FULL")
            self.conn.execute("BEGIN IMMEDIATE")
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if version == 0 and tables:
                raise ValueError("refusing an existing unversioned protocol database")
            if version not in (0, 1, 2):
                raise ValueError("unsupported protocol schema")
            if not version:
                execute_schema(self.conn, """
                    CREATE TABLE evaluations(id TEXT PRIMARY KEY, body TEXT NOT NULL, registered_at TEXT NOT NULL,
                        state TEXT NOT NULL CHECK(state IN ('REGISTERED','CONSUMED','EVALUATED','INCOMPLETE','FAILED')), result TEXT);
                    CREATE TABLE outcomes(run_id TEXT PRIMARY KEY, body TEXT NOT NULL, resolved_at TEXT);
                    CREATE TABLE observations(id TEXT PRIMARY KEY,body TEXT NOT NULL,known_at TEXT NOT NULL,received_at TEXT);
                    CREATE TRIGGER retain_observation BEFORE DELETE ON observations
                        BEGIN SELECT RAISE(ABORT,'retain observation'); END;
                    CREATE TRIGGER frozen_observation BEFORE UPDATE ON observations
                        BEGIN SELECT RAISE(ABORT,'immutable observation'); END;
                    CREATE TRIGGER frozen_evaluation BEFORE UPDATE OF body,registered_at ON evaluations
                        BEGIN SELECT RAISE(ABORT,'frozen evaluation'); END;
                    CREATE TRIGGER retain_evaluation BEFORE DELETE ON evaluations
                        BEGIN SELECT RAISE(ABORT,'retain evaluation'); END;
                    CREATE TRIGGER retain_outcome BEFORE DELETE ON outcomes
                        BEGIN SELECT RAISE(ABORT,'retain outcome'); END;
                    CREATE TRIGGER resolved_outcome BEFORE UPDATE ON outcomes WHEN OLD.resolved_at IS NOT NULL
                        BEGIN SELECT RAISE(ABORT,'resolved outcome is immutable'); END;
                    PRAGMA user_version=2;""")
            elif version == 1:
                # Preserve old bodies, IDs and conservative known_at gates. The
                # original receipt time was not stored, so never invent it.
                self.conn.execute("ALTER TABLE observations ADD COLUMN received_at TEXT")
                self.conn.execute("PRAGMA user_version=2")
            tables = {row[0] for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            triggers = {row[0] for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            if tables != {"evaluations", "outcomes", "observations"} or triggers != {"frozen_evaluation", "retain_evaluation", "retain_outcome", "resolved_outcome", "retain_observation", "frozen_observation"}:
                raise ValueError("invalid protocol schema")
            if self.conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("protocol integrity check failed")
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            self.conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.conn.close()

    @contextmanager
    def _write(self):
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def register(self, request):
        from ._journal_lock import journal_lock

        with journal_lock(self.root / "trial-registration"):
            return self._register_locked(request)

    def _register_locked(self, request):
        declared = request.get("cost_declaration") if isinstance(request, dict) else None
        supersedes = request.get("supersedes") if isinstance(request, dict) else None
        if isinstance(request, dict):
            request = {k: v for k, v in request.items() if k not in {"cost_declaration", "supersedes"}}
        if supersedes is not None and (type(supersedes) is not str or not re.fullmatch(r"[a-f0-9]{64}", supersedes)):
            raise ValueError("invalid superseded evaluation ID")
        fields(request, "symbol strategy params selection_end test_from test_to resolution cash fee_rate")
        strategy = create_strategy(request["strategy"], request["params"])
        if type(request["symbol"]) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", request["symbol"]):
            raise ValueError("invalid evaluation symbol")
        if any(type(request[key]) is not str for key in ("selection_end", "test_from", "test_to", "resolution")):
            raise ValueError("evaluation timestamps and resolution must be strings")
        selected, start, end = (parse_ts(request[key]) for key in ("selection_end", "test_from", "test_to"))
        now = instant(self.clock())
        if not selected <= now < start < end or end - start > timedelta(days=31):
            raise ValueError("preregister a future, disjoint window of at most 31 days after selection")
        spec = BarSpec(request["resolution"])
        if request["resolution"] == "session" or start - selected < spec.step:
            raise ValueError("final evaluation requires fixed bars and at least one-period purge")
        from .storage_runway import ensure_runway
        ensure_runway(self.root, end, now)  # The archive must last through the window
        decimal(request["cash"], "cash", positive=True)
        fee = rate(request["fee_rate"], "fee_rate")
        cost = None
        if declared is not None:
            from ..domain.cost_gate import cost_gate
            cost = cost_gate(declared, Decimal(fee))
        body = {**request, **({"cost_declaration": cost} if cost else {}),
                **({"supersedes": supersedes} if supersedes else {}),
                "params": strategy.params, "config_hash": strategy.config_hash,
                "selection_end": iso(selected), "test_from": iso(start), "test_to": iso(end),
                "engine_digest": _engine_digest(), "store": self.store}
        key = digest(body)
        with self._write():
            existing = self.conn.execute("SELECT 1 FROM evaluations WHERE id=?", (key,)).fetchone()
            if not existing:
                from .trial_governance import check_registration_budget

                active = self.conn.execute("SELECT id, state, body FROM evaluations "
                                           "WHERE state IN ('REGISTERED','CONSUMED') "
                                           "AND json_extract(body,'$.store')=? ORDER BY id", (self.store,)).fetchall()
                replaceable = {row_id for row_id, state, encoded in active
                               if state == "REGISTERED" and now < parse_ts(json.loads(encoded)["test_from"])}
                if supersedes is not None and supersedes not in replaceable:
                    raise ValueError("only an active evaluation whose window has not started can be superseded")
                check_registration_budget(self.root, self.store, now, key, supersedes=supersedes)
                overlap = self.conn.execute("""SELECT 1 FROM evaluations
                    WHERE json_extract(body,'$.symbol')=? AND json_extract(body,'$.test_from')<?
                    AND json_extract(body,'$.test_to')>? LIMIT 1""", (body["symbol"], body["test_to"], body["test_from"])).fetchone()
                if overlap:
                    raise ValueError("evaluation overlaps a previously registered window")
                if supersedes is not None:
                    result = {"verdict": "ABORTED", "reason": "SUPERSEDED", "superseded_by": key, "at": iso(now)}
                    self.conn.execute("UPDATE evaluations SET state='FAILED', result=? WHERE id=?",
                                      (json.dumps(result), supersedes))
                self.conn.execute("INSERT INTO evaluations VALUES(?,?,?,'REGISTERED',NULL)", (key, json.dumps(body), iso(now)))
        from .trial_ledger import TrialLedger
        with TrialLedger(self.root) as ledger:
            ledger.record(symbol=request["symbol"], start=start, end=end,
                          hypothesis="prospective", source="prospective",
                          config_hash=strategy.config_hash, attempt_id=key)
        return self.evaluation(key)

    def evaluation(self, key):
        if type(key) is not str or not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("invalid evaluation ID")
        row = self.conn.execute("SELECT body,registered_at,state,result FROM evaluations WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("unknown evaluation")
        body, registered, state, result = row
        if digest(json.loads(body)) != key or json.loads(body)["store"] != self.store:
            raise ValueError("evaluation identity mismatch")
        configuration = json.loads(body)
        return {"evaluation_id": key, "registered_at": registered, "state": state, "configuration": configuration,
                "cost_gate": "DECLARED" if "cost_declaration" in configuration else "NOT_DECLARED",
                "result": json.loads(result) if result else None, "authority": "PAPER_ONLY", "funded_authority": False,
                "independent_final_evidence": False,
                "limitation": "Enforces one attempt through this ledger. It cannot prevent direct access to raw data, "
                              "clock manipulation, another ledger or a malicious filesystem writer. No promotion is authorized."}

    def consume(self, key, db):
        with self._write():
            record = self.evaluation(key)
            body = record["configuration"]
            if record["state"] != "REGISTERED":
                raise ValueError("evaluation has already been consumed; failures cannot be retried")
            if instant(self.clock()) < parse_ts(body["test_to"]):
                raise ValueError("final window is not complete")
            if body["engine_digest"] != _engine_digest():
                raise ValueError("research engine changed after preregistration")
            strategy = create_strategy(body["strategy"], body["params"])
            if strategy.config_hash != body["config_hash"]:
                raise ValueError("strategy changed after preregistration")
            self.conn.execute("UPDATE evaluations SET state='CONSUMED' WHERE id=?", (key,))
        # Commit consumption before reading holdout observations; a crash cannot enable retry.
        try:
            if db.c.in_transaction:
                raise ValueError("final evaluation requires its own market snapshot")
            db.c.execute("BEGIN")
            try:
                result = paper(db, body["symbol"], parse_ts(body["test_from"]), parse_ts(body["test_to"]),
                    resolution=body["resolution"], cash=decimal(body["cash"], "cash", positive=True),
                    cost=CostModel(fee_rate=rate(body["fee_rate"], "fee_rate")), store=self.store,
                    strategy_id=body["strategy"], params=body["params"],
                    subscriptions=getattr(strategy, "required_resolutions", ()), reference_symbol=getattr(strategy, "reference_symbol", None))
                save_run(result, self.root / "runs")
            finally:
                db.c.rollback()
            status = "EVALUATED" if economic_report(result)["valuation"]["status"] == "CURRENT" else "INCOMPLETE"
            result = {"run_id": result["run_id"], "outputs_digest": result["outputs_digest"], "status": status}
        except Exception as error:
            with self._write():
                self.conn.execute("UPDATE evaluations SET state='FAILED',result=? WHERE id=?", (json.dumps({"error_type": type(error).__name__}), key))
            raise
        with self._write():
            self.conn.execute("UPDATE evaluations SET state=?,result=? WHERE id=?", (status, json.dumps(result), key))
        return self.evaluation(key)

    def record_outcome(self, key):
        _, _, source, _ = resolve_run_metric(self.root / "runs", {"run_id": key, "metric": "starting_cash_quote"}, store=self.store)
        now = instant(self.clock())
        body = {"run_id": key, "outputs_digest": source["outputs_digest"], "period": source["period"], "status": "PENDING",
                "lesson": None, "net_quote": None, "cash_benchmark_excess_quote": None, "store": self.store}
        resolved = None
        if parse_ts(source["period"]["to"]) <= now and source["valuation"]["status"] == "CURRENT":
            try:
                net = resolve_run_metric(self.root / "runs", {"run_id": key, "metric": "net_quote"}, store=self.store)[0]
                benchmark = resolve_run_metric(self.root / "runs", {"run_id": key, "metric": "hold_cash_net_quote"}, store=self.store)[0]
            except MetricUnavailable:
                pass
            else:
                with localcontext() as context:
                    context.prec = 160
                    excess = net - benchmark
                body.update(status="RESOLVED", lesson="OUTPERFORMED_CASH" if excess > 0 else "UNDERPERFORMED_CASH" if excess < 0 else "MATCHED_CASH",
                            net_quote=str(net), cash_benchmark_excess_quote=str(excess))
                resolved = iso(now)
        with self._write():
            previous = self.conn.execute("SELECT body,resolved_at FROM outcomes WHERE run_id=?", (key,)).fetchone()
            if previous:
                if json.loads(previous[0])["outputs_digest"] != source["outputs_digest"]:
                    raise ValueError("outcome artifact changed")
                if previous[1] is not None:
                    return {**json.loads(previous[0]), "resolved_at": previous[1]}
            self.conn.execute("INSERT INTO outcomes VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET body=excluded.body,resolved_at=excluded.resolved_at",
                              (key, json.dumps(body), resolved))
        return {**body, "resolved_at": resolved}

    def outcomes(self, as_of):
        cutoff = instant(as_of)
        if cutoff > instant(self.clock()):
            raise ValueError("outcome cutoff is in the future")
        rows = self.conn.execute("SELECT body,resolved_at FROM outcomes WHERE resolved_at<=? AND json_extract(body,'$.store')=? ORDER BY resolved_at,run_id LIMIT 200", (iso(cutoff), self.store))
        return {"authority": "PAPER_ONLY", "funded_authority": False, "as_of": iso(cutoff),
                "outcomes": [{**json.loads(body), "resolved_at": at} for body, at in rows],
                "limitation": "Only resolved numeric outcomes known by this cutoff; no hypothetical lessons or model reasoning."}

    def _prepare_observation(self, row, origin, now):
        names = "source_id series subject kind unit value published_at revision_at"
        optional = ("measured_at", "confirmed_at", "unit_epoch", "components", "evidence")
        fields(row, names + " " + " ".join(k for k in optional if type(row) is dict and k in row))
        for key in ("source_id", "series", "subject", "unit", "kind"):
            if type(row[key]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/%-]{0,95}", row[key]):
                raise ValueError("observation labels must be bounded identifiers")
        if row["kind"] not in ("NEWS", "FUNDAMENTAL", "MACRO", "SOCIAL", "WHALE", "FUNDING", "OPEN_INTEREST"):
            raise ValueError("unsupported observation kind")
        published = parse_ts(row["published_at"]) if type(row["published_at"]) is str else None
        revised = parse_ts(row["revision_at"]) if type(row["revision_at"]) is str else None
        if published is None or (row["revision_at"] is not None and revised is None) or (revised and revised < published):
            raise ValueError("invalid publication/revision timestamps")
        confirmed = None
        if "confirmed_at" in row:
            confirmed = parse_ts(row["confirmed_at"]) if type(row["confirmed_at"]) is str else None
            if confirmed is None or confirmed < (revised or published):
                raise ValueError("confirmation must follow the publication/revision")
            row = {**row, "confirmed_at": iso(confirmed)}
        if "unit_epoch" in row and (type(row["unit_epoch"]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}", row["unit_epoch"])):
            raise ValueError("unit epoch must be an explicit bounded identifier")
        if "measured_at" in row:
            measured = parse_ts(row["measured_at"]) if type(row["measured_at"]) is str else None
            if measured is None or measured > published or row["kind"] == "NEWS":
                raise ValueError("numeric measurement must precede publication")
            row = {**row, "measured_at": iso(measured)}
        if row["kind"] == "NEWS":
            if row["unit"] != "text" or type(row["value"]) is not str or not 1 <= len(row["value"]) <= 2000:
                raise ValueError("news requires bounded text with unit=text")
        else:
            _number(row["value"])
        if "components" in row:
            components = row["components"]
            if row["kind"] == "NEWS" or type(components) is not list or not 1 <= len(components) <= 32:
                raise ValueError("numeric component form requires 1..32 additive rows")
            labels = set()
            with localcontext() as context:
                context.prec = 160
                total = 0
                for component in components:
                    fields(component, "label value")
                    label = component["label"]
                    if type(label) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}", label) or label in labels:
                        raise ValueError("component labels must be distinct bounded identifiers")
                    labels.add(label)
                    total += _number(component["value"])
                if total != _number(row["value"]):
                    raise ValueError("components must reconcile exactly to the numeric value in its declared unit")
        if "evidence" in row:
            evidence, context_id = validate_evidence(row)
            row = {**row, "evidence": evidence, "context_id": context_id}
        body = {**row, "published_at": iso(published), "revision_at": iso(revised), "store": self.store,
                "source_authenticity_verified": False, "rights_verified": False, "origin": origin}
        known = iso(max(now, published, revised or published, confirmed or published))
        return digest(body), json.dumps(body), known

    def ingest_observations(self, request, *, origin="USER_SUPPLIED_OBSERVATION"):
        if origin not in ("USER_SUPPLIED_OBSERVATION", "PUBLIC_FEED_HTTP"):
            raise ValueError("unsupported observation origin")
        fields(request, "observations")
        rows = request["observations"]
        if type(rows) is not list or not 1 <= len(rows) <= 100:
            raise ValueError("import requires 1..100 observations")
        now = instant(self.clock())
        prepared = [self._prepare_observation(row, origin, now) for row in rows]
        with self._write():
            for key, body, known in prepared:
                decoded = json.loads(body)
                parents = {}
                for parent_id in decoded.get("evidence", {}).get("supersedes", []):
                    parent = self.conn.execute("SELECT body FROM observations WHERE id=?", (parent_id,)).fetchone()
                    if parent is not None:
                        parents[parent_id] = json.loads(parent[0])
                        if digest(parents[parent_id]) != parent_id:
                            raise ValueError("observation digest mismatch")
                validate_supersession(decoded, parents)
                self.conn.execute("INSERT OR IGNORE INTO observations VALUES(?,?,?,?)", (key, body, known, iso(now)))
        return {"authority": "PAPER_ONLY", "funded_authority": False, "imported_ids": [key for key, _, _ in prepared],
                "limitation": "Native receipt time prevents backdating knowledge. Source labels, content authenticity and rights remain unverified."}

    def observation_history(self, reference, as_of, *, availability="RECEIVED"):
        """Immutable receipt history or explicitly unverified public-time reconstruction."""
        fields(reference, " ".join(REFERENCE_FIELDS) + (" context_id" if type(reference) is dict and "context_id" in reference else ""))
        for key, value in reference.items():
            identifier(value, key)
        if availability not in ("RECEIVED", "PUBLIC_INFORMATION"):
            raise ValueError("availability must be RECEIVED or PUBLIC_INFORMATION")
        cutoff = instant(as_of)
        if cutoff > instant(self.clock()):
            raise ValueError("observation cutoff is in the future")
        rows = self.conn.execute("""SELECT id,body,known_at,received_at FROM observations
            WHERE json_extract(body,'$.store')=? AND json_extract(body,'$.source_id')=?
            AND json_extract(body,'$.series')=? AND json_extract(body,'$.subject')=?
            AND json_extract(body,'$.kind')=? AND json_extract(body,'$.unit')=?
            ORDER BY known_at,id LIMIT 2001""", (self.store, *(reference[k] for k in REFERENCE_FIELDS))).fetchall()
        if len(rows) > 2000:
            raise ValueError("observation history exceeds 2000 matching rows; narrow the series")
        visible = []
        for key, raw, known, received in rows:
            body = json.loads(raw)
            if digest(body) != key:
                raise ValueError("observation digest mismatch")
            public = max(body["published_at"], body["revision_at"] or body["published_at"],
                         body.get("confirmed_at", body["published_at"]))
            available_at = known if availability == "RECEIVED" else public
            if available_at <= iso(cutoff) and ("context_id" not in reference or body.get("context_id") == reference["context_id"]):
                visible.append({**body, "observation_id": key, "known_at": known, "received_at": received})
        return {"as_of": iso(cutoff), "availability": availability, "rows": visible,
                "source_authenticity_verified": False, "rights_verified": False,
                "limitation": "Public-time reconstruction uses declared publication clocks, not installation knowledge or verified entitlements."}

    def observation(self, reference, as_of):
        """Latest unambiguous received observation; material conflicts cannot be hash-ranked."""
        selected = select_observation(self.observation_history(reference, as_of)["rows"])
        if selected is not None and "evidence" in selected:
            require_usable(selected, at=instant(as_of), usage="RESEARCH_READ")
        return selected

    def resolve_observation(self, reference, as_of, *, consumed_at=None, usage="RESEARCH_READ", availability="RECEIVED"):
        """Resolve typed evidence for a declared use, returning an explicit abstention on missing/conflicting data."""
        cutoff = instant(as_of)
        consumed = instant(self.clock() if consumed_at is None else consumed_at)
        if not cutoff <= consumed <= instant(self.clock()):
            raise ValueError("consumption must be between the cutoff and the current clock")
        history = self.observation_history(reference, cutoff, availability=availability)
        result = {"status": "UNAVAILABLE", "reason": None, "observation": None, "related_ids": [],
                  "as_of": iso(cutoff), "consumed_at": iso(consumed), "availability": availability,
                  "source_authenticity_verified": False, "rights_verified": False,
                  "funded_authority": False, "order_submitted": False}
        try:
            selected = select_observation(history["rows"])
            if selected is None:
                raise EvidenceUnavailable("MISSING_EVIDENCE")
            require_usable(selected, at=consumed, usage=usage)
            if availability == "RECEIVED" and consumed > cutoff:
                current = select_observation(self.observation_history(reference, consumed)["rows"])
                if current is not None:
                    require_usable(current, at=consumed, usage=usage)
                    # Equal material copies can change the deterministic hash
                    # representative without withdrawing the original claim.
                    # Only currently unsuperseded candidates are corroborators.
                    current_ids = current.get("corroborating_ids", [current["observation_id"]])
                    if selected["observation_id"] not in current_ids:
                        raise EvidenceUnavailable("SUPERSEDED_AT_CONSUMPTION", [selected["observation_id"], current["observation_id"]])
        except EvidenceUnavailable as error:
            result.update(reason=error.reason, related_ids=list(error.observation_ids))
        else:
            result.update(status="AVAILABLE_DECLARED", observation=selected)
        return result

    def screen(self, request):
        if self.conn.in_transaction:
            raise ValueError("screen requires its own read snapshot")
        self.conn.execute("BEGIN")
        try:
            return self._screen(request)
        finally:
            self.conn.rollback()

    def _screen(self, request):
        fields(request, "source_id series kind unit as_of descending limit max_age_seconds")
        cutoff = parse_ts(request["as_of"]) if type(request["as_of"]) is str else None
        if cutoff is None or cutoff > instant(self.clock()):
            raise ValueError("screen cutoff must be a known zoned instant")
        if type(request["limit"]) is not int or not 1 <= request["limit"] <= 100 or type(request["descending"]) is not bool:
            raise ValueError("screen requires a limit of 1..100 and boolean direction")
        if type(request["max_age_seconds"]) is not int or not 1 <= request["max_age_seconds"] <= 2678400:
            raise ValueError("screen freshness must be 1 second..31 days")
        for name in ("source_id", "series", "kind", "unit"):
            if type(request[name]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/%-]{0,95}", request[name]):
                raise ValueError("invalid screen label")
        rows = self.conn.execute("""SELECT id,body,known_at,received_at FROM observations WHERE known_at<=?
            AND json_extract(body,'$.store')=? AND json_extract(body,'$.source_id')=?
            AND json_extract(body,'$.series')=? AND json_extract(body,'$.kind')=? AND json_extract(body,'$.unit')=?
            ORDER BY known_at,id LIMIT 2001""", (iso(cutoff), self.store, *(request[k] for k in ("source_id", "series", "kind", "unit")))).fetchall()
        if len(rows) > 2000:
            raise ValueError("screen exceeds 2000 matching observations")
        by_subject = {}
        for key, raw, known, received in rows:
            body = json.loads(raw)
            if digest(body) != key:
                raise ValueError("observation digest mismatch")
            subject = body["subject"]
            by_subject.setdefault(subject, []).append({**body, "observation_id": key, "known_at": known, "received_at": received})
        latest, quarantined = {}, []
        for subject, candidates in by_subject.items():
            try:
                selected = select_observation(candidates)
                if "evidence" in selected:
                    resolved = self.resolve_observation({key: selected[key] for key in REFERENCE_FIELDS}, cutoff)
                    if resolved["status"] != "AVAILABLE_DECLARED":
                        raise EvidenceUnavailable(resolved["reason"], resolved["related_ids"])
                    selected = resolved["observation"]
                latest[subject] = selected
            except EvidenceUnavailable as error:
                quarantined.append({"subject": subject, "reason": error.reason, "observation_ids": list(error.observation_ids)})
        eligible = [body for body in latest.values()
                    if (cutoff - parse_ts(body.get("measured_at", body["published_at"]))).total_seconds() <= request["max_age_seconds"]]
        numeric = request["kind"] != "NEWS"
        ranked = sorted(eligible, key=lambda row: (numeric_value(row) if numeric else row["published_at"], row["subject"]), reverse=request["descending"])
        return {"authority": "PAPER_ONLY", "funded_authority": False, "as_of": iso(cutoff),
                "matching_observations": len(rows), "subjects": len(by_subject), "stale_subjects": len(latest) - len(eligible),
                "quarantined_subjects": quarantined,
                "rows": ranked[:request["limit"]], "source_authenticity_verified": False,
                "ranking": "NUMERIC_VALUE" if numeric else "PUBLICATION_TIME",
                "declared_numeric_scales_applied": True,
                "limitation": "Ranks one supplied source/series/kind/unit using the latest known vintage per subject. "
                              "Freshness uses measurement time when supplied, otherwise publication time. "
                              "Missing, future and stale observations are not scored or synthesized; no trade is recommended."}
