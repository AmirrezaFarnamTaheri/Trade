"""Financial admission uses exactly representable decision and expiry clocks."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from gym.domain.paper_financial_actions import validate_consumption

AT = datetime(2026, 12, 10, tzinfo=UTC)
EXPIRY = AT + timedelta(minutes=5)


def instruction(kind="INVESTMENT_INCOME_ACCRUE"):
    return {"as_of": "2026-12-10T00:00:00.000000Z", "expires_at": "2026-12-10T00:05:00.000000Z",
            "operation": {"type": kind}}


@pytest.mark.parametrize("field, stamp", [
    ("as_of", "2026-12-10T00:00:00.0000001Z"),
    ("as_of", "2026-12-10T01:00:00+00:60"),
    ("as_of", "2026-12-10T00:00Z"),
    ("as_of", "2026-12-10T00:00:00+00:00:00"),
    ("expires_at", "2026-12-10T00:05:00.0000001Z"),
    ("expires_at", "2026-12-10T01:05:00+00:60"),
    ("expires_at", "2026-12-10T00:05Z"),
    ("expires_at", "9999-12-31T23:59:59-00:01"),
])
def test_new_financial_admission_requires_exact_clocks(field, stamp):
    request = instruction()
    request[field] = stamp
    with pytest.raises(ValueError):
        validate_consumption(request, None, AT)


@pytest.mark.parametrize("kind", ["INVESTMENT_INCOME_ACCRUE", "INVESTMENT_INCOME_PAY", "CASH_FX_SETTLE",
                                   "CASH_FX_EXECUTE", "REGISTER_PORTFOLIO_RISK"])
def test_exact_offset_and_inclusive_decision_boundary(kind):
    request = instruction(kind) | {"as_of": "2026-12-10T03:30:00+03:30",
                                   "expires_at": "2026-12-10T03:35:00+03:30"}
    terms = SimpleNamespace(quote_expires_at=EXPIRY, rights_expires_at=EXPIRY, expires_at=EXPIRY)
    validate_consumption(request, terms, AT)
    validate_consumption(request, terms, EXPIRY - timedelta(microseconds=1))
    with pytest.raises(ValueError, match="future or expired"):
        validate_consumption(request, terms, EXPIRY)
    with pytest.raises(ValueError, match="future or expired"):
        validate_consumption(request, terms, AT - timedelta(microseconds=1))


@pytest.mark.parametrize("kind, field, message", [
    ("CASH_FX_EXECUTE", "quote_expires_at", "FX quote"),
    ("CASH_FX_EXECUTE", "rights_expires_at", "FX quote"),
    ("REGISTER_PORTFOLIO_RISK", "expires_at", "risk mandate"),
])
def test_native_rights_and_quote_expiry_still_bind(kind, field, message):
    terms = SimpleNamespace(quote_expires_at=EXPIRY, rights_expires_at=EXPIRY, expires_at=EXPIRY)
    setattr(terms, field, AT)
    with pytest.raises(ValueError, match=message):
        validate_consumption(instruction(kind), terms, AT)


@pytest.mark.parametrize("field, stamp", [
    ("as_of", "2026-12-10T00:00:00.0000001Z"),
    ("as_of", "2026-12-10T01:00:00+00:60"),
    ("expires_at", "2026-12-10T00:05Z"),
])
def test_legacy_replay_preserves_accepted_clock_spelling(field, stamp):
    request = instruction()
    request[field] = stamp
    validate_consumption(request, None, AT, historical=True)
    assert request[field] == stamp
    with pytest.raises(ValueError):
        validate_consumption(request, None, AT)
    with pytest.raises(ValueError, match="future or expired"):
        validate_consumption(request, None, EXPIRY, historical=True)
