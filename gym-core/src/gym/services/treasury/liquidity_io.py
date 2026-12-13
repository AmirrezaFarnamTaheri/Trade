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
    DatedFXConversion,
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
    MultilateralClearing,
    identity,
)
from .liquidity_ladder import evaluate_liquidity_ladder, evaluate_multilateral_liquidity
from .treasury_service import VenueOperationalStatus

LIQUIDITY_SCHEMA = "tradinggym-liquidity-ladder/1"
LIQUIDITY_FX_SCHEMA = "tradinggym-liquidity-ladder/2"
LIQUIDITY_CLEARING_SCHEMA = "tradinggym-liquidity-ladder/3"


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


def _conversion(value):
    _keys(value, ("conversion_id", "source_node", "destination_node", "owner_id", "source_scale",
                  "destination_scale", "source_quanta", "source_fee_quanta", "rate_numerator",
                  "rate_denominator", "destination_fee_quanta", "max_source_quanta", "quote_observed_at",
                  "quote_known_at", "quote_expires_at", "send_at", "arrive_at", "rights_expires_at",
                  "quote_evidence_ref", "rights_evidence_ref"))
    row = {**value, "source_scale": _scale(value["source_scale"]),
           "destination_scale": _scale(value["destination_scale"])}
    row.update((field, _time(row[field])) for field in ("quote_observed_at", "quote_known_at",
               "quote_expires_at", "send_at", "arrive_at", "rights_expires_at"))
    return DatedFXConversion(**row)


def _clearing_sets(raw, transfers):
    if type(raw) is not list or not 1 <= len(raw) <= 64:
        raise ValueError("one through 64 explicit multilateral clearing sets required")
    moves = {row.transfer_id: row for row in transfers}
    groups = []
    for item in raw:
        _keys(item, ("netting_id", "clearing_venue_id", "participant_nodes", "transfer_ids", "agreement_evidence_ref",
                     "agreement_observed_at", "agreement_known_at", "agreement_expires_at"))
        refs = item["transfer_ids"]
        if (type(refs) is not list or not 3 <= len(refs) <= 32
                or any(type(ref) is not str or ref not in moves for ref in refs)):
            raise ValueError("clearing requires three to 32 known transfers")
        if type(item["participant_nodes"]) is not list:
            raise ValueError("clearing requires explicit participants")
        group = {key: value for key, value in item.items() if key != "transfer_ids"}
        group["participant_nodes"] = tuple(group["participant_nodes"])
        group["transfers"] = tuple(moves[ref] for ref in refs)
        for key in ("agreement_observed_at", "agreement_known_at", "agreement_expires_at"):
            group[key] = _time(group[key])
        groups.append(MultilateralClearing(**group))
    return tuple(groups)


def evaluate_liquidity_body(body):
    """Return a JSON-serializable exact-quanta report; never execute a plan."""
    schema = body.get("schema") if type(body) is dict else None
    if schema not in (LIQUIDITY_SCHEMA, LIQUIDITY_FX_SCHEMA, LIQUIDITY_CLEARING_SCHEMA):
        raise ValueError("unsupported liquidity schema")
    optional = ("receivables", "transfers", "evidence_kind")
    required = ("schema", "as_of", "accounts", "liabilities")
    if schema != LIQUIDITY_SCHEMA:
        optional += ("conversions", "netting_sets")
    if schema == LIQUIDITY_CLEARING_SCHEMA:
        required += ("clearing_sets",)
    _keys(body, required, optional)
    rows = {}
    for field, parser in (("accounts", _account), ("liabilities", _liability),
                           ("receivables", _receivable), ("transfers", _transfer), ("conversions", _conversion)):
        raw = body.get(field, [])
        if type(raw) is not list:
            raise ValueError("liquidity collections require JSON arrays")
        rows[field] = tuple(parser(row) for row in raw)
    result = evaluate_liquidity_ladder(
        as_of=_time(body["as_of"]), **rows, evidence_kind=body.get("evidence_kind", "CALLER_SUPPLIED_UNVERIFIED"),
    )
    canonical = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    report = json.loads(json.dumps(asdict(result), default=lambda value: value.isoformat(), allow_nan=False))
    if schema == LIQUIDITY_SCHEMA:
        for scenario in ("baseline", "earliest_settlement", "latest_settlement"):
            report[scenario].pop("conversions")
    if "netting_sets" in body:
        report["netting_comparison"] = _netting_comparison(body["netting_sets"], rows["transfers"], rows["accounts"])
    if schema == LIQUIDITY_CLEARING_SCHEMA:
        groups = _clearing_sets(body["clearing_sets"], rows["transfers"])
        scenarios = evaluate_multilateral_liquidity(as_of=_time(body["as_of"]), **rows, clearings=groups)
        report["multilateral_clearing"] = {**json.loads(json.dumps({key: asdict(value) for key, value in scenarios.items()},
            default=lambda value: value.isoformat(), allow_nan=False)), "agreement_verified": False,
            "settlement_executed": False, "funded_authority": False}
    return {"schema": schema, "input_sha256": sha256(canonical.encode("ascii")).hexdigest(), **report}


