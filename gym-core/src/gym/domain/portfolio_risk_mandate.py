"""Bounded, declared risk policy for a fixed group of simulated accounts."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .accounting.double_entry_ledger import (
    PORTFOLIO_RISK_MANDATE,
    FinancialEnvironment,
    LedgerScope,
)
from .model import iso, parse_ts
from .risk_envelope import STRESS_SCENARIOS
from .spot_risk import SpotAdmissionRisk, SpotGrossRiskPolicy

MANDATE_EVENT = PORTFOLIO_RISK_MANDATE
MANDATE_PREFIX = "portfolio-risk:"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")


def scope_body(scope):
    return [scope.environment.value, scope.venue_id, scope.account_id]


@dataclass(frozen=True, slots=True)
class PortfolioRiskMandate:
    """Immutable policy revision with explicit membership and a short declared validity window.

    This is a local simulation guard, not authenticated prices, legal rights or funded authority.
    Renewals keep membership fixed; there is no silent removal or opt-out.
    """

    mandate_id: str
    scopes: tuple[LedgerScope, ...]
    policy: SpotGrossRiskPolicy
    valid_from: datetime
    expires_at: datetime
    marks_evidence_ref: str
    rights_evidence_ref: str
    supersedes: str | None = None

    def __post_init__(self):
        if (type(self.mandate_id) is not str or not _ID.fullmatch(self.mandate_id)
                or (self.supersedes is not None and (type(self.supersedes) is not str
                    or not _ID.fullmatch(self.supersedes) or self.supersedes == self.mandate_id))):
            raise ValueError("bounded distinct portfolio mandate identities required")
        if (type(self.scopes) is not tuple or not 1 <= len(self.scopes) <= 64
                or any(type(scope) is not LedgerScope or scope.environment not in (
                    FinancialEnvironment.PAPER, FinancialEnvironment.BACKTEST) or max(
                        len(scope.venue_id), len(scope.account_id)) > 128 for scope in self.scopes)
                or len({scope.environment for scope in self.scopes}) != 1
                or tuple(sorted(set(self.scopes), key=scope_body)) != self.scopes):
            raise ValueError("mandate requires ordered unique paper/backtest account membership")
        if (type(self.policy) is not SpotGrossRiskPolicy or len(self.policy.stresses) != len(STRESS_SCENARIOS)
                or {stress.name for stress in self.policy.stresses} != STRESS_SCENARIOS):
            raise ValueError("mandate requires exact spot risk and all stress scenarios")
        for name in ("valid_from", "expires_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.utcoffset() is None:
                raise ValueError("aware mandate validity times required")
            object.__setattr__(self, name, value.astimezone(UTC))
        if not timedelta(0) < self.expires_at - self.valid_from <= timedelta(days=1):
            raise ValueError("mandate validity must be positive and no longer than one day")
        if any(type(value) is not str or not value.strip() or len(value) > 256 or value.strip() != value
               for value in (self.marks_evidence_ref, self.rights_evidence_ref)):
            raise ValueError("bounded declared mark and rights references required")

    @property
    def key(self):
        return MANDATE_PREFIX + self.mandate_id

    @property
    def owner(self):
        return self.scopes[0]

    def body(self):
        return {"schema": "portfolio-risk-mandate/1", "mandate_id": self.mandate_id,
                "scopes": [scope_body(scope) for scope in self.scopes], "policy": self.policy.body(),
                "valid_from": iso(self.valid_from), "expires_at": iso(self.expires_at),
                "marks_evidence_ref": self.marks_evidence_ref, "rights_evidence_ref": self.rights_evidence_ref,
                "supersedes": self.supersedes}

    @classmethod
    def from_body(cls, body):
        try:
            policy = SpotAdmissionRisk.from_body({**body["policy"], "minimum_quote_proceeds": "0"}).policy
            result = cls(body["mandate_id"], tuple(LedgerScope(FinancialEnvironment(env), venue, account)
                        for env, venue, account in body["scopes"]), policy,
                         parse_ts(body["valid_from"]), parse_ts(body["expires_at"]), body["marks_evidence_ref"],
                         body["rights_evidence_ref"], body["supersedes"])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError("invalid portfolio risk mandate") from error
        if result.body() != body:
            raise ValueError("noncanonical portfolio risk mandate")
        return result
