"""Run the fixed synthetic example without network, journal writes or pytest."""
import json
from datetime import UTC, datetime
from pathlib import Path

from gym.services.financial_statements import review_financial_statements

folder = Path(__file__).resolve().parent
request = json.loads((folder / "example-request.json").read_text())
request["xml"] = (folder / "example.xml").read_bytes().decode("utf-8")
result = review_financial_statements(request, now=datetime(2026, 12, 9, tzinfo=UTC))
(folder / "example-result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"status": result["status"], "reported_checks": result["reported_checks"],
                  "unresolved_adjustment_ids": result["unresolved_adjustment_ids"],
                  "accounting_review_verified": result["accounting_review_verified"]}, indent=2))
