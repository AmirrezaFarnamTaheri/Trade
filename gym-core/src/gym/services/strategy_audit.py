"""Bounded native decision-prefix and prehistory sensitivity diagnostics."""
import re
from dataclasses import replace
from datetime import timedelta

from ..domain.bars import BarSpec
from ..domain.market_models import decimal, fields, instant, rate
from ..domain.model import iso, now_utc
from ..domain.registry import create_strategy
from ..domain.sim import CostModel
from ..domain.strategy import digest
from .data_portal import DataPortal
from .paper import run
from .rules import RuleService
from .session import ENGINE_VERSION


class _PrefixPortal(DataPortal):
    def __init__(self, db, cutoff):
        super().__init__(db)
        self.cutoff = cutoff

    def tops(self, symbol, start, end):
        end = min(end, self.cutoff)
        return super().tops(symbol, start, end) if start < end else []


_FUTURE_MODES = ("PRICE_AND_AVAILABILITY", "PRICE", "AVAILABILITY", "EVENT_CLOCK", "PUBLICATION_CLOCK", "RECEIPT_CLOCK")


def _future_quote(top, mode, checkpoint, delay, clock_lead):
    changes = {}
    if mode in {"PRICE", "PRICE_AND_AVAILABILITY"}:
        changes.update(bid=None if top.bid is None else top.bid * 2,
                       ask=None if top.ask is None else top.ask * 2)
        if top.depth is not None:
            changes["depth"] = tuple(tuple((price * 2, qty) for price, qty in side) for side in top.depth)
    if mode in {"AVAILABILITY", "PRICE_AND_AVAILABILITY"}:
        changes["ts_avail"] = top.ts_avail + delay
    if mode in {"EVENT_CLOCK", "PUBLICATION_CLOCK", "RECEIPT_CLOCK"}:
        early = checkpoint - clock_lead
        clocks = ("ts_event", "ts_pub", "ts_recv")
        field = {"EVENT_CLOCK": "ts_event", "PUBLICATION_CLOCK": "ts_pub", "RECEIPT_CLOCK": "ts_recv"}[mode]
        index = clocks.index(field)
        present = [getattr(top, clock) for clock in clocks[index:] if getattr(top, clock) is not None]
        early = min([early, *present])
        for clock in clocks[:index]:
            prior = getattr(top, clock)
            if prior is not None and prior > early:
                changes[clock] = early
        changes[field] = early
    return replace(top, **changes)


class _PerturbedFuturePortal(_PrefixPortal):
    def __init__(self, db, end, checkpoint, delay, mode, clock_lead):
        super().__init__(db, end)
        self.checkpoint, self.delay, self.mode = checkpoint, delay, mode
        self.clock_lead = clock_lead
        self.modified = {}

    def tops(self, symbol, start, end):
        raw_start = min(start, max(self.checkpoint, start - self.delay))
        output = []
        for top in super().tops(symbol, raw_start, end):
            if top.ts_avail >= self.checkpoint:
                changed = _future_quote(top, self.mode, self.checkpoint, self.delay, self.clock_lead)
                if changed != top:
                    key = symbol, top.ts_avail, top.provider_seq
                    self.modified[key] = digest([changed.ts_event, changed.ts_pub, changed.ts_recv,
                                                 changed.ts_avail, changed.bid, changed.ask, changed.depth])
                top = changed
            if start <= top.ts_avail < end:
                output.append(top)
        return output


def _known(decisions, cutoff):
    # Outcome marks are later evaluation evidence, not decision-time state.
    return [{k: v for k, v in row.items() if k != "marks"}
            for row in decisions if instant(row["t"]) < cutoff]


def _compare(expected, actual):
    differences = []
    for i in range(max(len(expected), len(actual))):
        left = expected[i] if i < len(expected) else None
        right = actual[i] if i < len(actual) else None
        if left != right:
            differences.append({"index": i, "expected_at": left and left["t"], "actual_at": right and right["t"],
                                "expected_digest": digest(left), "actual_digest": digest(right)})
    return {"status": "DIFFERENT" if differences else "MATCH" if expected else "NO_COMPARABLE_DECISIONS",
            "compared_decisions": min(len(expected), len(actual)), "expected_decisions": len(expected),
            "actual_decisions": len(actual), "difference_count": len(differences), "differences": differences[:10]}


