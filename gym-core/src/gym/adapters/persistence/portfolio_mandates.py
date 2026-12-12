"""Journal-owned risk policy registrations and admission/transmission checks."""

import json
from dataclasses import dataclass

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    LedgerAccount,
)
from ...domain.accounting.order_attempt import OrderEventKind
from ...domain.model import parse_ts
from ...domain.portfolio_risk_mandate import (
    MANDATE_EVENT,
    MANDATE_PREFIX,
    PortfolioRiskMandate,
)
from ...domain.spot_risk import (
    SpotAdmissionRisk,
    SpotRiskDenied,
    SpotRiskInputsUnavailable,
)
from .store_contracts import (
    StaleAdmissionError,
    _portfolio_revision_body,
    _read_portfolio_revisions,
    _scope,
)


@dataclass(frozen=True, slots=True)
class MandateRegistration:
    mandate: PortfolioRiskMandate
    revisions: tuple

    def __post_init__(self):
        if (type(self.mandate) is not PortfolioRiskMandate or type(self.revisions) is not tuple
                or any(type(row) is not tuple or len(row) != 2 or type(row[1]) is not int or row[1] <= 0
                       for row in self.revisions)
                or tuple(scope for scope, _ in self.revisions) != self.mandate.scopes):
            raise ValueError("mandate registration requires exact ordered scope revisions")

    def transaction(self):
        return AccountingTransaction(self.mandate.owner, self.mandate.key, MANDATE_EVENT, ())

    def body(self):
        return {"terms": self.mandate.body(), "scope_revisions": _portfolio_revision_body(self.revisions)}

    @classmethod
    def from_body(cls, body):
        if type(body) is not dict or set(body) != {"terms", "scope_revisions"}:
            raise ValueError("invalid mandate registration")
        result = cls(PortfolioRiskMandate.from_body(body["terms"]), _read_portfolio_revisions(body["scope_revisions"]))
        if result.body() != body:
            raise ValueError("noncanonical mandate registration")
        return result


def registered_mandate(db, scope, before_seq=2**63 - 1):
    row = db.execute(
        "SELECT t.payload_json FROM ledger_transactions t WHERE t.environment=? AND t.event_kind=? AND t.seq<? "
        "AND EXISTS (SELECT 1 FROM json_each(t.payload_json,'$.portfolio_mandate.terms.scopes') member "
        "WHERE json_extract(member.value,'$[0]')=? AND json_extract(member.value,'$[1]')=? "
        "AND json_extract(member.value,'$[2]')=?) ORDER BY t.seq DESC LIMIT 1",
        (scope.environment.value, MANDATE_EVENT, before_seq, *_scope(scope)),
    ).fetchone()
    return None if row is None else MandateRegistration.from_body(json.loads(row[0])["portfolio_mandate"]).mandate


def validate_registration_command(tx, registration, classification, observation):
    if registration is None:
        if tx.event_kind == MANDATE_EVENT or tx.idempotency_key.startswith(MANDATE_PREFIX):
            raise ValueError("portfolio mandate requires a typed administrative registration")
    elif (type(registration) is not MandateRegistration or tx != registration.transaction()
          or classification != "OBSERVED_FACT" or observation is not None):
        raise ValueError("portfolio mandate requires a dedicated local registration")


def scope_prefix(db, scope, before_seq):
    return db.execute(
        "SELECT COALESCE(MAX(seq),0),MAX(ts_committed) FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND seq<?", (*_scope(scope), before_seq),
    ).fetchone()


def validate_registration_history(db, registration, timestamp, before_seq, *, new_policy=False):
    if registration is None:
        return
    mandate = registration.mandate
    if new_policy:
        mandate.policy.validate_stress_coordinates()
    if parse_ts(timestamp) != mandate.valid_from:
        raise ValueError("mandate registration must match its declared validity start")
    if db.execute("SELECT 1 FROM ledger_transactions WHERE environment=? AND event_kind=? AND idempotency_key=? "
                  "AND seq<? LIMIT 1", (mandate.owner.environment.value, MANDATE_EVENT, mandate.key, before_seq)).fetchone():
        raise ValueError("portfolio mandate identity already registered")
    for scope, expected in registration.revisions:
        revision, known = scope_prefix(db, scope, before_seq)
        if revision != expected:
            raise StaleAdmissionError("portfolio mandate scope changed since registration decision")
        if known is not None and parse_ts(known) > mandate.valid_from:
            raise ValueError("mandate registration precedes a member account clock")
        prior = registered_mandate(db, scope, before_seq)
        if prior is None:
            if mandate.supersedes is not None:
                raise ValueError("mandate renewal requires all prior members")
        elif prior.scopes != mandate.scopes or mandate.supersedes != prior.mandate_id:
            raise ValueError("overlapping portfolio mandate cannot change membership or bypass its predecessor")


