"""Journal-prefix checks shared by atomic FX commits and semantic replay."""

import json

from ...domain.accounting.cash_fx import CashFXEvent, CashFXPhase
from ...domain.accounting.double_entry_ledger import AccountClass
from ...domain.model import parse_ts
from .store_contracts import AdmissionsFrozenError, _scope


def validate_fx_command(tx, classification, observation):
    event = tx.fx_event
    if event is None:
        return
    expected = "PROPOSAL_ADMISSION" if event.phase == CashFXPhase.EXECUTE else "OBSERVED_FACT"
    if classification != expected or observation is not None or (event.phase == CashFXPhase.EXECUTE and not tx.origin_frame_id):
        raise ValueError("cash FX execution requires a proposal; settlement requires a local modeled fact")


def validate_fx_history(db, tx, timestamp, before_seq):
    """Only earlier journal entries can authorize a modeled cash settlement."""
    event = tx.fx_event
    if event is None:
        return
    terms, scope, at = event.terms, _scope(tx.scope), parse_ts(timestamp)
    through, = db.execute(
        "SELECT max(ts_committed) FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) AND seq<?",
        (*scope, before_seq),
    ).fetchone()
    if event.phase == CashFXPhase.EXECUTE:
        terms.validate_execution(at)
        if db.execute(
            "SELECT 1 FROM ledger_transactions WHERE environment=? AND venue_id=? AND event_kind=? AND seq<? "
            "AND json_extract(payload_json,'$.fx_event.terms.quote_evidence_ref')=? LIMIT 1",
            (*scope[:2], CashFXPhase.EXECUTE.value, before_seq, terms.quote_evidence_ref),
        ).fetchone():
            raise ValueError("FX quote already consumed on this venue")
    else:
        earlier = db.execute(
            "SELECT payload_json FROM ledger_transactions WHERE (environment,venue_id,account_id,idempotency_key)=(?,?,?,?) "
            "AND event_kind=? AND seq<?",
            (*scope, CashFXEvent(CashFXPhase.EXECUTE, terms).key, CashFXPhase.EXECUTE.value, before_seq),
        ).fetchone()
        if earlier is None:
            raise ValueError("FX settlement requires an earlier execution")
        if json.loads(earlier[0]).get("fx_event") != CashFXEvent(CashFXPhase.EXECUTE, terms).body():
            raise ValueError("FX settlement must bind matching execution terms")
        if at < terms.arrive_at:
            raise ValueError("FX settlement precedes its declared arrival")
    if through is not None and at < parse_ts(through):
        raise ValueError("cash FX event precedes the known account clock")


def validate_fx_state(tx, balances):
    if tx.fx_event is not None and tx.fx_event.phase == CashFXPhase.EXECUTE and any(
        amount and account.account_class in (AccountClass.SUSPENSE_UNRECONCILED, AccountClass.LIABILITY_DEFICIT)
        for account, amount in balances
    ):
        raise AdmissionsFrozenError("cash FX admission frozen by suspense or unresolved deficit")
