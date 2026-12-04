"""One-venue paper pilot: required risk at admission, idempotent retry and the reconciled statement (B4/B5).

The pilot is deliberately thin. It composes the existing simulated OMS, cash/units reservations and the
statement builder, and it fails closed on the two things an unqualified paper route must never do:
create new exposure without a spot risk policy, or report a NAV whose marks or fees are unknown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ...adapters.persistence.financial_store import FinancialStore
from ...domain.accounting.double_entry_ledger import LedgerScope
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.spot_risk import SpotGrossRiskPolicy
from .portfolio_statement import (
    MarkObservation,
    PortfolioStatement,
    build_statement,
    holdings_from_balances,
)
from .workflow_oms import WorkflowOMS

SPOT_RISK_REQUIRED = "SPOT_RISK_POLICY_REQUIRED_FOR_EXPOSURE_INCREASE"


@dataclass(frozen=True, slots=True)
class PilotOrder:
    order_id: str
    frame_id: str
    side: str
    instrument_id: str


def is_exposure_increasing(side: str) -> bool:
    """A spot BUY adds inventory and spends cash; a SELL reduces an existing holding."""
    if side not in ("BUY", "SELL"):
        raise ValueError("side must be BUY or SELL")
    return side == "BUY"


def require_new_exposure_risk(side: str, risk_policy: SpotGrossRiskPolicy | None) -> None:
    """Fail closed when a new exposure would be admitted without a gross spot risk policy."""
    if is_exposure_increasing(side) and risk_policy is None:
        raise ValueError(SPOT_RISK_REQUIRED)


class PaperPilot:
    """A single-venue spot account with an enforced admission contract and a reconciled statement."""

    def __init__(self, store: FinancialStore, scope: LedgerScope, *, require_risk: bool = True) -> None:
        self.store = store
        self.scope = scope
        self.require_risk = require_risk
        self.oms = WorkflowOMS(store, scope)

    def holdings(self) -> dict:
        snapshot = FinancialStore.scope_snapshot(self.store.path, self.scope)
        return holdings_from_balances(snapshot.balances)

    def statement(
        self,
        *,
        as_of: datetime,
        marks: dict[str, MarkObservation],
        posted_fees_quote: Decimal = Decimal(0),
        journal_nav_quote: Decimal | None = None,
        max_mark_age_seconds: int = 3_600,
        liquidation_fee_bps: Decimal = Decimal(0),
        liquidation_fee_quote: Decimal = Decimal(0),
        quote_asset: str = "USDT",
    ) -> PortfolioStatement:
        return build_statement(
            as_of=as_of,
            holdings=self.holdings(),
            marks=marks,
            posted_fees_quote=posted_fees_quote,
            journal_nav_quote=journal_nav_quote,
            max_mark_age_seconds=max_mark_age_seconds,
            liquidation_fee_bps=liquidation_fee_bps,
            liquidation_fee_quote=liquidation_fee_quote,
            quote_asset=quote_asset,
        )

    def admit_spot(
        self,
        *,
        order_id: str,
        frame_id: str,
        expected_seq: int,
        terms,
        envelope,
        scales: dict[str, AssetScaleSpec],
        at: datetime,
        risk_policy: SpotGrossRiskPolicy | None = None,
        **kwargs,
    ):
        """Admit one spot order, refusing a new exposure without a declared risk policy."""
        if self.require_risk:
            require_new_exposure_risk(envelope.side, risk_policy)
        # The financial journal checks the full admission payload on a repeated order ID.
        return self.oms.admit(
            order_id,
            frame_id,
            expected_seq,
            terms,
            envelope,
            scales,
            at=at,
            risk_policy=risk_policy,
            **kwargs,
        )

    def order_status(self, order_id: str) -> str | None:
        """The committed disposition of an intended order, so a retry resumes rather than repeats."""
        existing = self.store.attempt(self.scope, order_id)
        return None if existing is None else repr(existing)
