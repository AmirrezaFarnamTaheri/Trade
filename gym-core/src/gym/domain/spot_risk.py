"""Exact gross spot allocation with denomination-specific custody constraints."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from .accounting.capital import LEASE_PREFIX
from .accounting.double_entry_ledger import AccountClass, LedgerAccount, LedgerScope
from .accounting.order_attempt import OrderAttempt, OrderLifecycle, SpotOrderTerms
from .instruments.lot_math import floor_fraction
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
    """The account could not be priced under the declared spot contract."""


class SpotRiskDenied(ValueError):
    """An assessed spot proposal would worsen a breach or create a new one."""


@dataclass(frozen=True, slots=True)
class SpotGrossRiskPolicy:
    quote_asset: str
    marks: Mapping[str, Fraction]
    max_gross_weight: Fraction
    stresses: tuple[StressScenario, ...]
    cash_marks: Mapping[str, Fraction] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "marks", _exact(self.marks))
        object.__setattr__(self, "cash_marks", _exact(self.cash_marks))
        if (not self.quote_asset or self.quote_asset in self.marks or self.quote_asset in self.cash_marks
                or self.marks.keys() & self.cash_marks.keys()
                or any(mark <= 0 for mark in (*self.marks.values(), *self.cash_marks.values()))
                or type(self.max_gross_weight) not in (Fraction, int) or not 0 <= self.max_gross_weight <= 1
                or type(self.stresses) is not tuple or any(
                    multiplier < 0 for stress in self.stresses for multiplier in stress.multipliers.values()
                )):
            raise ValueError("spot risk requires distinct cash and holding assets, positive marks and a gross weight from zero to one")

    @property
    def cash_assets(self):
        return (self.quote_asset, *sorted(self.cash_marks))

    def cash_key(self, asset, *, excluded=False):
        key = _RESIDUAL if excluded else _CASH
        return key if asset == self.quote_asset else key + ":" + asset

    def asset_key(self, asset):
        return self.cash_key(asset) if asset in self.cash_assets else "holding:" + asset

    def body(self):
        return {
            "schema": "gross-spot-risk/2" if self.cash_marks else "gross-spot-risk/1",
            "quote_asset": self.quote_asset,
            "marks": {asset: str(mark) for asset, mark in self.marks.items()},
            **({"cash_marks": {asset: str(mark) for asset, mark in self.cash_marks.items()}} if self.cash_marks else {}),
            "max_gross_weight": str(self.max_gross_weight),
            "stresses": {stress.name: {key: str(value) for key, value in stress.multipliers.items()}
                         for stress in self.stresses},
        }

    def validate_stress_coordinates(self):
        """Reject unknown shocks on new requests; historical replay keeps its original semantics."""
        allowed = {self.asset_key(asset) for asset in self.marks} | self.cash_equity_terms().keys()
        # These named shocks are explicit non-applicable placeholders for this unleveraged spot model.
        inactive = {"WITHDRAWAL_FREEZE": "withdrawal_quote_cash", "FUNDING_SPIKE": "funding_cost",
                    "BORROW_SPIKE": "borrow_cost"}
        for stress in self.stresses:
            if any(key.startswith("scope:") for key in stress.multipliers):
                raise ValueError("spot risk stress cannot name internal scope coordinates")
            if stress.multipliers.keys() - allowed - {inactive.get(stress.name)}:
                raise ValueError("spot risk stress names an unsupported coordinate")

    def mark(self, asset):
        if asset == self.quote_asset:
            return Fraction(1)
        if asset in self.cash_marks:
            return self.cash_marks[asset]
        try:
            return self.marks[asset]
        except KeyError:
            raise SpotRiskInputsUnavailable(f"missing {self.quote_asset} risk mark for {asset}") from None

    def _check_terms(self, terms):
        if terms.quote.asset not in self.cash_assets:
            raise SpotRiskInputsUnavailable("order quote asset differs from the scoped risk policy")
        if self.cash_marks and terms.base.asset in self.cash_assets:
            raise SpotRiskInputsUnavailable("cash conversion requires the separate canonical FX contract")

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
            if scale.asset in self.cash_assets and account.account_class in (
                AccountClass.CLEARING_UNSETTLED, AccountClass.ASSET_IN_TRANSIT,
            ):
                # Assets in transit remain part of marked wealth. They cannot fund a fill.
                state[self.cash_key(scale.asset, excluded=True)] += value
            else:
                state[self.asset_key(scale.asset)] += value
            if account.account_class == AccountClass.RESERVATION_HOLD:
                holds[account.sub_key][scale] = quanta
        return state, holds

    def _effect(self, terms, quantity, quote_reserve, net_received):
        self._check_terms(terms)
        marked_base = Fraction(terms.base.amount(quantity)) * self.mark(terms.base.asset)
        quote_mark = self.mark(terms.quote.asset)
        cash_key = self.cash_key(terms.quote.asset)
        if terms.side == "BUY":
            # Additional nonquote fee debits would lower gross spot weight.
            spent = Fraction(terms.quote.amount(quote_reserve)) * quote_mark
            return {self.asset_key(terms.base.asset): marked_base, cash_key: -spent}
        # Only credit the minimum funded receipts. Base fees would further reduce gross weight.
        return {self.asset_key(terms.base.asset): -marked_base,
                cash_key: Fraction(terms.quote.amount(net_received)) * quote_mark}

    def _working_buys(self, working, holds):
        # Each buy may fill independently at its largest remaining marked receipt and debit.
        # A sell reduces gross allocation without drawing quote cash, so its worst corner is no fill.
        outstanding = []
        for attempt in working:
            if attempt.lifecycle == OrderLifecycle.CLOSED:
                continue
            order = attempt.terms
            self._check_terms(order)
            if self.cash_marks and any(scale.asset in self.cash_assets and scale != order.quote and amount
                                       for scale, amount in holds[attempt.order_id].items()):
                raise SpotRiskInputsUnavailable("mixed-quote risk requires priced base/quote fees; third-currency hold unsupported")
            remaining = attempt.requested_quanta - attempt.filled_quanta
            if remaining and order.side == "BUY":
                reserved = holds[attempt.order_id].get(order.quote, 0)
                outstanding.append(self._effect(order, remaining, reserved, 0))
        return outstanding

    def assess(self, balances, working: tuple[OrderAttempt, ...], terms: SpotOrderTerms, quantity: int,
               quote_reserve: int, minimum_quote_proceeds: int, *, funding=()):
        if self.cash_marks:
            _validate_scoped_proposal(terms, quantity, quote_reserve, minimum_quote_proceeds)
            self._check_terms(terms)
            _validate_scoped_scales({terms.base.asset: terms.base, terms.quote.asset: terms.quote}, balances, working)
            state, outstanding = self._scoped_state(balances, working)
            _apply_proposal_funding(self, state, balances, working, terms, quantity, quote_reserve, funding)
            risky = {self.asset_key(asset): 1 for asset in self.marks}
            equity = {**risky, **self.cash_equity_terms()}
            limits = (RiskLimit("gross_spot_weight", LinearForm(risky), self.max_gross_weight, LinearForm(equity)),
                      *self.cash_limits())
            proposed = self._scoped_proposal(terms, quantity, quote_reserve, minimum_quote_proceeds)
            return verify_risk_envelope(state, outstanding, (proposed,), limits, self.stresses, disposition=terms.side)
        # Preserve the /1 single-account projection for historical replay.
        state, holds = self._state(balances)
        outstanding = self._working_buys(working, holds)
        proposed = self._effect(terms, quantity, quote_reserve, minimum_quote_proceeds)
        risky = {self.asset_key(asset): 1 for asset in self.marks}
        limits = (
            RiskLimit("gross_spot_weight", LinearForm(risky), self.max_gross_weight,
                      LinearForm({**risky, _CASH: 1, _RESIDUAL: 1})),
            RiskLimit("quote_cash_depletion", LinearForm({_CASH: -1}), 0, custody=True),
        )
        return verify_risk_envelope(state, outstanding, (proposed,), limits, self.stresses, disposition=terms.side)

    def cash_equity_terms(self, prefix=None):
        return _scoped_effect({self.cash_key(asset, excluded=excluded): 1
                               for asset in self.cash_assets for excluded in (False, True)}, prefix)

    def cash_limits(self, prefix=None):
        for asset in self.cash_assets:
            key = self.cash_key(asset)
            label = "quote_cash_depletion" + (":" + prefix if prefix else "")
            if asset != self.quote_asset:
                label += ":" + asset
            yield RiskLimit(label, LinearForm(_scoped_effect({key: -1}, prefix)), 0, custody=True)

    def _scoped_proposal(self, terms, quantity, quote_reserve, minimum_quote_proceeds):
        proposed = self._effect(terms, quantity, quote_reserve, minimum_quote_proceeds)
        if terms.proceeds_on_settlement:
            proposed[self.cash_key(terms.quote.asset, excluded=True)] = proposed.pop(self.cash_key(terms.quote.asset))
        return proposed

    def assess_scopes(self, scopes, proposal_scope, terms, quantity, quote_reserve, minimum_quote_proceeds, *,
                      funding=()):
        """Aggregate gross spot exposure without making other accounts' cash spendable.

        Only caller-selected scopes in one simulation environment are covered.
        Pending buys are independent fills; unrelated holds remain encumbered.
        A typed reservation source may be supplied by the atomic journal gate.
        """
        if (type(scopes) is not dict or not 1 <= len(scopes) <= 64
                or any(type(scope) is not LedgerScope for scope in scopes) or proposal_scope not in scopes
                or len({scope.environment for scope in scopes}) != 1):
            raise ValueError("explicit scopes in one simulation environment required")
        _validate_scoped_proposal(terms, quantity, quote_reserve, minimum_quote_proceeds)
        self._check_terms(terms)
        keys = {scope: f"scope:{index}" for index, scope in enumerate(scopes)}
        total, pending, limits = defaultdict(Fraction), [], []
        risky = {self.asset_key(asset): 1 for asset in self.marks}
        equity_terms = dict(risky)
        scales = {terms.base.asset: terms.base, terms.quote.asset: terms.quote}
        for scope, (balances, working) in scopes.items():
            _validate_scoped_scales(scales, balances, working)
            state, fills = self._scoped_state(balances, working)
            if scope == proposal_scope:
                _apply_proposal_funding(self, state, balances, working, terms, quantity, quote_reserve, funding)
            prefix = keys[scope]
            for key, value in _scoped_effect(state, prefix).items():
                total[key] += value
            pending.extend(_scoped_effect(effect, prefix) for effect in fills)
            equity_terms.update(self.cash_equity_terms(prefix))
            limits.extend(self.cash_limits(prefix))
        limits.insert(0, RiskLimit("portfolio_gross_spot_weight", LinearForm(risky), self.max_gross_weight,
                                   LinearForm(equity_terms)))
        proposed = self._scoped_proposal(terms, quantity, quote_reserve, minimum_quote_proceeds)
        stresses = tuple(_scoped_stress(stress, keys.values()) for stress in self.stresses)
        return verify_risk_envelope(total, pending, (_scoped_effect(proposed, keys[proposal_scope]),),
                                    tuple(limits), stresses, disposition=terms.side)

    def assess_cash_transition(self, scopes, target_scope, post_balances, post_working):
        """Assess one exact cash-only native transition."""
        return self.assess_cash_batch(scopes, {target_scope: (post_balances, post_working)})

    def assess_cash_batch(self, scopes, post_states):
        """Assess all cash-only effects as one indivisible native transition.

        Include both endpoints of an internal transfer in one risk scenario,
        rather than assuming independent debit and credit execution.
        """
        if (type(scopes) is not dict or not 1 <= len(scopes) <= 64
                or type(post_states) is not dict or not post_states or not post_states.keys() <= scopes.keys()
                or any(type(scope) is not LedgerScope for scope in scopes)
                or len({scope.environment for scope in scopes}) != 1):
            raise ValueError("explicit scopes in one simulation environment required")
        keys = {scope: f"scope:{index}" for index, scope in enumerate(scopes)}
        total, delta, scales = defaultdict(Fraction), {}, {}
        for scope, (balances, working) in scopes.items():
            state = self._cash_transition_state(scales, balances, working)
            prefix = keys[scope]
            for key, value in _scoped_effect(state, prefix).items():
                total[key] += value
            if scope in post_states:
                final = self._cash_transition_state(scales, *post_states[scope])
                effect = {key: final.get(key, 0) - state.get(key, 0) for key in state.keys() | final.keys()}
                if any(value and not _cash_coordinate(key) for key, value in effect.items()):
                    raise ValueError("cash transition cannot change holdings")
                delta.update(_scoped_effect(effect, prefix))
        risky = {self.asset_key(asset): 1 for asset in self.marks}
        equity = dict(risky)
        limits = []
        for prefix in keys.values():
            equity.update(self.cash_equity_terms(prefix))
            limits.extend(self.cash_limits(prefix))
        limits.insert(0, RiskLimit("portfolio_gross_spot_weight", LinearForm(risky), self.max_gross_weight,
                                   LinearForm(equity)))
        stresses = tuple(_scoped_stress(stress, keys.values()) for stress in self.stresses)
        return verify_risk_envelope(total, (), (delta,), tuple(limits), stresses, disposition="BUY")

    def _cash_transition_state(self, scales, balances, working):
        if any(order.lifecycle != OrderLifecycle.CLOSED for order in working):
            raise ValueError("cash transition requires settled portfolio orders")
        _validate_scoped_scales(scales, balances, working)
        return self._scoped_state(balances, working)[0]

    def cash_marked_values(self, balances):
        """Marked owned cash, including encumbered cash that is not spendable."""
        state, _ = self._state(balances)
        return {asset: state[self.cash_key(asset)] + state[self.cash_key(asset, excluded=True)]
                for asset in self.cash_assets}

    def _scoped_state(self, balances, working):
        state, holds = self._state(balances)
        fills = self._working_buys(working, holds)
        # Unfunded or missing holds are not valid portfolio preflight inputs.
        keys = tuple(self.cash_key(asset) for asset in self.cash_assets)
        if any(not any(effect.get(key, 0) < 0 for key in keys) for effect in fills):
            raise SpotRiskInputsUnavailable("working buy lacks its scoped quote reservation")
        for asset, key in zip(self.cash_assets, keys, strict=True):
            spendable = sum((Fraction(account.scale.amount(amount)) * self.mark(asset) for account, amount in balances
                             if account.scale.asset == asset
                             and account.account_class == AccountClass.ASSET_AVAILABLE), Fraction(0))
            committed = sum((-effect.get(key, 0) for effect in fills), Fraction(0))
            available = spendable + committed
            # Other holds and in-flight funds contribute to marked equity only.
            state[self.cash_key(asset, excluded=True)] += state[key] - available
            state[key] = available
        return state, fills


def _validate_scoped_proposal(terms, quantity, reserve, proceeds):
    if (type(terms) is not SpotOrderTerms or type(quantity) is not int or quantity <= 0
            or type(reserve) is not int or reserve < 0 or type(proceeds) is not int or proceeds < 0):
        raise ValueError("typed order and nonnegative integer proposal quantities required")
    if terms.side == "BUY" and (not reserve or proceeds):
        raise ValueError("buy requires positive quote reserve and no projected proceeds")
    if terms.side == "SELL" and reserve:
        raise ValueError("scoped sell risk requires net proceeds without a separate quote reserve")
    validate_minimum_proceeds(terms, quantity, proceeds)


def validate_minimum_proceeds(terms, quantity, proceeds):
    """One limit-price bound for native admissions and portfolio preflight."""
    if proceeds and (terms.limit_price is None or proceeds > floor_fraction(
            Fraction(terms.base.amount(quantity)) * Fraction(terms.limit_price) * 10**terms.quote.atomic_exponent)):
        raise ValueError("risk proceeds exceed the admitted price and quantity")


def _apply_proposal_funding(policy, state, balances, working, terms, quantity, reserve, funding):
    if not funding:
        _validate_sell_inventory(balances, terms, quantity)
        return
    if type(funding) is not tuple:
        raise ValueError("immutable proposal funding required")
    owned = dict(balances)
    totals = defaultdict(int)
    working_ids = {order.order_id for order in working}
    seen = set()
    for account, amount in funding:
        if (type(account) is not LedgerAccount or type(amount) is not int or amount <= 0
                or account in seen or owned.get(account, 0) < amount):
            raise SpotRiskInputsUnavailable("proposal exceeds its exact reservation source")
        seen.add(account)
        if policy.cash_marks and account.scale.asset in policy.cash_assets and account.scale != terms.quote:
            raise SpotRiskInputsUnavailable("mixed-quote risk requires priced base/quote fees; third-currency funding unsupported")
        totals[account.scale] += amount
        if account.account_class == AccountClass.ASSET_AVAILABLE:
            continue
        if (account.account_class != AccountClass.RESERVATION_HOLD
                or not account.sub_key.startswith(LEASE_PREFIX) or account.sub_key in working_ids):
            raise SpotRiskInputsUnavailable("proposal cannot consume unrelated encumbered funds")
        if account.scale == terms.quote:
            # Only the part actually moved from a lease to this order can fund its fill.
            value = Fraction(account.scale.amount(amount)) * policy.mark(account.scale.asset)
            state[policy.cash_key(account.scale.asset)] += value
            state[policy.cash_key(account.scale.asset, excluded=True)] -= value
    if totals[terms.quote] != reserve or (terms.side == "SELL" and totals[terms.base] < quantity):
        raise SpotRiskInputsUnavailable("proposal reservation disagrees with its priced exposure")


def _validate_sell_inventory(balances, terms, quantity):
    if terms.side != "SELL":
        return
    owned = sum(amount for account, amount in balances if account.scale == terms.base
                and account.account_class == AccountClass.ASSET_AVAILABLE)
    if quantity > owned:
        raise SpotRiskInputsUnavailable("sell quantity exceeds scoped available inventory")


def _cash_coordinate(key):
    return key in (_CASH, _RESIDUAL) or key.startswith((_CASH + ":", _RESIDUAL + ":"))


def _scoped_effect(effect, prefix):
    return {(prefix + ":" + key if prefix and _cash_coordinate(key) else key): value for key, value in effect.items()}


def _scoped_stress(stress, prefixes):
    if any(key.startswith("scope:") for key in stress.multipliers):
        raise ValueError("spot risk stress cannot name internal scope coordinates")
    multipliers = {key: value for key, value in stress.multipliers.items() if not _cash_coordinate(key)}
    for prefix in prefixes:
        multipliers.update({prefix + ":" + key: value for key, value in stress.multipliers.items()
                            if _cash_coordinate(key)})
    return StressScenario(stress.name, multipliers)


def _validate_scoped_scales(scales, balances, working):
    for scale in [account.scale for account, _ in balances] + [scale for order in working
                  for scale in (order.terms.base, order.terms.quote)]:
        if scales.setdefault(scale.asset, scale) != scale:
            raise SpotRiskInputsUnavailable("asset scales disagree across scopes")


@dataclass(frozen=True, slots=True)
class SpotAdmissionRisk:
    policy: SpotGrossRiskPolicy
    minimum_quote_proceeds: int

    def __post_init__(self):
        if (type(self.policy) is not SpotGrossRiskPolicy or type(self.minimum_quote_proceeds) is not int
                or self.minimum_quote_proceeds < 0):
            raise ValueError("typed spot risk policy and nonnegative minimum quote proceeds required")

    def assess(self, balances, working, terms, quantity, quote_reserve, *, funding=()):
        if terms.side == "BUY" and self.minimum_quote_proceeds:
            raise ValueError("buy cannot credit projected quote proceeds")
        return self.policy.assess(balances, working, terms, quantity, quote_reserve, self.minimum_quote_proceeds, funding=funding)

    def assess_scopes(self, scopes, proposal_scope, terms, quantity, quote_reserve, *, funding=()):
        return self.policy.assess_scopes(scopes, proposal_scope, terms, quantity, quote_reserve,
                                         self.minimum_quote_proceeds, funding=funding)

    def body(self):
        return {**self.policy.body(), "minimum_quote_proceeds": str(self.minimum_quote_proceeds)}

    @classmethod
    def from_body(cls, body):
        policy = SpotGrossRiskPolicy(
            body["quote_asset"], {asset: Fraction(price) for asset, price in body["marks"].items()},
            Fraction(body["max_gross_weight"]),
            tuple(StressScenario(name, {key: Fraction(value) for key, value in multipliers.items()})
                  for name, multipliers in sorted(body["stresses"].items())),
            {asset: Fraction(price) for asset, price in body.get("cash_marks", {}).items()},
        )
        result = cls(policy, int(body["minimum_quote_proceeds"]))
        if result.body() != body:
            raise ValueError("noncanonical spot admission risk")
        return result


def illustrative_spot_stresses(marks, quote_asset, cash_marks=()):
    """Deterministic reference shocks. External funding and borrowing are absent in this scope."""
    risky = {"holding:" + asset: Fraction(1, 2) for asset in marks}
    thinner = {key: Fraction(3, 4) for key in risky}
    depegged = Fraction(4, 5) if quote_asset == "USDT" else Fraction(1)
    gold = {"holding:" + asset: Fraction(3, 4) for asset in marks if asset in {"PAXG", "XAUT", "GOLD"}}
    # Foreign currency depreciation is a declared synthetic stress, not a market forecast.
    foreign_shock = {key + ":" + asset: Fraction(3, 4) for asset in cash_marks for key in (_CASH, _RESIDUAL)}
    return (
        StressScenario("CRASH_GAP", {**risky, **foreign_shock} or {_CASH: 1}),
        StressScenario("BOOK_VANISH", thinner or {_CASH: 1}),
        StressScenario("STABLECOIN_DEPEG", {_CASH: depegged, _RESIDUAL: depegged}),
        StressScenario("GOLD_DEPEG", gold or {_CASH: 1}),
        StressScenario("WITHDRAWAL_FREEZE", {"withdrawal_quote_cash": 0}),
        StressScenario("FUNDING_SPIKE", {"funding_cost": 3}),
        StressScenario("BORROW_SPIKE", {"borrow_cost": 3}),
    )