def _netting_comparison(raw, transfers, accounts):
    """Compare explicitly paired reciprocal principal only; never change cash feasibility."""
    if type(raw) is not list or not 1 <= len(raw) <= 64:
        raise ValueError("netting requires one through 64 declared sets")
    moves = {row.transfer_id: row for row in transfers}
    nodes = {row.node_id: row for row in accounts}
    seen_sets, seen_transfers, results = set(), set(), []
    for item in raw:
        _keys(item, ("netting_id", "transfer_ids", "agreement_evidence_ref", "agreement_expires_at"))
        key, refs = item["netting_id"], item["transfer_ids"]
        identity(key, "netting identity")
        identity(item["agreement_evidence_ref"], "netting agreement evidence")
        if key in seen_sets:
            raise ValueError("duplicate netting identity")
        if (type(refs) is not list or len(refs) != 2 or any(type(ref) is not str for ref in refs)
                or refs[0] == refs[1] or any(ref not in moves or ref in seen_transfers for ref in refs)):
            raise ValueError("netting requires two distinct known transfers unused by another set")
        a, b = (moves[ref] for ref in sorted(refs))
        if ((a.source_node, a.destination_node) != (b.destination_node, b.source_node)
                or (a.owner_id, a.scale, a.send_at, a.arrive_at) != (b.owner_id, b.scale, b.send_at, b.arrive_at)):
            raise ValueError("netting requires reciprocal accounts, common owner, denomination and settlement window")
        expiry = _time(item["agreement_expires_at"])
        if min(expiry, a.rights_expires_at, b.rights_expires_at) <= a.arrive_at:
            raise ValueError("netting agreement and transfer rights must cover the entire settlement window")
        for node in (nodes[a.source_node], nodes[a.destination_node]):
            if node.status != VenueOperationalStatus.ACTIVE or (
                    node.access_expires_at is not None and node.access_expires_at <= a.arrive_at):
                raise ValueError("netting comparison requires declared active access through settlement")
        seen_sets.add(key)
        seen_transfers.update(refs)
        offset = min(a.amount_quanta, b.amount_quanta)
        principal = abs(a.amount_quanta - b.amount_quanta)
        outgoing = a if a.amount_quanta > b.amount_quanta else b
        results.append({"netting_id": key, "transfer_ids": sorted(refs), "owner_id": a.owner_id,
                        "scale": asdict(a.scale), "send_at": a.send_at.isoformat(), "arrive_at": a.arrive_at.isoformat(),
                        "agreement_evidence_ref": item["agreement_evidence_ref"],
                        "gross_principal_quanta": a.amount_quanta + b.amount_quanta,
                        "offset_each_direction_quanta": offset, "net_principal_quanta": principal,
                        "net_source_node": outgoing.source_node if principal else None,
                        "net_destination_node": outgoing.destination_node if principal else None,
                        "gross_fees_by_source": {a.source_node: a.fee_quanta, b.source_node: b.fee_quanta},
                        "status": "HYPOTHETICAL_PRINCIPAL_COMPARISON_ONLY"})
    return {"sets": sorted(results, key=lambda row: row["netting_id"]), "agreement_verified": False,
            "cash_feasibility_changed": False, "settlement_executed": False, "funded_authority": False}


def accounts_from_journal(path: Path, scope: LedgerScope, owner_id: str) -> tuple[LiquidityAccount, ...]:
    """Project verified journal balances; owner/access rights remain caller facts.

    No scheduled receivable can draw on RESERVATION_HOLD or on an outbound
    ASSET_IN_TRANSIT balance with an unknown destination. An unsettled order,
    collateral or protected hedge therefore never becomes spendable simply by
    supplying an optimistic future receipt. Reconciliation breaks freeze access.
    """
    return accounts_from_journal_scopes(path, {scope: owner_id})


def accounts_from_journal_scopes(path: Path, owners: dict[LedgerScope, str]) -> tuple[LiquidityAccount, ...]:
    """Project selected scopes at one journal head; never net balances or infer ownership."""
    if type(owners) is not dict:
        raise ValueError("explicit scope-to-owner mapping required")
    snapshots = FinancialStore.scopes_snapshot(Path(path), tuple(owners))
    accounts = tuple(row for scope, snapshot in snapshots.items()
                     for row in _project_accounts(scope, owners[scope], snapshot))
    if len({row.node_id for row in accounts}) != len(accounts):
        raise ValueError("ambiguous projected liquidity node identities")
    return accounts


def _project_accounts(scope, owner_id, snapshot):
    amounts = {}
    for account, quantity in snapshot.balances:
        kind = account.account_class
        field = _balance_field(kind)
        if field is None:
            continue
        entry = amounts.setdefault(account.scale, {})
        entry[field] = entry.get(field, 0) + (-quantity if field == "gross_debt_quanta" else quantity)
    unresolved = snapshot.reconciliation_breaks or any(
        account.account_class == AccountClass.SUSPENSE_UNRECONCILED and quantity
        for account, quantity in snapshot.balances
    )
    status = VenueOperationalStatus.FROZEN if unresolved else VenueOperationalStatus.ACTIVE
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
