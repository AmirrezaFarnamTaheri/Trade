"""Strict JSON interface and read-only journal projection for liquidity analysis."""

import json
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from ...adapters.persistence.financial_store import FinancialStore
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    FinancialEnvironment,
    LedgerScope,
)
from ...domain.instruments.quanta import AssetScaleSpec
from .liquidity_contracts import (
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
)
from .liquidity_ladder import evaluate_liquidity_ladder
from .treasury_service import VenueOperationalStatus

LIQUIDITY_SCHEMA = "tradinggym-liquidity-ladder/1"


def _keys(body, required, optional=()):
    if type(body) is not dict or not set(required) <= body.keys() or body.keys() - set(required) - set(optional):
        raise ValueError("liquidity JSON fields do not match the declared schema")


def _time(value):
    if type(value) is not str:
        raise ValueError("liquidity time requires an ISO-8601 string")
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("liquidity time requires a timezone")
    return result


def _scale(value):
    _keys(value, ("asset", "atomic_exponent"))
    return AssetScaleSpec(**value)


def _account(value):
    _keys(value, ("node_id", "scope", "owner_id", "scale", "available_quanta", "evidence_ref"),
          ("receivable_quanta", "reserved_quanta", "gross_debt_quanta", "minimum_buffer_quanta",
           "status", "access_expires_at", "observed_at"))
    row = value.copy()
    scope = row["scope"]
    _keys(scope, ("environment", "venue_id", "account_id"))
    row["scope"] = LedgerScope(FinancialEnvironment(scope["environment"]), scope["venue_id"], scope["account_id"])
    row["scale"] = _scale(row["scale"])
    row["status"] = VenueOperationalStatus(row.get("status", "ACTIVE"))
    if row.get("access_expires_at") is not None:
        row["access_expires_at"] = _time(row["access_expires_at"])
    if row.get("observed_at") is not None:
        row["observed_at"] = _time(row["observed_at"])
    return LiquidityAccount(**row)


def _liability(value):
    _keys(value, ("liability_id", "node_id", "owner_id", "scale", "amount_quanta", "due_at", "evidence_ref"),
          ("priority",))
    return DatedLiability(**{**value, "scale": _scale(value["scale"]), "due_at": _time(value["due_at"])})


def _receivable(value):
    _keys(value, ("receipt_id", "node_id", "amount_quanta", "earliest_at", "latest_at", "evidence_ref"))
    return DatedReceivable(**{**value, "earliest_at": _time(value["earliest_at"]),
                             "latest_at": None if value["latest_at"] is None else _time(value["latest_at"])})


def _transfer(value):
    _keys(value, ("transfer_id", "source_node", "destination_node", "owner_id", "scale", "amount_quanta",
                  "fee_quanta", "send_at", "arrive_at", "rights_expires_at", "evidence_ref"))
    row = {**value, "scale": _scale(value["scale"])}
    row.update((field, _time(row[field])) for field in ("send_at", "arrive_at", "rights_expires_at"))
    return DatedTransfer(**row)


def evaluate_liquidity_body(body):
    """Return a JSON-serializable exact-quanta report; never execute a plan."""
    _keys(body, ("schema", "as_of", "accounts", "liabilities"), ("receivables", "transfers", "evidence_kind"))
    if body["schema"] != LIQUIDITY_SCHEMA:
        raise ValueError("unsupported liquidity schema")
    rows = {}
    for field, parser in (("accounts", _account), ("liabilities", _liability),
                           ("receivables", _receivable), ("transfers", _transfer)):
        raw = body.get(field, [])
        if type(raw) is not list:
            raise ValueError("liquidity collections require JSON arrays")
        rows[field] = tuple(parser(row) for row in raw)
    result = evaluate_liquidity_ladder(
        as_of=_time(body["as_of"]), **rows, evidence_kind=body.get("evidence_kind", "CALLER_SUPPLIED_UNVERIFIED"),
    )
    canonical = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    report = json.loads(json.dumps(asdict(result), default=lambda value: value.isoformat(), allow_nan=False))
    return {"schema": LIQUIDITY_SCHEMA, "input_sha256": sha256(canonical.encode("ascii")).hexdigest(), **report}


def accounts_from_journal(path: Path, scope: LedgerScope, owner_id: str) -> tuple[LiquidityAccount, ...]:
    """Project verified journal balances; owner/access rights remain caller facts.

    No scheduled receivable can draw on RESERVATION_HOLD or on an outbound
    ASSET_IN_TRANSIT balance with an unknown destination. An unsettled order,
    collateral or protected hedge therefore never becomes spendable simply by
    supplying an optimistic future receipt. Reconciliation breaks freeze access.
    """
    snapshot = FinancialStore.scope_snapshot(Path(path), scope)
    amounts = {}
    for account, quantity in snapshot.balances:
        kind = account.account_class
        field = _balance_field(kind)
        if field is None:
            continue
        entry = amounts.setdefault(account.scale, {})
        entry[field] = entry.get(field, 0) + (-quantity if field == "gross_debt_quanta" else quantity)
    status = VenueOperationalStatus.FROZEN if snapshot.reconciliation_breaks else VenueOperationalStatus.ACTIVE
    return tuple(LiquidityAccount(
        node_id=f"{scope.venue_id}:{scope.account_id}:{scale.asset}", scope=scope, owner_id=owner_id,
        scale=scale, available_quanta=quantities.pop("available_quanta", 0),
        evidence_ref=f"financial-journal:{snapshot.head.tx_sha256}", status=status,
        observed_at=snapshot.through, **quantities,
    ) for scale, quantities in sorted(amounts.items(), key=lambda row: row[0].asset))


def _balance_field(kind):
    if kind == AccountClass.ASSET_AVAILABLE:
        return "available_quanta"
    if kind == AccountClass.CLEARING_UNSETTLED:
        return "receivable_quanta"
    if kind in (AccountClass.RESERVATION_HOLD, AccountClass.ASSET_IN_TRANSIT):
        return "reserved_quanta"
    if kind in (AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST, AccountClass.LIABILITY_DEFICIT):
        return "gross_debt_quanta"
    return None
