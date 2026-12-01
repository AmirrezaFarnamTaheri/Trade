"""Read-only simulated account projections rebuilt from a verified journal."""

from dataclasses import asdict
from datetime import timedelta
from decimal import Context, Decimal, localcontext

from ...adapters.persistence.financial_store import FinancialStore
from ...domain.accounting.valuation import ValuationMark, value_account
from ...domain.market_models import decimal, fields, instant
from ...domain.model import iso


def decimal_amount(value):
    if value is None:
        return None
    precision = len(str(abs(value.numerator))) + len(str(value.denominator)) * 4 + 1
    with localcontext(Context(prec=precision)):
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def _lease_projection(lease):
    grant = lease.grant
    result = {"id": lease.lease_id, "state": lease.state.value, "asset": grant.scale.asset,
              "granted_quanta": str(grant.quanta), "expires_at": iso(grant.expires_at)}
    if grant.additional_allocations:
        result["allocations"] = [
            {"asset": row.scale.asset, "atomic_exponent": row.scale.atomic_exponent,
             "granted_quanta": str(row.quanta)}
            for row in grant.allocations
        ]
    return result


def _lot_projection(lot):
    body = asdict(lot)
    body["identity"] = lot.identity.body()
    return body


class AccountDigitalTwin:
    def __init__(self, path, scope):
        self.scope = scope
        self.snapshot = FinancialStore.scope_snapshot(path, scope)

    def project(self, valuation_request=None):
        state = self.snapshot
        report = {
            "schema": "account-digital-twin/1",
            "status": "VERIFIED" if state.scope_seq else "EMPTY_SCOPE",
            "head": asdict(state.head),
            "scope": asdict(self.scope),
            "scope_seq": state.scope_seq,
            "journal_through": iso(state.through),
            "reconciliation_breaks": state.reconciliation_breaks,
            "funded_authority": False,
            "balances": [
                {"asset": account.scale.asset, "atomic_exponent": account.scale.atomic_exponent,
                 "class": account.account_class.value, "sub_key": account.sub_key, "quanta": str(quanta)}
                for account, quanta in state.balances
            ],
            "lots": [_lot_projection(lot) for lot in state.lots],
            "orders": [
                {"id": order.order_id, "state": order.lifecycle.value, "side": order.terms.side,
                 "requested_quanta": str(order.requested_quanta), "filled_quanta": str(order.filled_quanta),
                 **({"protective_lot_id": order.protective_lot_id} if order.protective_lot_id is not None else {})}
                for order in state.orders
            ],
            "leases": [
                _lease_projection(lease)
                for lease in state.leases
            ],
        }
        if valuation_request is not None:
            report["valuation"] = self._valuation(valuation_request)
        if state.strategy_stops:
            report["strategy_stops"] = [asdict(stop) for stop in state.strategy_stops]
            for row, order in zip(report["orders"], state.orders, strict=True):
                row["cancellation"] = order.cancellation.value
            report["protective_lots"] = [
                {"lot_id": lot.identity.lot_id, "strategy_id": stop.strategy_id,
                 "engine_id": stop.protective_engine_id, "rank": stop.protective_rank,
                 "open_quanta": str(lot.open_quanta), "cost_basis_quanta": str(lot.cost_basis_quanta),
                 "holding_asset": lot.identity.holding_asset, "basis_asset": lot.identity.cost_basis_asset}
                for lot, stop in state.protective_lots
            ]
        if state.barrier_triggers:
            report["barrier_triggers"] = [trigger.body() for trigger in state.barrier_triggers]
        return report

    def _valuation(self, request):
        fields(request, "numeraire at max_age_seconds marks")
        numeraire, max_age = request["numeraire"], request["max_age_seconds"]
        if numeraire not in ("IRR", "TMN", "USDT", "USD"):
            raise ValueError("valuation numeraire must be IRR, TMN, USDT or USD")
        if type(max_age) is not int or not 0 < max_age <= 86_400:
            raise ValueError("max age must be positive and no greater than 86400 seconds")
        at, marks = instant(request["at"]), _marks(request["marks"])
        state = self.snapshot
        if state.through is not None and at < state.through:
            raise ValueError("valuation clock precedes the verified journal projection")
        value = value_account(state.balances, numeraire, marks, at, timedelta(seconds=max_age),
                              unresolved=bool(state.reconciliation_breaks))
        return {
            "numeraire": numeraire, "at": iso(at), "mark_basis": "SUPPLIED_SCENARIO",
            "marked_nav": decimal_amount(value.marked),
            "executable_nav": decimal_amount(value.executable),
            "stress_nav": decimal_amount(value.stress),
            "encumbered_marked": decimal_amount(value.encumbered_marked),
            "missing_assets": value.missing_assets,
            "status": ("MISSING_MARKS" if value.missing_assets else
                       "UNRECONCILED" if value.executable is None else "VALUED"),
            "source_refs": {asset: mark.source_ref for asset, mark in sorted(marks.items())},
        }


def _marks(rows):
    if not isinstance(rows, list) or len(rows) > 256:
        raise ValueError("valuation accepts at most 256 supplied market marks")
    marks = {}
    for row in rows:
        fields(row, "asset observed_at available_at mid bid ask stress_bid stress_ask source_ref")
        asset, source = row["asset"], row["source_ref"]
        if (not isinstance(asset, str) or not 1 <= len(asset) <= 24 or not asset.isascii()
                or not asset.isalnum() or asset.upper() != asset or asset in marks
                or not isinstance(source, str) or not 1 <= len(source) <= 256):
            raise ValueError("mark needs a unique asset and a valid source reference")
        prices = [decimal(row[key], key, positive=True) for key in ("mid", "bid", "ask", "stress_bid", "stress_ask")]
        marks[asset] = ValuationMark(asset, instant(row["observed_at"]), instant(row["available_at"]), *prices, source)
    return marks
