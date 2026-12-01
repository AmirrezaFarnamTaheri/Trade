"""Posting templates and signed dispositions for simulated account reconciliation."""

import json
import re
from dataclasses import dataclass
from hashlib import sha256

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..market_models import fields, instant
from .double_entry_ledger import AccountClass, AccountingInvariantError, transfer

EXTERNAL_ACCOUNT_CHANGE = "EXTERNAL_ACCOUNT_CHANGE"
RECONCILIATION_RESOLUTION = "RECONCILIATION_RESOLUTION"
RECONCILE_PREFIX = "reconcile:"
RESOLUTION_PREFIX = "resolve:"
RESOLUTION_SCHEMA = "simulated-reconciliation/1"


@dataclass(frozen=True, slots=True)
class ReconciliationResolution:
    observation_id: str
    evidence_sha256: str
    source_tx_sha256: str
    disposition: str
    decided_at: str
    reason: str

    def __post_init__(self):
        reconciliation_key(self.observation_id)
        if any(type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value)
               for value in (self.evidence_sha256, self.source_tx_sha256)):
            raise ValueError("reconciliation requires canonical evidence and source transaction digests")
        if self.disposition not in ("EXTERNAL_FLOW", "WRITE_OFF", "HOLD_RELEASE"):
            raise ValueError("unknown reconciliation disposition")
        instant(self.decided_at)
        if type(self.reason) is not str or not 0 < len(self.reason) <= 512 or not self.reason.strip():
            raise ValueError("reconciliation requires a bounded reason")

    def body(self, scope):
        return {"schema": RESOLUTION_SCHEMA, "scope": [scope.environment.value, scope.venue_id, scope.account_id],
                "observation_id": self.observation_id, "evidence_sha256": self.evidence_sha256,
                "source_tx_sha256": self.source_tx_sha256, "disposition": self.disposition,
                "decided_at": self.decided_at, "reason": self.reason}

    def signing_bytes(self, scope):
        return json.dumps(self.body(scope), ensure_ascii=True, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii")


def verify_reconciliation_envelope(scope, envelope, trusted_public_key=None):
    fields(envelope, "resolution public_key signature")
    body, key, signature = (envelope[name] for name in ("resolution", "public_key", "signature"))
    fields(body, "schema scope observation_id evidence_sha256 source_tx_sha256 disposition decided_at reason")
    resolution = ReconciliationResolution(**{name: value for name, value in body.items() if name not in ("schema", "scope")})
    if resolution.body(scope) != body:
        raise ValueError("signed reconciliation scope or schema mismatch")
    if (type(key) is not str or not re.fullmatch(r"[0-9a-f]{64}", key)
            or type(signature) is not str or not re.fullmatch(r"[0-9a-f]{128}", signature)):
        raise ValueError("reconciliation requires an Ed25519 public key and signature in lowercase hex")
    public_key = bytes.fromhex(key)
    if trusted_public_key is not None and public_key != trusted_public_key:
        raise ValueError("reconciliation signer differs from the trusted operator key")
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(bytes.fromhex(signature), resolution.signing_bytes(scope))
    except InvalidSignature as error:
        raise ValueError("invalid reconciliation signature") from error
    return resolution


def reconciliation_key(observation_id):
    if not isinstance(observation_id, str) or not 0 < len(observation_id) <= 256:
        raise ValueError("bounded observation identity required for reconciliation")
    return RECONCILE_PREFIX + sha256(observation_id.encode("utf-8")).hexdigest()


def external_account_postings(observation_id, scale, delta, reserve):
    if type(delta) is not int or type(reserve) is not int or reserve < 0 or not (delta or reserve):
        raise ValueError("need a nonzero observed delta or a positive reconciliation hold")
    key = reconciliation_key(observation_id)
    rows = ()
    if delta > 0:
        rows += transfer(scale, delta, AccountClass.SUSPENSE_UNRECONCILED, AccountClass.ASSET_AVAILABLE,
                         source_key=key)
    elif delta < 0:
        rows += transfer(scale, -delta, AccountClass.ASSET_AVAILABLE, AccountClass.SUSPENSE_UNRECONCILED,
                         destination_key=key)
    if reserve:
        rows += transfer(scale, reserve, AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                         destination_key=key)
    return rows


def reconciliation_resolution_postings(resolution, scale, delta, reserve):
    key = reconciliation_key(resolution.observation_id)
    disposition = resolution.disposition
    if disposition == "HOLD_RELEASE" and (delta or not reserve):
        raise AccountingInvariantError("hold release requires a hold without a balance delta")
    if disposition == "EXTERNAL_FLOW" and not delta:
        raise AccountingInvariantError("external flow requires an observed balance delta")
    if disposition == "WRITE_OFF" and delta >= 0:
        raise AccountingInvariantError("write-off requires an observed debit")
    rows = ()
    if delta > 0:
        rows += transfer(scale, delta, AccountClass.EQUITY_EXTERNAL_FLOW, AccountClass.SUSPENSE_UNRECONCILED,
                         destination_key=key)
    elif delta < 0:
        destination = AccountClass.EXPENSE_WRITEOFF if disposition == "WRITE_OFF" else AccountClass.EQUITY_EXTERNAL_FLOW
        rows += transfer(scale, -delta, AccountClass.SUSPENSE_UNRECONCILED, destination, source_key=key)
    if reserve:
        rows += transfer(scale, reserve, AccountClass.RESERVATION_HOLD, AccountClass.ASSET_AVAILABLE, source_key=key)
    return rows


def validate_external_account_change(transaction, observation_id):
    if transaction.event_kind != EXTERNAL_ACCOUNT_CHANGE:
        if any(post.account.sub_key.startswith(RECONCILE_PREFIX) for post in transaction.postings):
            raise AccountingInvariantError("reconciliation accounts require their authorized posting template")
        return
    if (observation_id is None or transaction.idempotency_key != reconciliation_key(observation_id)
            or transaction.lot_events or transaction.order_event or transaction.lease_event):
        raise AccountingInvariantError("external account change must be scoped to its observation")
    scales = {post.account.scale for post in transaction.postings}
    if len(scales) != 1:
        raise AccountingInvariantError("external account change requires one asset denomination")
    delta = -sum(row.delta_quanta for row in transaction.postings
                 if row.account.account_class == AccountClass.SUSPENSE_UNRECONCILED)
    reserve = sum(row.delta_quanta for row in transaction.postings
                  if row.account.account_class == AccountClass.RESERVATION_HOLD)
    try:
        expected = external_account_postings(observation_id, next(iter(scales)), delta, reserve)
    except ValueError as error:
        raise AccountingInvariantError(str(error)) from error
    if transaction.postings != expected:
        raise AccountingInvariantError("external account change has inconsistent suspense or hold postings")
