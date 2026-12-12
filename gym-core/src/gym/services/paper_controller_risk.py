"""Apply operator-declared risk windows through the canonical account transaction."""

from datetime import timedelta

from ..domain.model import iso
from ..domain.paper_controller import risk_schedule, scheduled_risk_at
from ..domain.paper_financial_actions import REGISTER_RISK, SCHEMA
from ..domain.strategy import digest
from .experiment_registry import ExperimentRegistry
from .paper_account_history import read_account_history
from .paper_financial_actions import apply_paper_financial_action
from .persistent_paper import read_paper_account


def scheduled_risk_request_id(plan, mandate_id):
    return "controller-risk-" + digest({"plan": plan["id"], "mandate": mandate_id})[:48]


def require_native_seed_lineage(registry, plan, state_id, revision):
    """Only this plan's exact risk publications may advance the first source seed."""
    request = plan["request"]
    seed = request["native_producer"]
    history = read_account_history(registry, request["account_id"])
    start = seed["expected_account_revision"]
    if (not 1 <= start <= revision <= len(history)
            or history[start - 1]["id"] != seed["expected_account_state_id"]
            or history[revision - 1]["id"] != state_id):
        raise ValueError("native seed must identify its canonical account predecessor")
    allowed = {scheduled_risk_request_id(plan, row.mandate_id):
               {"type": REGISTER_RISK, "terms": row.body()} for row in risk_schedule(request)}
    for index in range(start, revision):
        row = history[index]
        if row["request_id"] not in allowed or row["report"].get("operation") != allowed[row["request_id"]]:
            raise ValueError("native seed cannot cross unrelated account revisions")


def ensure_scheduled_risk(root, plan, at, *, store, bind_seed=False):
    """Enroll or renew once before acquisition, without manufacturing new marks or clocks."""
    request = plan["request"]
    mandate = scheduled_risk_at(request, at)
    if mandate is None:
        return {"state": "NO_CURRENT_DECLARED_POLICY", "funded_authority": False}
    account = read_paper_account(root, request["account_id"], store=store)
    if bind_seed:
        with ExperimentRegistry(root, store=store) as registry:
            require_native_seed_lineage(registry, plan, account["state_id"], account["revision"])
    current = account["report"]["account"].get("portfolio_risk_mandate")
    applied = False
    if current != mandate.body():
        previous_id = current["mandate_id"] if current is not None else None
        if previous_id != mandate.supersedes:
            raise ValueError("controller risk policy cannot skip or replace its declared predecessor")
        predecessor = next((row for row in risk_schedule(request) if row.mandate_id == previous_id), None)
        if predecessor is not None and current != predecessor.body():
            raise ValueError("controller risk predecessor differs from its declared schedule")
        # Financial instructions use the original validity start, not a refreshed
        # observation time. The existing journal refuses retroactive publication.
        action = {"schema": SCHEMA, "request_id": scheduled_risk_request_id(plan, mandate.mandate_id),
                  **{key: request[key] for key in ("owner_id", "mandate_id", "account_id")},
                  "expected_account_revision": account["revision"], "as_of": iso(mandate.valid_from),
                  "expires_at": iso(min(mandate.expires_at, mandate.valid_from + timedelta(hours=1))),
                  "operation": {"type": REGISTER_RISK, "terms": mandate.body()}}
        account = apply_paper_financial_action(root, action, store=store)
        if account["report"]["account"].get("portfolio_risk_mandate") != mandate.body():
            raise ValueError("scheduled risk publication differs from its declared policy")
        applied = True
    return {"state": "POLICY_CURRENT", "mandate_id": mandate.mandate_id,
            "valid_from": iso(mandate.valid_from), "expires_at": iso(mandate.expires_at),
            "observed_account_state_id": account["state_id"], "observed_account_revision": account["revision"],
            "applied": applied, "funded_authority": False}
