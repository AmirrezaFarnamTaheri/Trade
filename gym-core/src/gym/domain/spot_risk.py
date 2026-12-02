"""Scoped gross allocation and quote-cash risk for single-quote spot simulations."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from .accounting.double_entry_ledger import AccountClass
from .accounting.order_attempt import OrderAttempt, OrderLifecycle, SpotOrderTerms
from .risk_envelope import (
    LinearForm,
    RiskLimit,
    StressScenario,
    _exact,
    verify_risk_envelope,
)

_CASH = "quote_cash"
_RESIDUAL = "excluded_quote_cash"
_OWNED_SPOT = {
    AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD, AccountClass.CLEARING_UNSETTLED,
    AccountClass.ASSET_IN_TRANSIT,
}
_NON_SPOT = {
    AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST, AccountClass.LIABILITY_DEFICIT,
    AccountClass.SUSPENSE_UNRECONCILED,
}


class SpotRiskInputsUnavailable(ValueError):
    """The account could not be priced under the single-quote spot contract."""


class SpotRiskDenied(ValueError):
    """An assessed spot proposal would worsen a breach or create a new one."""


@dataclass(frozen=True, slots=True)
class SpotGrossRiskPolicy:
    quote_asset: str
    marks: Mapping[str, Fraction]
    max_gross_weight: Fraction
    stresses: tuple[StressScenario, ...]

    def __post_init__(self):
        object.__setattr__(self, "marks", _exact(self.marks))
        if (not self.quote_asset or self.quote_asset in self.marks or any(mark <= 0 for mark in self.marks.values())
                or type(self.max_gross_weight) not in (Fraction, int) or not 0 <= self.max_gross_weight <= 1
                or type(self.stresses) is not tuple or any(
                    multiplier < 0 for stress in self.stresses for multiplier in stress.multipliers.values()
                )):
            raise ValueError("single-quote spot risk requires positive marks and a gross weight from zero to one")

    def asset_key(self, asset):
        return _CASH if asset == self.quote_asset else "holding:" + asset

    def body(self):
        return {
            "schema": "gross-spot-risk/1",
            "quote_asset": self.quote_asset,
            "marks": {asset: str(mark) for asset, mark in self.marks.items()},
            "max_gross_weight": str(self.max_gross_weight),
            "stresses": {stress.name: {key: str(value) for key, value in stress.multipliers.items()}
                         for stress in self.stresses},
        }

    def mark(self, asset):
        if asset == self.quote_asset:
            return Fraction(1)
        try:
            return self.marks[asset]
        except KeyError:
            raise SpotRiskInputsUnavailable(f"missing {self.quote_asset} risk mark for {asset}") from None

    def _check_terms(self, terms):
        if terms.quote.asset != self.quote_asset:
            raise SpotRiskInputsUnavailable("order quote asset differs from the scoped risk policy")

    def _state(self, balances):
        state = defaultdict(Fraction)
        holds = defaultdict(dict)
        for account, quanta in balances:
            if not quanta:
                continue
            if account.account_class in _NON_SPOT:
                raise SpotRiskInputsUnavailable("liability or suspense requires a wider risk policy")
            if account.account_class not in _OWNED_SPOT:
                continue
            scale = account.scale
            value = Fraction(scale.amount(quanta)) * self.mark(scale.asset)
            if scale.asset == self.quote_asset and account.account_class in (
                AccountClass.CLEARING_UNSETTLED, AccountClass.ASSET_IN_TRANSIT,
            ):
                # Assets in transit remain part of marked wealth. They cannot fund a fill.
                state[_RESIDUAL] += value
            else:
                state[self.asset_key(scale.asset)] += value
            if account.account_class == AccountClass.RESERVATION_HOLD:
                holds[account.sub_key][scale] = quanta
        return state, holds

    def _effect(self, terms, quantity, quote_reserve, net_received):
        self._check_terms(terms)
        marked_base = Fraction(terms.base.amount(quantity)) * self.mark(terms.base.asset)
        if terms.side == "BUY":
            # Additional nonquote fee debits would lower gross spot weight.
            spent = Fraction(terms.quote.amount(quote_reserve))
            return {self.asset_key(terms.base.asset): marked_base, _CASH: -spent}
        # Only credit the minimum funded receipts. Base fees would further reduce gross weight.
        return {self.asset_key(terms.base.asset): -marked_base,
                _CASH: Fraction(terms.quote.amount(net_received))}

    def assess(self, balances, working: tuple[OrderAttempt, ...], terms: SpotOrderTerms, quantity: int,
               quote_reserve: int, minimum_quote_proceeds: int):
        state, holds = self._state(balances)
        # Each buy may fill independently at its largest remaining marked receipt and debit.
        # A sell reduces gross allocation without drawing quote cash, so its worst corner is no fill.
        outstanding = []
        for attempt in working:
            if attempt.lifecycle == OrderLifecycle.CLOSED:
                continue
            order = attempt.terms
            self._check_terms(order)
            remaining = attempt.requested_quanta - attempt.filled_quanta
            if remaining and order.side == "BUY":
                reserved = holds[attempt.order_id].get(order.quote, 0)
                outstanding.append(self._effect(order, remaining, reserved, 0))
        proposed = self._effect(terms, quantity, quote_reserve, minimum_quote_proceeds)
        risky = {self.asset_key(asset): 1 for asset in self.marks}
        limits = (
            RiskLimit("gross_spot_weight", LinearForm(risky), self.max_gross_weight,
                      LinearForm({**risky, _CASH: 1, _RESIDUAL: 1})),
            RiskLimit("quote_cash_depletion", LinearForm({_CASH: -1}), 0, custody=True),
        )
        return verify_risk_envelope(state, outstanding, (proposed,), limits, self.stresses, disposition=terms.side)


@dataclass(frozen=True, slots=True)
class SpotAdmissionRisk:
    policy: SpotGrossRiskPolicy
    minimum_quote_proceeds: int

    def __post_init__(self):
        if (type(self.policy) is not SpotGrossRiskPolicy or type(self.minimum_quote_proceeds) is not int
                or self.minimum_quote_proceeds < 0):
            raise ValueError("typed spot risk policy and nonnegative minimum quote proceeds required")

    def assess(self, balances, working, terms, quantity, quote_reserve):
        if terms.side == "BUY" and self.minimum_quote_proceeds:
            raise ValueError("buy cannot credit projected quote proceeds")
        return self.policy.assess(balances, working, terms, quantity, quote_reserve, self.minimum_quote_proceeds)

    def body(self):
        return {**self.policy.body(), "minimum_quote_proceeds": str(self.minimum_quote_proceeds)}

    @classmethod
    def from_body(cls, body):
        policy = SpotGrossRiskPolicy(
            body["quote_asset"], {asset: Fraction(price) for asset, price in body["marks"].items()},
            Fraction(body["max_gross_weight"]),
            tuple(StressScenario(name, {key: Fraction(value) for key, value in multipliers.items()})
                  for name, multipliers in sorted(body["stresses"].items())),
        )
        result = cls(policy, int(body["minimum_quote_proceeds"]))
        if result.body() != body:
            raise ValueError("noncanonical spot admission risk")
        return result


def illustrative_spot_stresses(marks, quote_asset):
    """Deterministic reference shocks. External funding and borrowing are absent in this scope."""
    risky = {"holding:" + asset: Fraction(1, 2) for asset in marks}
    thinner = {key: Fraction(3, 4) for key in risky}
    depegged = Fraction(4, 5) if quote_asset == "USDT" else Fraction(1)
    gold = {"holding:" + asset: Fraction(3, 4) for asset in marks if asset in {"PAXG", "XAUT", "GOLD"}}
    return (
        StressScenario("CRASH_GAP", risky or {_CASH: 1}),
        StressScenario("BOOK_VANISH", thinner or {_CASH: 1}),
        StressScenario("STABLECOIN_DEPEG", {_CASH: depegged, _RESIDUAL: depegged}),
        StressScenario("GOLD_DEPEG", gold or {_CASH: 1}),
        StressScenario("WITHDRAWAL_FREEZE", {"withdrawal_quote_cash": 0}),
        StressScenario("FUNDING_SPIKE", {"funding_cost": 3}),
        StressScenario("BORROW_SPIKE", {"borrow_cost": 3}),
    )
