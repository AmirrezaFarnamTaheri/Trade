"""Ring-fence declared dated obligations before the native trading replay."""

from dataclasses import asdict
from decimal import Decimal

from ..domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.market_models import instant
from .treasury.liquidity_contracts import DatedLiability, LiquidityAccount
from .treasury.liquidity_ladder import evaluate_liquidity_ladder
from .treasury.treasury_service import VenueOperationalStatus


def reserve_treasury(request, account, request_sha256):
    scale = AssetScaleSpec(account["quote_asset"], account["quote_exponent"])
    cash, buffer = (scale.quanta(Decimal(account[key])) for key in ("opening_cash", "minimum_buffer"))
    start, end = instant(request["from"]), instant(request["to"])
    expires = instant(account["access_expires_at"]) if account["access_expires_at"] is not None else None
    owner = request["mandate"]["owner_id"]
    scope = LedgerScope(FinancialEnvironment.PAPER, account["venue"], account["account_id"])
    node_id = ":".join((account["venue"], account["account_id"], scale.asset))
    node = LiquidityAccount(node_id, scope, owner, scale, cash, request_sha256,
        minimum_buffer_quanta=buffer, status=VenueOperationalStatus(account["status"]),
        access_expires_at=expires, observed_at=start)
    liabilities = tuple(DatedLiability(row["liability_id"], node_id, owner, scale, scale.quanta(Decimal(row["amount"])),
        instant(row["due_at"]), row["evidence_ref"], row["priority"]) for row in account["liabilities"])
    ladder = evaluate_liquidity_ladder(as_of=start, accounts=(node,), liabilities=liabilities)
    obligations = sum(row.amount_quanta for row in liabilities)
    reason = None
    if node.status not in (VenueOperationalStatus.ACTIVE, VenueOperationalStatus.WITHDRAWAL_HALTED):
        reason = "ACCOUNT_ACCESS_UNAVAILABLE"
    elif expires is not None and expires <= end:
        reason = "ACCESS_DOES_NOT_COVER_REPLAY_HORIZON"
    elif not ladder.baseline.feasible_on_declared_deadlines or cash < buffer + obligations:
        reason = "TREASURY_OBLIGATIONS_UNFUNDED_OR_PAST_DUE"
    investable = 0 if reason else cash - buffer - obligations
    if not investable and reason is None and not account["opening_holdings"]:
        reason = "NO_CASH_AFTER_TREASURY_RESERVE"
    return {"scope": asdict(scope), "quote_asset": scale.asset, "quote_exponent": scale.atomic_exponent,
        "opening_cash_quanta": cash, "buffer_quanta": buffer, "liability_reserve_quanta": obligations,
        "ring_fenced_quanta": cash - investable, "investable_quanta": investable,
        "investable_cash": str(scale.amount(investable)), "reason": reason, "ladder": asdict(ladder),
        "reservation_scope": "RESEARCH_OPENING_CASH_PARTITION", "financial_reservation_created": False}
