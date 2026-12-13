"""Reciprocal, immutable enrollment of an explicitly declared local PAPER group."""

import json

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import fields, instant
from ..domain.model import now_utc
from ..domain.paper_account_transfers import require_settled_account
from ..domain.persistent_paper import FAMILY
from ..domain.portfolio_risk_mandate import PortfolioRiskMandate
from ..domain.strategy import digest
from .persistent_paper_snapshots import account_scope
from .trading.account_twin import parse_portfolio_policy

SCHEMA = "tradinggym-paper-portfolio-enrollment/1"
RECORD = "PORTFOLIO_ENROLLMENT"


def _canonical_request(request, refs):
    fields(request, "schema owner_id mandate_id journal_refs members terms")
    if (request["schema"] != SCHEMA or len(json.dumps(request, allow_nan=False).encode()) > 256 * 1024
            or request["journal_refs"] != refs or not 1 <= len(refs) <= 8):
        raise ValueError("enrollment requires one to eight explicitly bound journals")
    for key in ("owner_id", "mandate_id"):
        identifier(request[key], key)
    members = request["members"]
    if type(members) is not list or not 2 <= len(members) <= 8:
        raise ValueError("enrollment requires two to eight distinct accounts")
    normalized = []
    for member in members:
        fields(member, "journal_index account_id expected_state_id")
        index = member["journal_index"]
        if type(index) is not int or not 0 <= index < len(refs):
            raise ValueError("invalid enrollment journal index")
        identifier(member["account_id"], "enrollment account")
        digest_ref(member["expected_state_id"], "enrollment state")
        normalized.append({"journal_ref": refs[index], "account_id": member["account_id"],
                           "expected_state_id": member["expected_state_id"]})
    if (len({row["account_id"] for row in normalized}) != len(normalized)
            or {row["journal_ref"] for row in normalized} != set(refs)):
        raise ValueError("enrollment requires unique accounts in every declared journal")
    body = {key: request[key] for key in ("schema", "owner_id", "mandate_id", "terms")}
    body["members"] = sorted(normalized, key=lambda row: (row["journal_ref"], row["account_id"]))
    _terms(body)
    return body


def _terms(body):
    terms = PortfolioRiskMandate.from_body(body["terms"])
    risk = parse_portfolio_policy({**terms.policy.body(), "minimum_quote_proceeds": "0"})
    if set(terms.scopes) != {account_scope(member["account_id"]) for member in body["members"]}:
        raise ValueError("enrollment risk terms must cover exactly the declared PAPER members")
    return terms, risk


def _record(registry, owner_id, mandate_id, policy_id=None, *, before_seq=None):
    sql = ("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
           "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
           "AND json_extract(body,'$.enrollment.owner_id')=? AND json_extract(body,'$.enrollment.mandate_id')=?")
    params = (FAMILY, RECORD, registry.store, owner_id, mandate_id)
    if policy_id is not None:
        sql += " AND json_extract(body,'$.enrollment.terms.mandate_id')=?"
        params += (policy_id,)
    if before_seq is not None:
        sql += " AND seq<?"
        params += (before_seq,)
    rows = registry.event_query(sql + " ORDER BY seq DESC LIMIT 2", params).fetchall()
    if not rows:
        return None
    if policy_id is not None and len(rows) != 1:
        raise ValueError("duplicate portfolio enrollment policy identity")
    record = registry.read_record(*rows[0])
    body = record["enrollment"]
    ref = digest(str((registry.root / "experiments.sqlite3").resolve()))
    if (record.get("enrollment_sha256") != digest(body) or record.get("funded_authority") is not False
            or body["schema"] != SCHEMA or ref not in {row["journal_ref"] for row in body["members"]}):
        raise ValueError("invalid portfolio enrollment journal binding")
    return record


def current_enrollment(registry, owner_id, mandate_id):
    return _record(registry, owner_id, mandate_id)


def require_unenrolled_cash_instruction(registry, owner_id, mandate_id, *, before_seq=None):
    """New cash instructions for an enrolled group require coordinated assessment."""
    if _record(registry, owner_id, mandate_id, before_seq=before_seq) is not None:
        raise ValueError("enrolled portfolio requires guarded group cash execution")


def _matching_body(records):
    if not any(record is not None for record in records):
        return None
    if any(record is None for record in records):
        raise ValueError("portfolio enrollment counterpart is missing")
    body = records[0]["enrollment"]
    if any(record["enrollment"] != body for record in records):
        raise ValueError("portfolio enrollment counterparts disagree")
    return body


def _membership(body):
    return {(row["journal_ref"], row["account_id"]) for row in body["members"]}


def _receipt(body):
    return {"schema": SCHEMA, "registered": True, "enrollment_sha256": digest(body),
            "journal_refs": sorted({row["journal_ref"] for row in body["members"]}),
            "policy_id": body["terms"]["mandate_id"], "funded_authority": False}


def _append_enrollment(registry, body):
    return registry.append("EXPERIMENT", None, {"family": FAMILY, "record_type": RECORD,
        "enrollment": body, "enrollment_sha256": digest(body), "funded_authority": False})


