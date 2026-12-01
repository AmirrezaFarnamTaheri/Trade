"""Effective-time and knowledge-time instrument contract identity."""

from dataclasses import dataclass
from datetime import datetime

from ..execution.feasibility import VenueInstrumentRules
from .quanta import AssetScaleSpec


@dataclass(frozen=True, slots=True)
class PublicSpotPolicy:
    fee_level: str
    fee_mode: str

    def __post_init__(self):
        if (type(self.fee_level) is not str or not 1 <= len(self.fee_level) <= 80
                or not self.fee_level.strip() or self.fee_level.strip() != self.fee_level):
            raise ValueError("public paper execution requires an explicit fee level")
        if self.fee_mode not in ("quote", "received"):
            raise ValueError("public paper execution requires an explicit quote or received fee convention")


@dataclass(frozen=True, slots=True)
class InstrumentRealityBundle:
    instrument_id: str
    account_tier: str
    market_status: str
    denomination_epoch: str
    base: AssetScaleSpec
    quote: AssetScaleSpec
    effective_from: datetime
    effective_to: datetime | None
    known_from: datetime
    source_ref: str
    execution_rules: VenueInstrumentRules | None = None
    public_spot_policy: PublicSpotPolicy | None = None

    def __post_init__(self):
        for value in (self.instrument_id, self.account_tier, self.denomination_epoch, self.source_ref):
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError("instrument reality requires a complete source identity")
        if self.market_status not in {"ACTIVE", "HALTED", "CLOSED", "UNKNOWN"}:
            raise ValueError("invalid instrument market status")
        if type(self.base) is not AssetScaleSpec or type(self.quote) is not AssetScaleSpec or self.base.asset == self.quote.asset:
            raise ValueError("instrument reality requires distinct declared asset scales")
        times = [self.effective_from, self.known_from]
        if self.effective_to is not None:
            times.append(self.effective_to)
        if any(not isinstance(value, datetime) or value.utcoffset() is None for value in times):
            raise ValueError("reality times must include timezone")
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("instrument validity interval must have positive length")
        rules = self.execution_rules
        if self.public_spot_policy is not None and (type(self.public_spot_policy) is not PublicSpotPolicy or rules is not None):
            raise ValueError("instrument reality can use pinned rules or a typed public paper model")
        if rules is not None:
            if (type(rules) is not VenueInstrumentRules or rules.instrument_id != self.instrument_id
                    or rules.venue_id != self.instrument_id.partition(":")[0]
                    or (rules.base_asset, rules.base_exponent) != (self.base.asset, self.base.atomic_exponent)
                    or (rules.quote_asset, rules.quote_exponent) != (self.quote.asset, self.quote.atomic_exponent)):
                raise ValueError("instrument execution rules disagree with their scoped reality")