def _effective_mandate(db, tx, timestamp, before_seq):
    mandate = registered_mandate(db, tx.scope, before_seq)
    if mandate is not None:
        at = parse_ts(timestamp)
        if not mandate.valid_from <= at < mandate.expires_at:
            raise SpotRiskDenied("portfolio risk mandate is expired or not yet valid")
        for member in mandate.scopes:
            _, through = scope_prefix(db, member, before_seq)
            if through is not None and at < parse_ts(through):
                raise StaleAdmissionError("mandated order precedes a portfolio member clock")
    return mandate


def validate_mandated_admission(db, tx, risk, revisions, timestamp, before_seq):
    if tx.order_event is None or tx.order_event.kind != OrderEventKind.ADMIT:
        return
    mandate = _effective_mandate(db, tx, timestamp, before_seq)
    if mandate is not None and (risk is None or risk.policy.body() != mandate.policy.body()
                                or set(dict(revisions)) != set(mandate.scopes)):
        raise SpotRiskDenied("portfolio risk mandate requires its exact policy and all member accounts")


def mandated_send_policy(db, tx, timestamp, before_seq):
    if tx.order_event is None or tx.order_event.kind != OrderEventKind.BEGIN_SEND:
        return None
    return _effective_mandate(db, tx, timestamp, before_seq)


def admitted_portfolio_risk(db, tx, before_seq):
    """Find the immutable admission by order identity, not a caller-chosen event key."""
    row = db.execute(
        "SELECT payload_json FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
        "AND seq<? AND json_extract(payload_json,'$.order_event.kind')='ADMIT' "
        "AND json_extract(payload_json,'$.order_event.order_id')=?",
        (*_scope(tx.scope), before_seq, tx.order_event.order_id),
    ).fetchone()
    if row is None:
        return None
    body = json.loads(row[0])
    if "portfolio_scope_revisions" not in body:
        return None
    return (SpotAdmissionRisk.from_body(body["spot_risk"]),
            tuple(scope for scope, _ in _read_portfolio_revisions(body["portfolio_scope_revisions"])))


def revalidate_reserved_order(db, tx, mandate, scope_inputs, before_seq):
    """Retain the historical mandated-send interpretation for journal replay."""
    prior = db.execute("SELECT json_extract(payload_json,'$.spot_risk') FROM ledger_transactions WHERE "
                       "(environment,venue_id,account_id,idempotency_key)=(?,?,?,?) AND seq<?",
                       (*_scope(tx.scope), "admit:" + tx.order_event.order_id, before_seq)).fetchone()
    proceeds = SpotAdmissionRisk.from_body(json.loads(prior[0])).minimum_quote_proceeds if prior and prior[0] else 0
    assess_reserved_order(tx, SpotAdmissionRisk(mandate.policy, proceeds), scope_inputs)


def assess_reserved_order(tx, risk, scope_inputs):
    """Reprice the reserved order exactly once as a potential independent fill.

    Reclassification is for risk arithmetic only. No actual lease or order hold is released.
    """
    order_id = tx.order_event.order_id
    balances, working = scope_inputs[tx.scope]
    attempt = next((row for row in working if row.order_id == order_id), None)
    if attempt is None or attempt.filled_quanta:
        raise SpotRiskInputsUnavailable("mandated transmission requires an unfilled reserved attempt")
    holdings = dict(balances)
    funding = []
    for account, amount in balances:
        if account.account_class == AccountClass.RESERVATION_HOLD and account.sub_key == order_id and amount:
            available = LedgerAccount(account.scale, AccountClass.ASSET_AVAILABLE)
            holdings.pop(account)
            holdings[available] = holdings.get(available, 0) + amount
            funding.append((available, amount))
    if not funding:
        raise SpotRiskInputsUnavailable("mandated transmission has no reserved funding")
    reserve = sum(amount for account, amount in funding if account.scale == attempt.terms.quote)
    inputs = dict(scope_inputs)
    inputs[tx.scope] = (tuple(holdings.items()), tuple(row for row in working if row.order_id != order_id))
    report = risk.assess_scopes(inputs, tx.scope, attempt.terms, attempt.requested_quanta, reserve,
                                funding=tuple(funding))
    if not report.allowed:
        raise SpotRiskDenied(report.reason)
    return report
