from datetime import timedelta
from decimal import Decimal

from gym.services.research_actions import derived_series
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_evidence_semantics import add, fact, reference, revision


def ratio(left, right):
    return {"left": reference(left), "right": reference(right), "operation": "RATIO", "as_of": START.isoformat(),
            "max_age_seconds": 3600, "max_skew_seconds": 0}


def screen(row):
    return {**{key: row[key] for key in ("source_id", "series", "kind", "unit")}, "as_of": START.isoformat(),
            "descending": True, "limit": 10, "max_age_seconds": 3600}


def test_legacy_dispatcher_uses_normalized_typed_units(tmp_path):
    left, right = fact("100", series="large"), fact("100", series="small")
    left["evidence"]["measure"]["scale"] = 3
    with ResearchProtocol(tmp_path, clock=lambda: START) as protocol:
        add(protocol, left)
        add(protocol, right)
        result = derived_series(protocol, ratio(left, right))
    assert result["status"] == "AVAILABLE" and Decimal(result["value"]) == Decimal(1000)
    assert result["unit"] == "dimensionless"


def test_read_permission_does_not_imply_derivation_permission(tmp_path):
    left, right = fact(series="left"), fact(series="right")
    left["evidence"]["rights"]["uses"] = ["RESEARCH_READ"]
    with ResearchProtocol(tmp_path, clock=lambda: START) as protocol:
        add(protocol, left)
        add(protocol, right)
        result = derived_series(protocol, ratio(left, right))
    assert result["status"] == "UNAVAILABLE" and result["reason"] == "USAGE_RIGHTS_UNAVAILABLE"


def test_screen_ranks_units_after_scaling_instead_of_raw_mantissas(tmp_path):
    a, b = fact("100", subject="a"), fact("2", subject="b")
    b["evidence"]["measure"]["scale"] = 3
    with ResearchProtocol(tmp_path, clock=lambda: START) as protocol:
        add(protocol, a)
        add(protocol, b)
        result = protocol.screen(screen(a))
        assert not protocol.conn.in_transaction
    assert [row["subject"] for row in result["rows"]] == ["b", "a"]


def test_historical_cutoff_cannot_bypass_current_usage_expiry(tmp_path):
    now = {"at": START}
    left, right = fact(series="left"), fact(series="right")
    left["evidence"]["rights"]["expires_at"] = (START + timedelta(hours=1)).isoformat()
    with ResearchProtocol(tmp_path, clock=lambda: now["at"]) as protocol:
        add(protocol, left)
        add(protocol, right)
        now["at"] = START + timedelta(hours=2)
        result = derived_series(protocol, ratio(left, right))
        ranked = protocol.screen(screen(left))
    assert result["reason"] == "EXPIRED_USAGE_RIGHTS"
    assert ranked["rows"] == [] and ranked["quarantined_subjects"][0]["reason"] == "EXPIRED_USAGE_RIGHTS"


def test_screen_retains_withdrawal_known_after_historical_cutoff(tmp_path):
    now = {"at": START}
    original = fact()
    with ResearchProtocol(tmp_path, clock=lambda: now["at"]) as protocol:
        key = add(protocol, original)
        now["at"] = START + timedelta(minutes=1)
        withdrawn = revision(original, key, now["at"], value="100")
        withdrawn["evidence"]["status"] = "WITHDRAWN"
        add(protocol, withdrawn)
        ranked = protocol.screen(screen(original))
    assert ranked["rows"] == [] and ranked["quarantined_subjects"][0]["reason"] == "WITHDRAWN_EVIDENCE"