def _audit_variants(db, replay, full, start, end, checkpoints, delay, clock_lead):
    report = {mode: [] for mode in _FUTURE_MODES}
    for checkpoint in sorted(checkpoints):
        expected = _known(full["decisions"], checkpoint)
        for mode in _FUTURE_MODES:
            portal = _PerturbedFuturePortal(db, end, checkpoint, delay, mode, clock_lead)
            perturbed = replay(start, end, portal=portal)
            compared = _compare(expected, _known(perturbed["decisions"], checkpoint))
            if not portal.modified:
                compared["status"] = "NO_FUTURE_OBSERVATIONS_EXERCISED"
            report[mode].append({"checkpoint": iso(checkpoint), "modified_observations": len(portal.modified),
                                 "modified_input_digest": digest(sorted(portal.modified.values())),
                                 "future_data_digest": perturbed["data_digest"], **compared})
    return report


def _perturbation_delay(request):
    latency = request.get("future_perturbation_ms")
    if type(latency) is not int or not 0 < latency <= 60_000:
        raise ValueError("future perturbation must be an integer 1..60000ms")
    return timedelta(milliseconds=latency)


def _post_warmup_actions(report, portal, symbol, until):
    orders = {order["ref"]: order for order in report["orders"]}
    rows = []
    for decision in report["decisions"]:
        if instant(decision["t"]) <= until:
            continue
        order = orders.get(decision.get("order"), {})
        fields = ("side", "status", "reason", "qty", "fill_time")
        execution = {key: order[key] for key in fields if key in order}
        if order.get("status") == "FILLED":
            precision = portal.spec_at(symbol, instant(order["fill_time"])).qty_decimals
            if precision is not None:
                units = decimal(order["qty"], "executed quantity").scaleb(precision)
                if units == units.to_integral_value():
                    execution["lot_precision"] = precision
        rows.append({"t": decision["t"], "action": decision["action"], "skipped": decision.get("skipped"),
                     "balances_before": decision["balances_before"], "execution": execution})
    return rows


def _warmup_action_checks(db, replay, symbol, start, end, checkpoints, histories):
    if not histories:
        return []
    until = max(*checkpoints, *histories)
    portal = _PrefixPortal(db, end)
    reference = _post_warmup_actions(replay(start, end, portal=portal, warmup_until=until), portal, symbol, until)
    checks = []
    for history in sorted(histories):
        candidate = _post_warmup_actions(replay(history, end, portal=portal, warmup_until=until), portal, symbol, until)
        lot_pairs = sum(
            left["t"] == right["t"] and "lot_precision" in left["execution"] and "lot_precision" in right["execution"]
            for left, right in zip(reference, candidate)
        )
        checks.append({
            "history_from": iso(history), "orders_after": iso(until), "lot_rounded_fills_compared": lot_pairs,
            "same_opening_balances": bool(reference and candidate
                                          and reference[0]["balances_before"] == candidate[0]["balances_before"]),
            **_compare(reference, candidate),
        })
    return checks


