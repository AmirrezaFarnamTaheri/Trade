"""Arm, doctor and shadow diagnostics must share the same read-only owner."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from gym.services import arm_preflight, doctor
from gym.services.trading import shadow_portfolio_journal


def test_shared_ticket_feasibility_owner_preserves_compatibility_exports():
    from gym.services.trading import ticket_feasibility as owner

    assert arm_preflight.ticket_feasibility is owner.ticket_feasibility
    assert arm_preflight.check_reference_cohort_policy is owner.check_reference_cohort_policy
    assert arm_preflight.check_venue_instrument_feasibility is owner.check_venue_instrument_feasibility
    assert shadow_portfolio_journal.validate_quote is owner.validate_quote
    assert arm_preflight.POLICY == owner.POLICY


def test_shared_quote_contract_rejects_stale_future_or_flagged_observations():
    from gym.services.trading.ticket_feasibility import validate_quote

    now = datetime(2026, 12, 10, tzinfo=UTC)

    def row(at, flags=""):
        return (at.isoformat(), at.isoformat(), "99", "100", "1", "1", flags)

    assert validate_quote(row(now), now, max_age_seconds=2)["fresh"]
    assert not validate_quote(row(now - timedelta(seconds=3)), now, max_age_seconds=2)["fresh"]
    assert not validate_quote(row(now + timedelta(seconds=1)), now, max_age_seconds=2)["fresh"]
    assert not validate_quote(row(now, "BAD"), now, max_age_seconds=2)["fresh"]
    assert not validate_quote(None, now)["fresh"]


def test_diagnostic_dependencies_no_longer_form_a_cycle():
    import ast
    from importlib.util import module_from_spec, spec_from_file_location

    audit_path = Path(__file__).resolve().parents[2] / "scripts" / "audit_repository_structure.py"
    spec = spec_from_file_location("audit_repository_structure", audit_path)
    audit = module_from_spec(spec)
    spec.loader.exec_module(audit)
    files = (arm_preflight, doctor, shadow_portfolio_journal)
    graph = {module.__name__: audit._dependencies(ast.parse(Path(module.__file__).read_bytes()), module.__package__)
             for module in files}
    assert audit.import_clusters(graph) == []
