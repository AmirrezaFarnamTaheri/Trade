"""Quote proceeds from an admitted spot sale remain encumbered until settlement."""

from .double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    LedgerAccount,
    transfer,
)
from .order_attempt import OrderEventKind

_PREFIX = "sale-proceeds:"


def sale_proceeds_account(terms, order_id):
    if terms.proceeds_on_settlement:
        return LedgerAccount(terms.quote, AccountClass.CLEARING_UNSETTLED, _PREFIX + order_id)
    return None


def is_sale_proceeds(account):
    return account.account_class == AccountClass.CLEARING_UNSETTLED and account.sub_key.startswith(_PREFIX)


def release_sale_proceeds(account, amount):
    if not amount:
        return ()
    return transfer(account.scale, amount, AccountClass.CLEARING_UNSETTLED, AccountClass.ASSET_AVAILABLE,
                    source_key=account.sub_key)


def validate_sale_proceeds(tx, prior, attempt):
    event = tx.order_event
    protected = tuple(p for p in tx.postings if is_sale_proceeds(p.account))
    account = sale_proceeds_account(attempt.terms, event.order_id) if event is not None and attempt is not None else None
    if account is None or event.kind not in (OrderEventKind.FILL, OrderEventKind.SETTLED):
        if protected:
            raise AccountingInvariantError("sale proceeds require their admitted fill or settlement")
        return
    if any(p.account != account for p in protected):
        raise AccountingInvariantError("order effect touches another sale's proceeds")
    if event.kind == OrderEventKind.SETTLED:
        expected = release_sale_proceeds(account, prior.get(account, 0))
        if protected != expected[:1]:
            raise AccountingInvariantError("settlement must release exactly the cleared sale proceeds")
        return
    _validate_sale_fill(tx, account, protected)


def _validate_sale_fill(tx, account, protected):
    quote = tuple(p for p in tx.postings if p.account.scale == account.scale)
    if any(p.account.account_class == AccountClass.ASSET_AVAILABLE for p in quote):
        raise AccountingInvariantError("unsettled sale fill cannot change spendable quote cash")
    gross = -sum(p.delta_quanta for p in quote if p.account.account_class == AccountClass.CLEARING_EXCHANGE_SWAP)
    fee = sum(p.delta_quanta for p in quote if p.account.account_class == AccountClass.EXPENSE_FEE)
    expected = (gross, -fee) if fee else (gross,)
    if not 0 <= fee <= gross or tuple(p.delta_quanta for p in protected) != expected:
        raise AccountingInvariantError("unsettled quote proceeds must equal gross sale proceeds less the quote fee")
