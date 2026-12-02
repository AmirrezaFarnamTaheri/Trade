"""Durable daily counters for the simulated owner-policy shadow account."""

from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from zoneinfo import ZoneInfo

_ZERO = Decimal(0)


def policy_rollover_tz(policy):
    name = policy.get("rollover_tz", "UTC")
    if name not in ("UTC", "Asia/Tehran"):
        raise ValueError("owner policy rollover_tz must be UTC or Asia/Tehran")
    return name


@dataclass(frozen=True, slots=True)
class ShadowOperations:
    day: str
    rollover_tz: str
    admitted_orders_today: int = 0
    admitted_notional_today: Decimal = _ZERO
    fill_events_today: int = 0
    filled_notional_today: Decimal = _ZERO
    cancelled_orders_today: int = 0
    venue_rejected_orders_today: int = 0
    locally_denied_orders_today: int = 0

    @classmethod
    def restore(cls, previous, policy, at):
        if at.utcoffset() is None:
            raise ValueError("shadow operation time must include a timezone")
        zone = policy_rollover_tz(policy)
        day = at.astimezone(ZoneInfo(zone)).date().isoformat()
        state = previous.get("operations")
        if not state:
            return cls(day, zone)
        if state["rollover_tz"] != zone or state["day"] > day:
            raise ValueError("shadow operation clock or timezone moved backwards")
        if state["day"] != day:
            return cls(day, zone)
        return cls(**{
            **state,
            "admitted_notional_today": Decimal(state["admitted_notional_today"]),
            "filled_notional_today": Decimal(state["filled_notional_today"]),
        })

    def admitted_and_filled(self, plan, fills):
        # This shadow adapter simulates immediate full fills. There is no venue
        # reject or cancel event here. The two counts reflect distinct events.
        return replace(
            self,
            admitted_orders_today=self.admitted_orders_today + len(plan.intents),
            admitted_notional_today=self.admitted_notional_today + sum(i.notional_quote for i in plan.intents),
            fill_events_today=self.fill_events_today + len(fills),
            filled_notional_today=self.filled_notional_today + sum(f.notional_quote for f in fills),
            locally_denied_orders_today=self.locally_denied_orders_today + len(plan.skipped),
        )

    def receipt(self):
        return asdict(self)
