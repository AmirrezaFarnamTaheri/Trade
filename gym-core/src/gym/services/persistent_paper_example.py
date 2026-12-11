"""Create a current, explicitly synthetic persistent-account example."""

from ..domain.persistent_paper import ACCOUNT_SCHEMA, SCHEMA
from .decision_workflow_example import create_paper_workflow_example


def create_persistent_paper_example(evidence_root):
    """Return initialization and decision inputs using actual native receipt clocks."""
    request = create_paper_workflow_example(evidence_root)
    mandate = request["mandate"]
    opening = {"schema": ACCOUNT_SCHEMA, "initialization_id": request["request_id"] + "-opening",
               **{key: mandate[key] for key in ("owner_id", "mandate_id", "account_id", "venue_id", "quote_asset")},
               "opened_at": request["as_of"], "opening_cash": mandate.pop("opening_cash"),
               "opening_positions": [{"symbol": "BTCUSDT", "quantity": "0.5", "cost_basis_quote": "40"}]}
    request.update(schema=SCHEMA, expected_account_revision=1)
    return {"initialization": opening, "decision": request}
