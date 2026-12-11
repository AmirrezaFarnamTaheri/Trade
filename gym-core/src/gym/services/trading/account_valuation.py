"""Causal scenario valuation shared by native and persistent account projections."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext

from ...domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
from ...domain.accounting.valuation import ValuationMark, value_account
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.market_models import decimal, fields, instant
from ...domain.model import iso


def decimal_amount(value):
    if value is None:
        return None
    precision = len(str(abs(value.numerator))) + len(str(value.denominator)) * 4 + 1
    with localcontext(Context(prec=precision)):
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def _marks(rows):
    if not isinstance(rows, list) or len(rows) > 256:
        raise ValueError("valuation accepts at most 256 supplied market marks")
    marks = {}
    for row in rows:
        fields(row, "asset observed_at available_at mid bid ask stress_bid stress_ask source_ref")
        asset, source = row["asset"], row["source_ref"]
        if (not isinstance(asset, str) or not 1 <= len(asset) <= 24 or not asset.isascii()
                or not asset.isalnum() or asset.upper() != asset or asset in marks
                or not isinstance(source, str) or not 1 <= len(source) <= 256):
            raise ValueError("mark needs a unique asset and a valid source reference")
        prices = [decimal(row[key], key, positive=True) for key in ("mid", "bid", "ask", "stress_bid", "stress_ask")]
        marks[asset] = ValuationMark(asset, instant(row["observed_at"]), instant(row["available_at"]), *prices, source)
    return marks


@dataclass(frozen=True, slots=True)
class ValuationScenario:
    numeraire: str
    at: datetime
    max_age: timedelta
    marks: dict[str, ValuationMark]

    @classmethod
    def from_request(cls, request):
        fields(request, "numeraire at max_age_seconds marks")
        numeraire, max_age = request["numeraire"], request["max_age_seconds"]
        if numeraire not in ("IRR", "TMN", "USDT", "USD"):
            raise ValueError("valuation numeraire must be IRR, TMN, USDT or USD")
        if type(max_age) is not int or not 0 < max_age <= 86_400:
            raise ValueError("max age must be positive and no greater than 86400 seconds")
        return cls(numeraire, instant(request["at"]), timedelta(seconds=max_age), _marks(request["marks"]))

    def require_cutoff(self, *clocks):
        if any(clock is not None and self.at < clock for clock in clocks):
            raise ValueError("valuation clock precedes the verified journal projection")

    def project(self, balances, *, unresolved=False, gross=False):
        """Never offset liabilities against assets before applying executable bid/ask marks."""
        value = value_account(balances, self.numeraire, self.marks, self.at, self.max_age,
                              unresolved=unresolved)
        report = {
            "numeraire": self.numeraire, "at": iso(self.at), "mark_basis": "SUPPLIED_SCENARIO",
            "marked_nav": decimal_amount(value.marked),
            "executable_nav": decimal_amount(value.executable),
            "stress_nav": decimal_amount(value.stress),
            "encumbered_marked": decimal_amount(value.encumbered_marked),
            "missing_assets": value.missing_assets,
            "status": ("MISSING_MARKS" if value.missing_assets else
                       "UNRECONCILED" if value.executable is None else "VALUED"),
            "source_refs": {asset: mark.source_ref for asset, mark in sorted(self.marks.items())},
        }
        if gross:
            report.update(gross_assets_marked=decimal_amount(value.gross_assets),
                          gross_liabilities_marked=decimal_amount(value.gross_liabilities),
                          signed_suspense_marked=decimal_amount(value.signed_suspense),
                          reconciliation_clear=value.reconciliation_clear,
                          valuation_basis="LEDGER_BALANCES_ONLY",
                          executable_is_scenario_not_spendable=True,
                          marks_authenticity_verified=False)
        return report


def projection_balances(account):
    """Decode an already verified native projection, including signed liabilities."""
    return tuple((LedgerAccount(AssetScaleSpec(row["asset"], row["atomic_exponent"]),
                                AccountClass(row["class"]), row["sub_key"]), int(row["quanta"]))
                 for row in account["balances"])
