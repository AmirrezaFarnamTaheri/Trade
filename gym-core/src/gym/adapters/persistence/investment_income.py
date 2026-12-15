"""Record-date and prefix checks shared by income publication and semantic replay."""

import json

from ...domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
from ...domain.accounting.investment_income import (
    LEGACY_SCHEMA,
    OWNERSHIP_SCHEMA,
    IncomePhase,
)
from ...domain.model import parse_ts
from .store_contracts import _scope


def validate_income_command(tx, classification, observation):
    if tx.income_event is not None and (classification != "OBSERVED_FACT" or observation is not None):
        raise ValueError("investment income is a declared local modeled fact")


def validate_income_history(db, tx, timestamp, before_seq):
    event = tx.income_event
    if event is None:
        return
    terms, scope, at = event.terms, _scope(tx.scope), parse_ts(timestamp)
    through, = db.execute("SELECT max(ts_committed) FROM ledger_transactions WHERE "
                          "(environment,venue_id,account_id)=(?,?,?) AND seq<?", (*scope, before_seq)).fetchone()
    if event.known_at > at or (through is not None and at < parse_ts(through)):
        raise ValueError("investment income precedes known evidence or account clock")
    if event.phase == IncomePhase.ACCRUE:
        if at != terms.record_at:
            raise ValueError("income accrual must match record-date holdings")
        if db.execute("SELECT 1 FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                      "AND event_kind=? AND seq<? AND json_extract(payload_json,'$.income_event.terms.terms_ref')=? "
                      "AND json_extract(payload_json,'$.income_event.terms.security[0]')=? LIMIT 1",
                      (*scope, IncomePhase.ACCRUE.value, before_seq, terms.terms_ref, terms.security.asset)).fetchone():
            raise ValueError("income entitlement evidence already consumed for this holding")
        return
    if at < terms.due_at:
        raise ValueError("income closure precedes due date")
    prior = db.execute("SELECT payload_json FROM ledger_transactions WHERE "
                       "(environment,venue_id,account_id,idempotency_key)=(?,?,?,?) AND seq<?",
                       (*scope, event.clearing_key + ":accrue", before_seq)).fetchone()
    if prior is None or json.loads(prior[0]).get("income_event", {}).get("terms") != terms.body():
        raise ValueError("income closure requires matching earlier accrual")


def validate_income_state(tx, balances, *, historical=False):
    event = tx.income_event
    if event is None:
        return
    terms, state = event.terms, dict(balances)
    claim = state.get(LedgerAccount(terms.cash, AccountClass.CLEARING_UNSETTLED, event.clearing_key), 0)
    if event.phase == IncomePhase.ACCRUE:
        if event.schema == LEGACY_SCHEMA and not historical:
            raise ValueError("new income accrual requires version 2 ownership terms")
        # Borrowed units enter gross custody. Without a rights attribution model,
        # same-security debt makes beneficial ownership ambiguous, even if units are reserved.
        if event.schema == OWNERSHIP_SCHEMA and any(
                quantity and account.scale.asset == terms.security.asset and account.account_class in (
                AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST, AccountClass.LIABILITY_DEFICIT)
                for account, quantity in state.items()):
            raise ValueError("income entitlement cannot be inferred with outstanding security liabilities")
        # Only settled owned units qualify; unsettled receipts do not.
        owned = sum(quantity for account, quantity in state.items() if account.scale == terms.security
                    and account.account_class in (AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD))
        if owned != terms.units_quanta or claim:
            raise ValueError("income entitlement differs from exact record-date settled holdings")
    elif claim != terms.net_quanta:
        raise ValueError("income closure requires exact outstanding claim")
