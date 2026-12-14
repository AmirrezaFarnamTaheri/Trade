"""Verified source evidence and resolution lookups for the simulated journal."""

from dataclasses import dataclass

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
)
from ...domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
    RESOLUTION_PREFIX,
    reconciliation_key,
    reconciliation_resolution_postings,
    validate_external_account_change,
    verify_reconciliation_envelope,
)
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.market_models import instant
from ...domain.model import parse_observation_time, parse_ts

_SOURCE_JOINS = """
    JOIN observed_venue_events o ON (o.environment,o.venue_id,o.account_id,o.obs_event_id,o.payload_sha256)=
        (b.environment,b.venue_id,b.account_id,b.obs_event_id,b.payload_sha256)
    JOIN ledger_transactions s ON (s.environment,s.venue_id,s.account_id,s.idempotency_key)=
        (o.environment,o.venue_id,o.account_id,o.idempotency_key) AND s.event_kind='EXTERNAL_ACCOUNT_CHANGE'
"""
_UNRESOLVED = """
    WHERE (b.environment,b.venue_id,b.account_id)=(?,?,?) AND (
        b.reason_code!='EXTERNAL_ACCOUNT_CHANGE' OR NOT EXISTS (
            SELECT 1 FROM observed_venue_events o
            JOIN ledger_transactions s ON (s.environment,s.venue_id,s.account_id,s.idempotency_key)=
                (o.environment,o.venue_id,o.account_id,o.idempotency_key) AND s.event_kind='EXTERNAL_ACCOUNT_CHANGE'
            JOIN ledger_transactions r ON (r.environment,r.venue_id,r.account_id,r.idempotency_key)=
                (s.environment,s.venue_id,s.account_id,'resolve:' || s.idempotency_key)
                AND r.event_kind='RECONCILIATION_RESOLUTION' AND r.command_class='RECONCILIATION_RESOLUTION' AND r.seq>s.seq
                AND json_extract(r.payload_json,'$.reconciliation_resolution.resolution.evidence_sha256')=b.payload_sha256
            WHERE (o.environment,o.venue_id,o.account_id,o.obs_event_id,o.payload_sha256)=
                (b.environment,b.venue_id,b.account_id,b.obs_event_id,b.payload_sha256)
        )
    )
"""


def has_open_break(db, scope):
    return db.execute("SELECT 1 FROM reconciliation_breaks b " + _UNRESOLVED + " LIMIT 1", scope).fetchone() is not None


@dataclass(frozen=True, slots=True)
class PendingReconciliation:
    reason_code: str
    observation_id: str | None
    evidence_sha256: str
    detected_at: str
    source_tx_sha256: str | None


def pending_reconciliations(db, scope):
    rows = db.execute(
        "SELECT b.reason_code,b.obs_event_id,b.payload_sha256,b.detected_at,"
        "(SELECT s.tx_sha256 FROM observed_venue_events o JOIN ledger_transactions s "
        "ON (s.environment,s.venue_id,s.account_id,s.idempotency_key)="
        "(o.environment,o.venue_id,o.account_id,o.idempotency_key) AND s.event_kind='EXTERNAL_ACCOUNT_CHANGE' "
        "WHERE (o.environment,o.venue_id,o.account_id,o.obs_event_id,o.payload_sha256)="
        "(b.environment,b.venue_id,b.account_id,b.obs_event_id,b.payload_sha256) "
        "AND b.reason_code='EXTERNAL_ACCOUNT_CHANGE') FROM reconciliation_breaks b " + _UNRESOLVED + " ORDER BY b.seq",
        scope,
    )
    return tuple(PendingReconciliation(*row) for row in rows)


def resolution_key(observation_id):
    return RESOLUTION_PREFIX + reconciliation_key(observation_id)


