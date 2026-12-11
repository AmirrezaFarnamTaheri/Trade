"""A tiny real-source numeric excerpt; no human accounting adjudication claimed."""
import json
from hashlib import sha256
from pathlib import Path

from gym.adapters.financial_statement_xbrl import parse_instance
from gym.services.financial_statements import review_financial_statements
from tests.test_financial_statements import NOW, request, selection

FIXTURES = Path(__file__).parent / "fixtures/financial_statements"


def test_source_numeric_excerpt_reconciles_and_preserves_distinct_original_hash():
    from gym.domain.financial_statement_review import CASH, CASH_CHANGE
    manifest = json.loads((FIXTURES / "aapl-2025-source-manifest.json").read_text())
    raw = (FIXTURES / "aapl-2025-numeric-excerpt.xml").read_bytes()
    assert sha256(raw).hexdigest() == manifest["excerpt_sha256"] != manifest["original_sha256"]
    parsed = parse_instance(raw.decode())
    assert len(parsed["facts"]) == 6
    for original in manifest["cases"]:
        extracted = next(fact for fact in parsed["facts"] if fact["id"] == original["original_fact"]["id"])
        for key in ("concept", "value", "decimals", "context_id", "unit_id"):
            assert extracted[key] == original["original_fact"][key]
    body = request()
    body["xml"] = raw.decode()
    body["document"].update(uri=manifest["excerpt_uri"], sha256=manifest["excerpt_sha256"],
                            published_at="2026-12-09T00:00:00Z")
    body["document"]["rights"].update(basis=manifest["rights_basis"], uses=["RESEARCH_READ", "DERIVE"])
    body["as_of"] = "2026-12-09T00:00:00Z"
    body["entity"] = {"scheme": "http://www.sec.gov/CIK", "identifier": "0000320193"}
    body["selections"] = [selection("assets", "Assets", start="2025-09-27", end="2025-09-27"),
                          selection("total", "LiabilitiesAndStockholdersEquity", start="2025-09-27", end="2025-09-27"),
                          selection("opening", CASH, start="2024-09-28", end="2024-09-28"),
                          selection("closing", CASH, start="2025-09-27", end="2025-09-27"),
                          selection("change", CASH_CHANGE, start="2024-09-29", end="2025-09-27", basis="DURATION")]
    body["checks"] = [body["checks"][0], body["checks"][2]]
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "RECONCILED_REVIEW_REQUIRED"
    assert result["all_reported_checks_exact"]
    assert result["reported"]["assets"]["value"] == "359241000000"
    assert result["reported"]["opening"]["value"] == "29943000000"
    assert result["reported"]["change"]["value"] == "5991000000"
    assert result["reported"]["closing"]["value"] == "35934000000"
    assert len(result["reported"]["opening"]["locators"]) == 2
    assert not result["accounting_review_verified"] and not result["rights_verified"]
