"""One exact displayed-capacity budget across separate paper account books."""

from decimal import Decimal, localcontext
from fractions import Fraction

from .decision_workflow import amount
from .model import EVENT_CLOCK_PROVEN, iso
from .sim import market_order
from .strategy import digest


def receipt_identity(instrument, top):
    if top.provider_seq is not None:
        clock = ("PROVIDER_SEQUENCE", top.connection_epoch, top.provider_seq)
    elif top.clock_status == EVENT_CLOCK_PROVEN and top.ts_event is not None:
        clock = ("PROVEN_EVENT", iso(top.ts_event))
    else:
        clock = ("AVAILABILITY_SCENARIO", iso(top.ts_avail))
    return instrument.venue, instrument.symbol, clock


class SharedExecutionCapacity:
    """Retain gross consumed quantity by venue, market, receipt identity and side."""

    def __init__(self, maximum_participation):
        self.rate = Fraction(amount(maximum_participation, "shared participation", positive=True, ceiling="1"))
        self.used, self.fingerprints, self.filled = {}, {}, set()
        self.events = []

    def observe(self, instrument, top):
        key = receipt_identity(instrument, top)
        fingerprint = digest((top.bid, top.ask, top.bid_qty, top.ask_qty, sorted(top.flags)))
        if key in self.fingerprints and self.fingerprints[key] != fingerprint:
            raise ValueError("shared receipt identity has conflicting book contents")
        self.fingerprints[key] = fingerprint
        return key

    def _remaining(self, instrument, top, side):
        key = self.observe(instrument, top)
        shown = top.ask_qty if side == "BUY" else top.bid_qty
        if shown is None or not shown.is_finite() or shown <= 0:
            return key, Fraction(0), Fraction(0)
        cap = Fraction(shown) * self.rate
        return key, cap, max(Fraction(0), cap - self.used.get((key, side), Fraction(0)))

    def execute(self, account_scope, book, instrument, side, fraction, decision_time, decision_quote,
                tops, start, cost, spec, rules, quota, ref, day_open=None, *, execution_limits=None, max_qty=None):
        if side not in ("BUY", "SELL") or not ref:
            raise ValueError("shared execution requires a named BUY or SELL order")
        if (type(account_scope) is not tuple or len(account_scope) != 3
                or account_scope[0] != instrument.venue or account_scope[2] != instrument.quote):
            raise ValueError("shared execution account cannot cross its venue or quote scope")
        if len(tops) > 1 or start != 0:
            raise ValueError("shared execution requires one chronological receipt at a time")
        args = (book, instrument, side, fraction, decision_time, decision_quote, tops, start, cost, spec, rules, quota, ref, day_open)
        options = {"execution_limits": execution_limits, "max_qty": max_qty}
        if not tops:
            return market_order(*args, **options)
        if (cost.order_type != "market" or cost.max_participation is None or cost.walk_depth or cost.carry_remainder
                or cost.impact_models or cost.hourly_costs or cost.postfill_costs):
            raise ValueError("shared execution requires capped, immediate best-level market orders")
        key, cap, remaining = self._remaining(instrument, tops[0], side)
        if (account_scope, ref) in self.filled:
            raise ValueError("a shared-capacity order cannot settle twice")
        with localcontext() as context:
            context.prec = 160
            ceiling = Decimal(remaining.numerator) / Decimal(remaining.denominator)
        options["max_qty"] = min(max_qty, ceiling) if max_qty is not None else ceiling
        result = market_order(*args, **options)
        quantity = Fraction(result.get("qty", "0")) if result["status"] == "FILLED" else Fraction(0)
        if quantity > remaining:
            raise ValueError("native fill exceeds shared receipt capacity")
        before = self.used.get((key, side), Fraction(0))
        self.used[key, side] = before + quantity
        if quantity:
            self.filled.add((account_scope, ref))
        if not remaining and result.get("reason") == "BELOW_MIN_NOTIONAL":
            result["reason"] = "SHARED_DISPLAYED_CAPACITY_EXHAUSTED"
        self.events.append({"account_scope": list(account_scope), "venue": instrument.venue,
            "symbol": instrument.symbol, "receipt": key[2], "available_at": iso(tops[0].ts_avail),
            "side": side, "ref": ref, "maximum_participation": _plain(self.rate),
            "capacity_quantity": _plain(cap), "used_before": _plain(before), "filled_quantity": _plain(quantity),
            "used_after": _plain(before + quantity), "status": result["status"], "reason": result.get("reason")})
        return result


def _plain(value):
    with localcontext() as context:
        context.prec = 160
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")
