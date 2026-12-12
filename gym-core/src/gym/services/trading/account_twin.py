"""Read-only simulated account projections rebuilt from a verified journal."""

from dataclasses import asdict

from ...adapters.persistence.financial_store import FinancialStore
from ...domain.market_models import decimal, fields
from ...domain.model import iso
from .account_valuation import ValuationScenario
from .account_valuation import decimal_amount as decimal_amount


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
        if state.portfolio_risk_mandate is not None:
            report["portfolio_risk_mandate"] = state.portfolio_risk_mandate.body()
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
        scenario = ValuationScenario.from_request(request)
        state = self.snapshot
        scenario.require_cutoff(state.through)
        return scenario.project(state.balances, unresolved=bool(state.reconciliation_breaks))


def _portfolio_scopes(rows, environment):
    from ...domain.accounting.double_entry_ledger import LedgerScope

    if type(rows) is not list or not 1 <= len(rows) <= 64:
        raise ValueError("portfolio risk requires 1..64 scope revisions")
    revisions = {}
    for row in rows:
        fields(row, "venue_id account_id scope_seq")
        scope = LedgerScope(environment, row["venue_id"], row["account_id"])
        if scope in revisions:
            raise ValueError("duplicate portfolio scope revision")
        if type(row["scope_seq"]) is not int or row["scope_seq"] < 0:
            raise ValueError("exact nonnegative scope revision required")
        revisions[scope] = row["scope_seq"]
    return revisions


def parse_portfolio_order(row):
    from ...domain.accounting.order_attempt import SpotOrderTerms
    from ...domain.instruments.quanta import AssetScaleSpec

    fields(row, "base quote side limit_price proceeds_on_settlement")
    scales = []
    for key in ("base", "quote"):
        fields(row[key], "asset atomic_exponent")
        scale = AssetScaleSpec(**row[key])
        if scale.atomic_exponent > 18 or len(scale.asset) > 24:
            raise ValueError("portfolio risk requires bounded instrument scales")
        scales.append(scale)
    limit = row["limit_price"]
    return SpotOrderTerms(*scales, row["side"], None if limit is None else decimal(limit, positive=True),
                          row["proceeds_on_settlement"])


def parse_portfolio_policy(body):
    from ...domain.spot_risk import SpotAdmissionRisk

    mixed = isinstance(body, dict) and body.get("schema") == "gross-spot-risk/2"
    fields(body, "schema quote_asset marks max_gross_weight stresses minimum_quote_proceeds" + (" cash_marks" if mixed else ""))
    marks, stresses = body["marks"], body["stresses"]
    if type(marks) is not dict or len(marks) > 256 or type(stresses) is not dict or len(stresses) != 7:
        raise ValueError("bounded marks and seven explicit stress scenarios required")
    maps = [marks, *stresses.values()] + ([body["cash_marks"]] if mixed else [])
    if (mixed and (type(body["cash_marks"]) is not dict or not 1 <= len(body["cash_marks"]) <= 256)
            or any(type(mapping) is not dict or len(mapping) > 512 for mapping in maps)):
        raise ValueError("bounded rational maps required")
    numbers = [body["max_gross_weight"], body["minimum_quote_proceeds"],
               *(value for mapping in maps for value in mapping.values())]
    if any(type(number) is not str or len(number) > 64 for number in numbers):
        raise ValueError("bounded canonical rational strings required")
    try:
        risk = SpotAdmissionRisk.from_body(body)
        risk.policy.validate_stress_coordinates()
        return risk
    except (TypeError, KeyError, ZeroDivisionError) as error:
        raise ValueError("invalid portfolio risk policy") from error


def risk_bounds(report):
    return [{**asdict(bound), **{key: str(getattr(bound, key)) for key in ("previous", "worst", "completed")}}
            for bound in report.bounds]


def portfolio_risk_report(path, proposal_scope, request):
    """Strict scenario report over one verified journal; it never submits orders."""
    from ...domain.strategy import digest

    fields(request, "schema scope_revisions risk terms quantity_quanta quote_reserve_quanta")
    if request["schema"] != "portfolio-spot-risk/1":
        raise ValueError("unsupported portfolio risk schema")
    revisions = _portfolio_scopes(request["scope_revisions"], proposal_scope.environment)
    order = parse_portfolio_order(request["terms"])
    risk = parse_portfolio_policy(request["risk"])
    quantity, reserve = request["quantity_quanta"], request["quote_reserve_quanta"]
    if any(type(value) is not int or not 0 <= value <= 10**30 for value in (quantity, reserve)):
        raise ValueError("bounded exact integer order quantities required")
    observation = FinancialStore.assess_portfolio_spot_risk(path, revisions, proposal_scope, risk, order, quantity, reserve)
    return {"schema": request["schema"], "status": "VERIFIED", "head": asdict(observation.head),
            "scope_revisions": request["scope_revisions"], "proposal_scope": asdict(proposal_scope),
            "request_sha256": digest({"proposal_scope": asdict(proposal_scope), "request": request}),
            "scenario_basis": "CALLER_SUPPLIED_MARKS_AND_LIMITS", "atomic_admission": False,
            "funded_authority": observation.funded_authority, "allowed": observation.risk.allowed,
            "reason": observation.risk.reason,
            "bounds": risk_bounds(observation.risk)}


def portfolio_valuation_report(path, selected_scope, request):
    """Value explicitly selected account revisions at one verified native journal head."""
    from ...domain.strategy import digest

    fields(request, "schema scope_revisions numeraire at max_age_seconds marks")
    if request["schema"] != "portfolio-valuation/1":
        raise ValueError("unsupported portfolio valuation schema")
    revisions = _portfolio_scopes(request["scope_revisions"], selected_scope.environment)
    if selected_scope not in revisions:
        raise ValueError("portfolio valuation must include the selected scope")
    scenario = ValuationScenario.from_request({key: request[key] for key in
                                              ("numeraire", "at", "max_age_seconds", "marks")})
    snapshots = FinancialStore.scopes_snapshot(path, tuple(revisions))
    accounts, balances = [], []
    unresolved = False
    for scope, state in snapshots.items():
        if state.scope_seq != revisions[scope]:
            raise ValueError("portfolio scope changed since valuation request")
        if not state.scope_seq:
            raise ValueError("portfolio valuation cannot include an empty scope")
        scenario.require_cutoff(state.through)
        broken = bool(state.reconciliation_breaks)
        unresolved |= broken
        balances.extend(state.balances)
        accounts.append({"scope": asdict(scope), "scope_seq": state.scope_seq, "journal_through": iso(state.through),
                         "reconciliation_breaks": state.reconciliation_breaks,
                         "valuation": scenario.project(state.balances, unresolved=broken, gross=True)})
    return {"schema": request["schema"], "status": "VERIFIED", "head": asdict(next(iter(snapshots.values())).head),
            "request_sha256": digest({"selected_scope": asdict(selected_scope), "request": request}),
            "scope_revisions": request["scope_revisions"], "accounts": accounts,
            "valuation": scenario.project(balances, unresolved=unresolved, gross=True),
            "scope": "SELECTED_NATIVE_JOURNAL_ACCOUNTS", "read_only": True, "funded_authority": False,
            "atomic_admission": False}