def audit_strategy(db, request, *, store):
    expected = "symbol strategy params from to resolution cash fee_rate latency_ms checkpoints history_starts"
    perturbation = type(request) is dict and "future_perturbation_ms" in request
    fields(request, expected + " future_perturbation_ms" if perturbation else expected)
    delay = _perturbation_delay(request) if perturbation else None
    symbol = request["symbol"]
    if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", symbol) or store not in ("live", "demo"):
        raise ValueError("invalid market or selected store")
    start, end = instant(request["from"]), instant(request["to"])
    spec = BarSpec(request["resolution"])
    if not start < end <= now_utc() or end - start > timedelta(days=31) or spec.resolution == "session":
        raise ValueError("need a past fixed-bar window of at most 31 days")
    if (end - start) // spec.step > 1440:
        raise ValueError("audit is limited to 1440 bars per replay")
    checkpoints, histories = request["checkpoints"], request["history_starts"]
    if type(checkpoints) is not list or not 1 <= len(checkpoints) <= 8 or type(histories) is not list or len(histories) > 4:
        raise ValueError("need 1..8 checkpoints and at most four prehistory starts")
    checkpoints = [instant(t) for t in checkpoints]
    histories = [instant(t) for t in histories]
    if (len(set(checkpoints)) != len(checkpoints) or any(not start < t < end for t in checkpoints)
            or len(set(histories)) != len(histories) or any(not start < t < end for t in histories)):
        raise ValueError("checkpoints and prehistory starts must be distinct and inside the window")
    latency = request["latency_ms"]
    if type(latency) is not int or not 0 <= latency <= 60000:
        raise ValueError("latency must be 0..60000ms")
    cash = decimal(request["cash"], "cash", positive=True)
    cost = CostModel(fee_rate=rate(request["fee_rate"]), latency=timedelta(milliseconds=latency))
    selected = create_strategy(request["strategy"], request["params"])
    if db.c.in_transaction:
        raise ValueError("strategy audit requires its own read snapshot")
    db.c.execute("BEGIN")
    try:
        # Include auxiliary markets: reference strategies may read their quotes too.
        count = db.c.execute("SELECT count(*) FROM book_top WHERE ts_avail>=? AND ts_avail<?", (iso(start - timedelta(seconds=120)), iso(end))).fetchone()[0]
        runs_per_checkpoint = 1 + (len(_FUTURE_MODES) if perturbation else 0)
        warmup_runs = 1 + len(histories) if histories else 0
        if count * (1 + len(checkpoints) * runs_per_checkpoint + len(histories) + warmup_runs) > 500000:
            raise ValueError("audit observation budget exceeded")
        rules = RuleService(db)

        def replay(a, b, *, portal=None, warmup_until=None):
            options = {"warmup_until": warmup_until} if warmup_until is not None else {}
            return run(portal if portal is not None else _PrefixPortal(db, b), lambda t: rules.load(min(t, b))[1],
                       create_strategy(request["strategy"], selected.params), symbol, a, b,
                       spec.resolution, cash, cost, **options)

        full = replay(start, end)
        perturbed = _audit_variants(db, replay, full, start, end, checkpoints, delay, 2 * spec.step) if perturbation else {}
        checks = []
        for cutoff in sorted(checkpoints):
            prefix = replay(start, cutoff)
            checks.append({"cutoff_exclusive": iso(cutoff), "prefix_data_digest": prefix["data_digest"],
                           **_compare(_known(full["decisions"], cutoff), _known(prefix["decisions"], cutoff))})
        full_rows = _known(full["decisions"], end)
        last = full_rows[-1] if full_rows else None
        history_checks = []
        for a in sorted(histories):
            rows = _known(replay(a, end)["decisions"], end)
            row = rows[-1] if rows else None
            comparable = bool(last and row and row["t"] == last["t"])
            left, right = (last or {}).get("feature_values"), (row or {}).get("feature_values")
            comparable = comparable and isinstance(left, dict) and bool(left) and isinstance(right, dict) and bool(right)
            history_checks.append({"from": iso(a), "at": row and row["t"],
                "status": "NOT_COMPARABLE" if not comparable else "EXACT_MATCH" if left == right else "HISTORY_SENSITIVE",
                "baseline_features": left if comparable else None, "variant_features": right,
                "holdings_and_actions_compared": False})
        warmup_actions = _warmup_action_checks(db, replay, symbol, start, end, checkpoints, histories)
    finally:
        db.c.rollback()
    result = {"schema": "strategy-audit/1", "engine": ENGINE_VERSION, "store": store, "synthetic": store == "demo",
              "symbol": symbol, "strategy": request["strategy"], "params": selected.params, "request": request,
              "decision_digest": digest(full_rows), "data_digest": full["data_digest"], "last_decision_at": last and last["t"],
              "prefix_checks": checks, "history_checks": history_checks, "warmup_action_checks": warmup_actions,
              "proves_absence_of_bias": False, "funded_authority": False,
              "status": "PREFIX_DIFFERENCE" if any(r["status"] == "DIFFERENT" for r in checks)
              else "CHECKED_PREFIXES_MATCH" if all(r["status"] == "MATCH" for r in checks) else "NO_COMPARABLE_DECISIONS",
              "limits": ["Only selected checkpoints and the registered native strategy were checked.",
                         "History sensitivity is descriptive; different prehistory can legitimately change recursive indicators.",
                         "Market-source authenticity, future profitability and untriggered branches are not established."]}
    if perturbation:
        result["future_observation_checks"] = perturbed["PRICE_AND_AVAILABILITY"]
        result["future_mode_checks"] = perturbed
        if any(row["status"] == "DIFFERENT" for checks in perturbed.values() for row in checks) and result["status"] != "PREFIX_DIFFERENCE":
            result["status"] = "FUTURE_OBSERVATION_DIFFERENCE"
    result["report_id"] = digest(result)[:16]
    return result