def resolution_transaction(db, scope, scope_key, envelope, timestamp, *, before_seq=None, trusted_key=None):
    try:
        resolution = verify_reconciliation_envelope(scope, envelope, trusted_key)
    except OverflowError as error:
        raise ValueError("signed reconciliation decision time is outside the UTC range") from error
    source = db.execute(
        "SELECT s.seq,s.tx_sha256,b.detected_at,s.ts_committed,o.ts_recv FROM reconciliation_breaks b " + _SOURCE_JOINS +
        "WHERE (b.environment,b.venue_id,b.account_id,b.obs_event_id,b.payload_sha256,b.reason_code)=(?,?,?,?,?,?) "
        "AND s.idempotency_key=?",
        (*scope_key, resolution.observation_id, resolution.evidence_sha256, EXTERNAL_ACCOUNT_CHANGE,
         reconciliation_key(resolution.observation_id)),
    ).fetchone()
    if source is None or source[1] != resolution.source_tx_sha256 or (before_seq is not None and source[0] >= before_seq):
        raise ValueError("reconciliation must bind an earlier posted break and its exact evidence")
    key = resolution_key(resolution.observation_id)
    _check_resolution_clocks(db, scope_key, key, resolution, source[2], timestamp, before_seq,
                             source_at=source[3], received_at=source[4])
    scale, delta, reserve = _source_amounts(db, source[0])
    postings = reconciliation_resolution_postings(resolution, scale, delta, reserve)
    return AccountingTransaction(scope, key, RECONCILIATION_RESOLUTION, postings)


def _check_resolution_clocks(db, scope, key, resolution, detected_at, timestamp, before_seq, *, source_at, received_at):
    new_resolution = False
    if before_seq is None:
        installed = db.execute(
            "SELECT seq FROM ledger_transactions WHERE (environment,venue_id,account_id,idempotency_key)=(?,?,?,?)",
            (*scope, key),
        ).fetchone()
        new_resolution = installed is None
        before_seq = installed[0] if installed else 2**63 - 1
    # Do not reinterpret already committed v1 evidence on replay or retry.
    # New dispositions may only use evidence available when they were decided.
    lower = parse_ts(detected_at)
    if new_resolution:
        lower = max(lower, parse_ts(source_at), parse_ts(received_at))
        decided_at = parse_observation_time(resolution.decided_at)
    else:
        decided_at = instant(resolution.decided_at)
    if not lower <= decided_at <= parse_ts(timestamp):
        raise ValueError("signed reconciliation decision falls outside the break and commit clocks or precedes source evidence")
    through, = db.execute(
        "SELECT max(ts_committed) FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) AND seq<?",
        (*scope, before_seq),
    ).fetchone()
    if through is not None and timestamp < through:
        raise ValueError("reconciliation commit precedes the known account clock")


def _source_amounts(db, seq):
    rows = list(db.execute(
        "SELECT p.asset,s.atomic_exponent,p.account_class,p.delta_quanta FROM ledger_postings p "
        "JOIN asset_scales s ON s.asset=p.asset WHERE p.tx_seq=? ORDER BY p.idx", (seq,),
    ))
    scales = {AssetScaleSpec(asset, exponent) for asset, exponent, _, _ in rows}
    if len(scales) != 1:
        raise AccountingInvariantError("reconciliation source must have one asset denomination")
    delta = -sum(int(quanta) for _, _, cls, quanta in rows if cls == AccountClass.SUSPENSE_UNRECONCILED.value)
    reserve = sum(int(quanta) for _, _, cls, quanta in rows if cls == AccountClass.RESERVATION_HOLD.value)
    return scales.pop(), delta, reserve


def validate_reconciliation_postings(tx, balances, observation_id):
    if tx.event_kind != RECONCILIATION_RESOLUTION:
        validate_external_account_change(tx, observation_id)
        return
    for posting in tx.postings:
        account = posting.account
        if account.account_class in (AccountClass.SUSPENSE_UNRECONCILED, AccountClass.RESERVATION_HOLD):
            if balances.get(account, 0) != -posting.delta_quanta:
                raise AccountingInvariantError(f"reconciliation source balance changed for {account.account_class.value}")
