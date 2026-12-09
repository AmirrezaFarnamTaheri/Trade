"""One pinned source experiment; reads supplied local bytes and never downloads.

The compact fixture contains only numeric facts/contexts. It is explicitly an
excerpt, with a different hash from the original filing, and is not a gold set.
"""
import json
import re
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from gym.adapters.financial_statement_xbrl import parse_instance
from gym.domain.financial_statement_review import CASH, CASH_CHANGE
from gym.domain.financial_statements import GAAP, PROFILE
from gym.services.financial_statements import review_financial_statements

WORKER = Path(__file__).resolve().parent
ROOT = WORKER.parents[4]
SOURCE_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927_htm.xml"
SOURCE_HASH = "e1076735f1c81bc96d5c1ff6e1a9d23515d6eacf52b405cb1f7da3e379ac533b"
FACT_IDS = ("f-181", "f-221", "f-274", "f-356", "f-355", "f-352")


def selection(label, concept, start, end, basis):
    return {"label": label, "concept": "{" + GAAP + "}" + concept, "unit": "USD",
            "context": {"basis": basis, "start": start, "end": end, "dimensions": {}}}


def main():
    source = Path(sys.argv[1]).read_bytes()
    if sha256(source).hexdigest() != SOURCE_HASH:
        raise ValueError("source bytes do not match the pinned SEC filing")
    xml = source.decode("utf-8")
    parsed = parse_instance(xml)
    facts = {row["id"]: row for row in parsed["facts"]}
    contexts = sorted({facts[key]["context_id"] for key in FACT_IDS})
    fragments = [re.search(r"<xbrl\b.*?>", xml, re.S)[0]]
    fragments.extend(re.search(r'<context id="' + key + r'">.*?</context>', xml, re.S)[0] for key in contexts)
    fragments.append(re.search(r'<unit id="usd">.*?</unit>', xml, re.S)[0])
    for key in FACT_IDS:
        fragments.append(re.search(r'<us-gaap:[^<>]+\bid="' + key + r'"[^<>]*>[^<]*</us-gaap:[^>]+>', xml)[0])
    excerpt = '<?xml version="1.0" encoding="UTF-8"?>\n<!-- DERIVED NUMERIC EXCERPT; not the original filing -->\n' + "\n".join(fragments) + "\n</xbrl>\n"
    folder = ROOT / "gym-core/tests/fixtures/financial_statements"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "aapl-2025-numeric-excerpt.xml").write_bytes(excerpt.encode("utf-8"))
    excerpt_parsed = parse_instance(excerpt)
    excerpt_facts = {row["id"]: row for row in excerpt_parsed["facts"]}
    manifest = {
        "kind": "DERIVED_NUMERIC_EXCERPT", "original_url": SOURCE_URL, "original_sha256": SOURCE_HASH,
        "original_bytes": len(source), "excerpt_sha256": sha256(excerpt.encode()).hexdigest(),
        "excerpt_uri": "urn:tradinggym:derived-numeric-excerpt:aapl-2025",
        "filing_date_from_sec_index": "2025-10-31", "accepted_local_text_from_sec_index": "2025-10-31 06:01:26",
        "accepted_timezone_verified": False,
        "example_publication_time_basis": "2025-11-02 UTC is an explicit conservative availability bound after the SEC filing date, not an authenticated publication instant.",
        "accounting_adjudication": "NOT_PERFORMED", "source_authenticity_verified": False,
        "license_grant_verified": False, "rights_basis": "Limited factual numeric/context excerpts for requested research; no issuer license, broad redistribution, or model-training entitlement asserted.",
        "cases": [{"original_fact": facts[key], "excerpt_locator": excerpt_facts[key]["locator"]} for key in FACT_IDS],
        "expected_arithmetic": {"assets": "359241000000", "liabilities_and_equity": "359241000000",
                                "cash_opening": "29943000000", "cash_change": "5991000000", "cash_closing": "35934000000"},
    }
    (folder / "aapl-2025-source-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    request = {"profile": PROFILE, "document": {
        "uri": SOURCE_URL, "sha256": SOURCE_HASH, "authority": "REGULATOR", "published_at": "2025-11-02T00:00:00Z",
        "revision": 0, "supersedes_sha256": [], "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE"],
        "basis": manifest["rights_basis"], "expires_at": None}},
        "entity": {"scheme": "http://www.sec.gov/CIK", "identifier": "0000320193"},
        "as_of": "2026-12-09T00:00:00Z", "adjustments": [], "evidence_export": None,
        "selections": [selection("assets", "Assets", "2025-09-27", "2025-09-27", "INSTANT"),
                       selection("total", "LiabilitiesAndStockholdersEquity", "2025-09-27", "2025-09-27", "INSTANT"),
                       selection("opening", CASH, "2024-09-28", "2024-09-28", "INSTANT"),
                       selection("closing", CASH, "2025-09-27", "2025-09-27", "INSTANT"),
                       selection("change", CASH_CHANGE, "2024-09-29", "2025-09-27", "DURATION")],
        "checks": [{"id": "balance", "kind": "BALANCE_SHEET", "bindings": {"assets": "assets", "liabilities_and_equity": "total"}},
                   {"id": "cash", "kind": "CASH_ROLLFORWARD", "bindings": {"opening": "opening", "closing": "closing", "change": "change"}}]}
    (WORKER / "primary-request.json").write_text(json.dumps(request, indent=2) + "\n")
    result = review_financial_statements({**request, "xml": xml}, now=datetime(2026, 12, 9, tzinfo=UTC))
    (WORKER / "primary-result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "reported_checks": result["reported_checks"],
                      "source_authenticity_verified": result["source_authenticity_verified"],
                      "accounting_review_verified": result["accounting_review_verified"],
                      "excerpt_sha256": manifest["excerpt_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
