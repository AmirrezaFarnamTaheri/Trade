"""An explicit mapping from a frozen allocation record to a fresh paper decision."""

import copy
import json

from .decision_contracts import digest_ref, identifier
from .decision_workflow import integer
from .market_models import fields, instant
from .persistent_paper import SCHEMA as DECISION_SCHEMA
from .persistent_paper import validate_decision

SCHEMA = "tradinggym-autonomous-paper-account-bridge/1"
EXECUTION_POLICY = "FRESH_BOOK_QUOTE_FEE_BUY_CEIL_SELL_FLOOR"
TARGET_SEMANTICS = "POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"


def decision_shell(value):
    result = copy.deepcopy({key: value[key] for key in ("request_id", "environment", "simulation", "as_of", "expires_at",
        "mandate", "markets", "expected_account_revision")})
    result.update(schema=DECISION_SCHEMA, proposals=[])
    return result


def validate_request(value):
    fields(value, "schema request_id environment simulation as_of expires_at mandate markets expected_account_revision "
           "source mapping proposal")
    if value["schema"] != SCHEMA or len(json.dumps(value, allow_nan=False).encode()) > 256 * 1024:
        raise ValueError("a bounded autonomous paper account bridge request is required")
    validate_decision(decision_shell(value))
    source = value["source"]
    fields(source, "registration_id result_id report_sha256 account_id venue_id target_at max_target_age_seconds")
    for key in ("registration_id", "result_id", "report_sha256"):
        digest_ref(source[key], key)
    identifier(source["account_id"], "autonomous account ID")
    if source["venue_id"] not in ("wallex", "nobitex"):
        raise ValueError("an explicit supported autonomous source venue is required")
    instant(source["target_at"])
    integer(source["max_target_age_seconds"], "target age", 1, 31 * 86400)
    mapping = value["mapping"]
    fields(mapping, "source_venue_id target_venue_id execution_policy target_semantics")
    if (mapping["source_venue_id"] != source["venue_id"] or mapping["target_venue_id"] != "paper"
            or mapping["execution_policy"] != EXECUTION_POLICY or mapping["target_semantics"] != TARGET_SEMANTICS):
        raise ValueError("explicit source-venue, allocation and canonical execution mapping required")
    proposal = value["proposal"]
    fields(proposal, "purpose horizon_seconds priority evidence")
    integer(proposal["priority"], "proposal priority", 1, 8)
    mandate = value["mandate"]
    if proposal["purpose"] not in mandate["allowed_purposes"]:
        raise ValueError("bridge proposal purpose is outside its mandate")
    integer(proposal["horizon_seconds"], "proposal horizon", mandate["min_horizon_seconds"], mandate["max_horizon_seconds"])
    evidence = proposal["evidence"]
    if type(evidence) is not list or not 1 <= len(evidence) <= 2:
        raise ValueError("one or two symbol-specific native evidence mappings required")
    seen = set()
    for row in evidence:
        fields(row, "symbol references")
        if type(row["symbol"]) is not str or row["symbol"] in seen:
            raise ValueError("bridge evidence symbol mapping must be distinct")
        seen.add(row["symbol"])
