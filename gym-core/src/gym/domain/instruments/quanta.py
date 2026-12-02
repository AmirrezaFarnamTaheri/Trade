"""Exact conversion between asset quanta and normalized decimal strings."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Self

_CANONICAL_AMOUNT = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?\Z")


@dataclass(frozen=True, slots=True)
class AssetScaleSpec:
    asset: str
    atomic_exponent: int

    def __post_init__(self) -> None:
        if not isinstance(self.asset, str) or not self.asset or self.asset.strip() != self.asset:
            raise ValueError("asset identifier required")
        if type(self.atomic_exponent) is not int or self.atomic_exponent < 0:
            raise ValueError("atomic exponent must be a nonnegative integer")

    def amount(self, quanta: int) -> Decimal:
        if type(quanta) is not int:
            raise ValueError("integer quanta required")
        sign, digits, _ = Decimal(quanta).as_tuple()
        return Decimal((sign, digits, -self.atomic_exponent))

    def quanta(self, amount: Decimal) -> int:
        if not isinstance(amount, Decimal) or not amount.is_finite():
            raise ValueError("finite exact Decimal required")
        sign, digits, exponent = amount.as_tuple()
        coefficient = 0
        for digit in digits:
            coefficient = coefficient * 10 + digit
        if not coefficient:
            return 0
        shift = exponent + self.atomic_exponent
        if shift < 0:
            if -shift >= len(digits):
                raise ValueError("amount is not a whole asset quantum")
            coefficient, remainder = divmod(coefficient, 10 ** -shift)
            if remainder:
                raise ValueError("amount is not a whole asset quantum")
        else:
            coefficient *= 10 ** shift
        return -coefficient if sign else coefficient

    def encode(self, quanta: int) -> str:
        amount = format(self.amount(quanta), "f")
        return amount.rstrip("0").rstrip(".") if "." in amount else amount

    def decode(self, text: str) -> int:
        if type(text) is not str or not _CANONICAL_AMOUNT.fullmatch(text):
            raise ValueError("noncanonical asset amount")
        try:
            quanta = self.quanta(Decimal(text))
        except (InvalidOperation, TypeError) as error:
            raise ValueError("invalid canonical asset amount") from error
        if text != self.encode(quanta):
            raise ValueError("noncanonical asset amount")
        return quanta

    def convert(self, quanta: int, target: Self) -> int:
        """Apply the fixed IRR/TMN contract. Exchange rates belong to valuation."""
        amount = self.amount(quanta)
        if self.asset == target.asset:
            return target.quanta(amount)
        shifts = {("TMN", "IRR"): 1, ("IRR", "TMN"): -1}
        shift = shifts.get((self.asset, target.asset))
        if shift is None:
            raise ValueError("no fixed denomination conversion for asset pair")
        sign, digits, exponent = amount.as_tuple()
        return target.quanta(Decimal((sign, digits, exponent + shift)))


def allocate_quanta(total: int, weights: dict[tuple[int, str], int]) -> dict[tuple[int, str], int]:
    """Allocate exactly by Hamilton, breaking equal remainders by open sequence and lot ID."""
    if type(total) is not int or any(type(weight) is not int or weight < 0 for weight in weights.values()):
        raise ValueError("integer total and nonnegative integer weights required")
    denominator = sum(weights.values())
    if not denominator:
        if total:
            raise ValueError("nonzero allocation requires positive weights")
        return dict.fromkeys(sorted(weights), 0)
    shares = {key: divmod(abs(total) * weights[key], denominator) for key in sorted(weights)}
    leftover = abs(total) - sum(whole for whole, _ in shares.values())
    winners = set(sorted(shares, key=lambda key: (-shares[key][1], key))[:leftover])
    sign = -1 if total < 0 else 1
    return {key: sign * (whole + (key in winners)) for key, (whole, _) in shares.items()}
