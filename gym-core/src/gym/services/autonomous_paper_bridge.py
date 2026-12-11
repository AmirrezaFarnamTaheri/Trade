"""Map a selected native allocation into a fresh canonical paper account decision."""

import json

from ..domain.autonomous_paper_bridge import decision_shell, validate_request
from ..domain.model import now_utc
from ..domain.persistent_paper import validate_decision
from ..domain.research_arithmetic import research_decimal_context
from .autonomous_paper_bridge_sources import read_bridge_source
from .persistent_paper_decisions import continue_paper_account


def _proposals(request, source):
    weights = source["selected_target"]["weights"]
    evidence = {row["symbol"]: row["references"] for row in request["proposal"]["evidence"]}
    if set(evidence) != set(weights):
        raise ValueError("bridge evidence must cover exactly the selected autonomous target symbols")
    mandate, policy = request["mandate"], request["proposal"]
    return [{"proposal_id": "autonomous-" + source["selected_target_sha256"][:24] + "-" + symbol,
        **{key: mandate[key] for key in ("owner_id", "mandate_id", "account_id", "venue_id")},
        "instrument_id": "paper:" + symbol, "purpose": policy["purpose"], "available_at": request["as_of"],
        "horizon_seconds": policy["horizon_seconds"], "target_weight": weight,
        "priority": policy["priority"], "evidence": evidence[symbol]} for symbol, weight in sorted(weights.items())]


def autonomous_paper_account_bridge(root, request, *, autonomous_root, evidence_root, store="demo"):
    """Use verified policy allocations, current evidence/books and actual persistent paper balances.

    Historical native fills, amounts and balances are never posted to this account.
    The explicit mapping is a research policy choice, not venue or funding authority.
    """
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
        source = read_bridge_source(autonomous_root, request, store)
        decision = decision_shell(request)
        decision["proposals"] = _proposals(request, source)
        validate_decision(decision)
        return continue_paper_account(root, decision, evidence_root=evidence_root, store=store,
                                     consumed_at=now_utc(), source_context=source)