def _verify_registration(registries, refs, request, body, terms, risk):
    from .paper_account_history import (
        require_journal_portfolio_members,
        require_recorded_portfolio_members,
    )
    from .paper_clearing import validate_clearing_anchors
    from .paper_fx_batch import validate_batch_anchors
    from .paper_workspace import (
        _assessment_cash_policy,
        _assessment_state,
        _verified_peer_pairs,
    )

    histories, states = [], {}
    for index, ref in enumerate(refs):
        require_journal_portfolio_members(registries[ref], body["owner_id"], body["mandate_id"],
            (member["account_id"] for member in request["members"] if member["journal_index"] == index))
    for member in request["members"]:
        ref = refs[member["journal_index"]]
        history, _, native = _assessment_state(registries[ref], member, request, terms.valid_from)
        require_settled_account(history[-1])
        _assessment_cash_policy(history[-1]["opening_declaration"], native, risk.policy)
        histories.append((ref, history))
        states[ref, member["account_id"]] = set(history.identities)
    for ref, history in histories:
        require_recorded_portfolio_members(registries[ref], history, states)
    _verified_peer_pairs(registries, histories)
    validate_batch_anchors(registries, request, states)
    validate_clearing_anchors(registries, request, states)
    return states


def _register(registries, refs, request, body, consumed_at):
    owner, mandate = body["owner_id"], body["mandate_id"]
    terms, risk = _terms(body)
    existing = _matching_body([_record(registry, owner, mandate, terms.mandate_id)
                               for registry in registries.values()])
    if existing is not None:
        if existing != body:
            raise ValueError("portfolio enrollment identity is bound to different inputs")
        return _receipt(body)
    previous = _matching_body([current_enrollment(registry, owner, mandate) for registry in registries.values()])
    if previous is None:
        if terms.supersedes is not None:
            raise ValueError("portfolio enrollment renewal requires its prior registration")
    elif (_membership(previous) != _membership(body) or terms.supersedes != previous["terms"]["mandate_id"]
          or terms.valid_from <= instant(previous["terms"]["valid_from"])):
        raise ValueError("portfolio enrollment renewal must preserve membership and advance its policy predecessor")
    if not terms.valid_from <= consumed_at < terms.expires_at:
        raise ValueError("portfolio enrollment policy is expired or not yet valid")
    states = _verify_registration(registries, refs, request, body, terms, risk)
    if previous is not None:
        _require_anchors(previous, states)
    for registry in registries.values():
        _append_enrollment(registry, body)
    return _receipt(body)


def enroll_paper_portfolio(root, request, *, peer_roots=(), store="demo"):
    """Atomically register a fixed local group and its expiring risk policy."""
    from .paper_account_transfers import atomic_paper_journals
    from .paper_workspace import _assessment_paths

    request = json.loads(json.dumps(request, allow_nan=False))
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    body = _canonical_request(request, refs)
    with atomic_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        return _register(registries, refs, request, body, now_utc())


def _require_anchors(body, states):
    for member in body["members"]:
        key = (member["journal_ref"], member["account_id"])
        if member["expected_state_id"] not in states[key]:
            raise ValueError("enrolled portfolio member history omits its registered state")


def validate_enrolled_portfolio(registries, request, states, risk, consumed_at):
    """If any participant is enrolled, require every reciprocal policy and state anchor."""
    records = [current_enrollment(registry, request["owner_id"], request["mandate_id"])
               for registry in registries.values()]
    body = _matching_body(records)
    if body is None:
        return None
    terms, registered_risk = _terms(body)
    if _membership(body) != states.keys():
        raise ValueError("enrolled portfolio requires exactly its registered journal/account membership")
    if risk.body() != registered_risk.body():
        raise ValueError("enrolled portfolio requires its exact registered risk policy")
    at = instant(request["as_of"])
    if (not all(terms.valid_from <= clock < terms.expires_at for clock in (at, consumed_at))
            or any(instant(record["recorded_at"]) > at for record in records)):
        raise ValueError("enrolled portfolio policy is expired, future or not yet recorded")
    _require_anchors(body, states)
    return digest(body)


def verify_historical_enrollment(registry, request, proof, consumed_at, *, before_seq):
    """Bind a committed guarded effect to the preceding local enrolled policy."""
    record = _record(registry, request["owner_id"], request["mandate_id"], before_seq=before_seq)
    if record is None:
        raise ValueError("portfolio guard lacks its preceding local enrollment")
    body, at = record["enrollment"], instant(request["as_of"])
    terms, risk = _terms(body)
    guard = request["portfolio_guard"]
    members = {(guard["journal_refs"][member["journal_index"]], member["account_id"]) for member in guard["members"]}
    if (proof.get("enrollment_sha256") != digest(body) or members != _membership(body)
            or parse_portfolio_policy(guard["risk"]).body() != risk.body()
            or instant(record["recorded_at"]) > at
            or not terms.valid_from <= at <= consumed_at < terms.expires_at):
        raise ValueError("portfolio guard differs from its historical enrolled policy")


def verify_single_cash_guard(registry, request, previous, report, consumed_at, *, before_seq):
    """Verify a local guarded cash proof against its immutable preceding state and policy."""
    guard, proof = request.get("portfolio_guard"), report.get("portfolio_guard")
    if guard is None:
        if "portfolio_guard" in report:
            raise ValueError("unguarded cash instruction cannot invent portfolio authorization")
        return None
    if (type(proof) is not dict or proof.get("guard_sha256") != digest(guard)
            or proof.get("allowed") is not True or proof.get("atomic_local_publication") is not True
            or proof.get("funded_authority") is not False or proof.get("journal_refs") != guard["journal_refs"]
            or proof.get("members") != guard["members"] or proof.get("financial_head") != report["financial_head"]
            or not any(row["journal_index"] == 0 and row["account_id"] == previous["account_id"]
                       and row["expected_state_id"] == previous["id"] for row in guard["members"])):
        raise ValueError("cash portfolio guard proof differs from its registered action")
    verify_historical_enrollment(registry, request, proof, consumed_at, before_seq=before_seq)
    return proof
