"""Pure, bounded financial-statement contracts; no accounting or trading authority."""
import re
from datetime import date, timedelta
from decimal import Decimal

from .market_models import fields
from .research_arithmetic import research_decimal_context

PROFILE = "XBRL_NUMERIC_SUBSET_V1"
FOOTNOTE_PROFILE = "XBRL_NUMERIC_AND_FOOTNOTE_LINKS_V1"
XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"
LINK = "http://www.xbrl.org/2003/linkbase"
XLINK = "http://www.w3.org/1999/xlink"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
ISO4217 = "http://www.xbrl.org/2003/iso4217"
GAAP = "http://fasb.org/us-gaap/2025"
MONEY_UNITS = frozenset({"USD", "EUR"})
CASH_FX_TOTAL = ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
                 "IncludingDisposalGroupAndDiscontinuedOperations")

# A deliberately small, named profile. Namespace equality matters: a custom tag
# called Assets is not this concept. No taxonomy download or inference occurs.
CONCEPTS = {
    "Assets": ("INSTANT", "MONEY"),
    "Liabilities": ("INSTANT", "MONEY"),
    "StockholdersEquity": ("INSTANT", "MONEY"),
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": ("INSTANT", "MONEY"),
    "MinorityInterest": ("INSTANT", "MONEY"),
    "LiabilitiesAndStockholdersEquity": ("INSTANT", "MONEY"),
    "CashAndCashEquivalentsAtCarryingValue": ("INSTANT", "MONEY"),
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents": ("INSTANT", "MONEY"),
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect": ("DURATION", "MONEY"),
    CASH_FX_TOTAL: ("DURATION", "MONEY"),
    "NetCashProvidedByUsedInOperatingActivities": ("DURATION", "MONEY"),
    "NetCashProvidedByUsedInInvestingActivities": ("DURATION", "MONEY"),
    "NetCashProvidedByUsedInFinancingActivities": ("DURATION", "MONEY"),
    "NetIncomeLoss": ("DURATION", "MONEY"),
    "ProfitLoss": ("DURATION", "MONEY"),
    "NetIncomeLossAttributableToNoncontrollingInterest": ("DURATION", "MONEY"),
    "GrossProfit": ("DURATION", "MONEY"),
    "CostOfRevenue": ("DURATION", "MONEY"),
    "Revenues": ("DURATION", "MONEY"),
    "RevenueFromContractWithCustomerExcludingAssessedTax": ("DURATION", "MONEY"),
    "ShareBasedCompensation": ("DURATION", "MONEY"),
    "PaymentsToAcquirePropertyPlantAndEquipment": ("DURATION", "MONEY"),
    "CommonStockSharesOutstanding": ("INSTANT", "SHARES"),
    "WeightedAverageNumberOfDilutedSharesOutstanding": ("DURATION", "SHARES"),
}


def text(value, name, maximum=256):
    if type(value) is not str or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"invalid bounded {name}")
    return value


def token(value, name="identifier"):
    text(value, name, 96)
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", value):
        raise ValueError(f"invalid {name}")
    return value


def _bounded_number(value, maximum):
    if type(value) is not str or len(value) > maximum or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", value):
        raise ValueError("statement values require bounded plain finite decimal strings")
    result = Decimal(value)
    if not result.is_finite() or abs(result.as_tuple().exponent) > 32:
        raise ValueError("statement decimal precision exceeds the supported profile")
    return result


def number(value):
    """Source facts and requested deltas retain the 96-character input bound."""
    return _bounded_number(value, 96)


def computed_number(value):
    """Bounded accumulation may be wider than one original source token.

    Up to 64 accepted deltas can add integer digits; mixing a 96-digit integer
    with 32 fractional places also widens its exact spelling. The 160-character
    derived bound covers those results without widening any source input gate.
    """
    return _bounded_number(value, 160)


def calculation_context():
    """Use a fresh exponent range as well as precision, independent of callers."""
    return research_decimal_context(256)


def canonical(value):
    result = format(value, "f")
    return "0" if value == 0 else result


def accuracy(value):
    if value == "INF":
        return "INF"
    if type(value) is not str or not re.fullmatch(r"-?(?:0|[1-9][0-9]?)", value) or not -18 <= int(value) <= 18:
        raise ValueError("decimals requires INF or an integer from -18 through 18")
    return value


def calendar_boundary(value, *, end):
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("this profile requires date-only XBRL periods; zoned/datetime periods need separate review")
    try:
        parsed = date.fromisoformat(value) + timedelta(days=int(end))
    except (ValueError, OverflowError):
        raise ValueError("invalid or unbounded XBRL calendar date") from None
    return parsed.isoformat() + "T00:00:00"


def context_request(value):
    fields(value, "basis start end dimensions")
    start, end = value["start"], value["end"]
    if value["basis"] not in ("INSTANT", "DURATION"):
        raise ValueError("explicit instant or duration context required")
    calendar_boundary(start, end=False)
    calendar_boundary(end, end=True)
    if (value["basis"] == "INSTANT" and start != end) or start > end:
        raise ValueError("invalid requested reporting period")
    dimensions = value["dimensions"]
    if type(dimensions) is not dict or len(dimensions) > 16:
        raise ValueError("at most 16 explicit dimensions are supported")
    for axis, member in dimensions.items():
        expanded_name(axis)
        expanded_name(member)
    return dict(value)


def expanded_name(value):
    text(value, "expanded QName", 512)
    if not re.fullmatch(r"\{[^{}\s]+\}[A-Za-z_][A-Za-z0-9_.-]*", value):
        raise ValueError("use an expanded QName, including the exact namespace")
    return value


def concept_contract(value):
    expanded_name(value)
    namespace, local = value[1:].split("}", 1)
    if namespace != GAAP or local not in CONCEPTS:
        raise ValueError("custom, unreviewed or unsupported taxonomy concept; explicit accounting mapping review required")
    return CONCEPTS[local]


def residual(terms):
    """Exact residual, with a separately labelled rounding-only diagnostic.

    The half-unit bound assumes rounding-to-nearest. It is not a general XBRL
    truncation interval and cannot turn a nonzero residual into an exact pass.
    """
    with calculation_context():
        total = sum((computed_number(row["value"]) * sign for row, sign in terms), Decimal(0))
        bound = sum((Decimal(0) if row["decimals"] == "INF" else
                     Decimal("0.5") * Decimal(10) ** -int(row["decimals"]) for row, _ in terms), Decimal(0))
        within = abs(total) <= bound
    return {"residual": canonical(total), "exact": total == 0,
            "rounding_to_nearest_bound": canonical(bound),
            "within_assumed_rounding": within,
            "status": "EXACT" if total == 0 else "UNRECONCILED"}
