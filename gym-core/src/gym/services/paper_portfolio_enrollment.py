"""Reciprocal, immutable enrollment of an explicitly declared local PAPER group."""

import json

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import fields, instant
from ..domain.model import iso, now_utc
from ..domain.paper_account_transfers import require_settled_account
from ..domain.persistent_paper import FAMILY
from ..domain.portfolio_risk_mandate import PortfolioRiskMandate
from ..domain.strategy import digest
from .persistent_paper_snapshots import account_scope
from .trading.account_twin import parse_portfolio_policy

SCHEMA = "tradinggym-paper-portfolio-enrollment/1"
RECORD = "PORTFOLIO_ENROLLMENT"
STATUS_SCHEMA = "tradinggym-paper-portfolio-status/1"
DISCOVERY_SCHEMA = "tradinggym-paper-portfolio-discovery/1"


def _canonical_request(request, refs):
    expansion = "previous_enrollment_sha256" in request
    fields(request, "schema owner_id mandate_id journal_refs members terms"
           + (" previous_enrollment_sha256" if expansion else ""))
    if expansion:
        digest_ref(request["previous_enrollment_sha256"], "previous enrollment")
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
    if expansion:
        body["previous_enrollment_sha256"] = request["previous_enrollment_sha256"]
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


def _expansion_predecessor(records, body, terms):
    present = {ref: record for ref, record in records.items() if record is not None}
    previous = _matching_body(list(present.values()))
    if previous is None or body["previous_enrollment_sha256"] != digest(previous):
        raise ValueError("portfolio expansion requires the exact predecessor digest")
    old_members = _membership(previous)
    old_refs = {ref for ref, _ in old_members}
    if set(present) != old_refs:
        raise ValueError("portfolio expansion requires every original counterpart and unenrolled new journals")
    new_members = _membership(body)
    if not old_members < new_members:
        raise ValueError("portfolio expansion must preserve every original member and add members")
    if any(ref in old_refs for ref, _ in new_members - old_members):
        raise ValueError("portfolio expansion may add accounts only from new journals")
    if any(instant(record["recorded_at"]) > terms.valid_from for record in present.values()):
        raise ValueError("portfolio expansion cannot precede the original policy publication")
    return previous


def _registration_predecessor(records, body, terms):
    expansion = "previous_enrollment_sha256" in body
    previous = (_expansion_predecessor(records, body, terms) if expansion
                else _matching_body(list(records.values())))
    if previous is None:
        if terms.supersedes is not None:
            raise ValueError("portfolio enrollment renewal requires its prior registration")
    elif ((not expansion and _membership(previous) != _membership(body))
          or terms.supersedes != previous["terms"]["mandate_id"]
          or terms.valid_from <= instant(previous["terms"]["valid_from"])):
        raise ValueError("portfolio enrollment renewal must preserve membership and advance its policy predecessor")
    return previous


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
    records = {ref: current_enrollment(registry, owner, mandate) for ref, registry in registries.items()}
    previous = _registration_predecessor(records, body, terms)
    if not terms.valid_from <= consumed_at < terms.expires_at:
        raise ValueError("portfolio enrollment policy is expired or not yet valid")
    states = _verify_registration(registries, refs, request, body, terms, risk)
    if previous is not None:
        _require_anchors(previous, states)
    for registry in registries.values():
        _append_enrollment(registry, body)
    return _receipt(body)


def enroll_paper_portfolio(root, request, *, peer_roots=(), store="demo"):
    """Atomically register, renew or explicitly expand a local PAPER group."""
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
    if (not registries or {ref for ref, _ in states} != registries.keys()
            or any(ref != digest(str((registry.root / "experiments.sqlite3").resolve()))
                   for ref, registry in registries.items())):
        raise ValueError("portfolio membership requires every state journal and its original path")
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
    if (not terms.valid_from <= at <= consumed_at < terms.expires_at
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


def _review_clock(due, at, *, immediate=False):
    ready = immediate or at >= due
    return {"due_at": iso(due), "status": "REVIEW_DUE" if ready else "WAIT_UNTIL_DUE",
            "next_review_at": iso(at if ready else due)}


def _financial_recovery_reviews(history, pending_fx, pending_income, at):
    """Resolve outstanding claims against already verified native action history."""
    from ..domain.accounting.cash_fx import CASH_FX_PREFIX, CashFXPhase, CashFXTerms
    from ..domain.accounting.investment_income import IncomeEvent, IncomePhase
    from ..domain.paper_financial_actions import SCHEMA as FINANCIAL_SCHEMA

    remaining = {row["sub_key"] for row in pending_fx} | set(pending_income)
    reviews = []
    if not remaining:
        return reviews
    for row in reversed(history):
        report = row["report"]
        if report.get("financial_action_schema") != FINANCIAL_SCHEMA:
            continue
        operation = report["operation"]
        if operation["type"] == CashFXPhase.EXECUTE.value:
            terms = CashFXTerms.from_body(operation["terms"])
            key, due, kind = CASH_FX_PREFIX + terms.conversion_id, terms.arrive_at, "FX_SETTLEMENT_REVIEW"
        elif operation["type"] == IncomePhase.ACCRUE.value:
            event = IncomeEvent.from_body(operation["terms"])
            key, due, kind = event.clearing_key, event.terms.due_at, "INCOME_CLOSURE_REVIEW"
        else:
            continue
        if key in remaining:
            reviews.append({"kind": kind, "operation_id": key, "origin_state_id": row["id"],
                            "origin_request_id": row["request_id"], **_review_clock(due, at)})
            remaining.remove(key)
            if not remaining:
                break
    if remaining:
        raise ValueError("outstanding claim lacks its verified financial origin")
    return sorted(reviews, key=lambda item: (instant(item["due_at"]), item["operation_id"]))


def _recovery_schedule(members, clearing, at):
    """A deterministic review queue, never a settlement or admission instruction."""
    from ..domain.paper_clearing_lifecycle import PENDING

    reviews, clearing_id = [], None
    if clearing is not None and clearing["status"] in PENDING:
        clearing_id = digest(clearing)
        reviews.append({"kind": "CLEARING_RECONCILIATION_REVIEW", "operation_id": clearing_id,
                        "clearing_id": clearing["clearing_id"], "clearing_status": clearing["status"],
                        **_review_clock(instant(clearing["origin"]["settlement_due_at"]), at,
                                        immediate=clearing["status"] != "PENDING")})
    for member in members:
        scope = {key: member[key] for key in ("journal_ref", "account_id", "state_id")}
        financial = member["financial_recovery_reviews"]
        reviews.extend({**scope, **review} for review in financial)
        known = {review["operation_id"] for review in financial}
        if clearing_id is not None:
            known.add(clearing_id)
        unresolved = sorted(set(member["pending_operation_ids"]) - known)
        other = {key: member[key] for key in ("pending_order_ids", "pending_treasury_movements", "reconciliation_breaks")}
        if unresolved or any(other.values()):
            reviews.append({**scope, **other, "kind": "MEMBER_RECOVERY_REVIEW", "operation_id": member["state_id"],
                            "unclassified_operation_ids": unresolved, "due_at": None,
                            "status": "REVIEW_DUE", "next_review_at": iso(at)})
    reviews.sort(key=lambda item: (instant(item["next_review_at"]), item["kind"],
                                   item.get("journal_ref", ""), item.get("account_id", ""), item["operation_id"]))
    return {"next_review_at": reviews[0]["next_review_at"] if reviews else None,
            "reviews": reviews, "execution_authorized": False}


def _supervision_member(registry, request, member, at):
    from ..domain.paper_financial_actions import pending_cash_fx, pending_income_claims
    from ..domain.persistent_paper import account_predecessor_cutoff
    from ..domain.persistent_paper_treasury import (
        require_trading_access,
        treasury_state,
    )
    from .paper_account_history import pending_account_operations, read_account_history
    from .paper_account_verification import verify_account_state

    key = member["account_id"]
    history = read_account_history(registry, key)
    if not history:
        raise ValueError("enrolled supervision member is not initialized")
    latest = history[-1]
    if (any(latest["opening_declaration"][name] != request[name] for name in ("owner_id", "mandate_id"))
            or account_predecessor_cutoff(latest) > at):
        raise ValueError("enrolled supervision member scope or clock differs")
    state = verify_account_state(latest, ancestor_heads=[
        row["financial_journal_snapshot"]["head"] for row in history[:-1]], registry=registry)
    account = state["report"]["account"]
    access = True
    try:
        require_trading_access(treasury_state(latest), at)
    except ValueError:
        access = False
    fx, income = pending_cash_fx(account["balances"]), pending_income_claims(account["balances"])
    return history, {"journal_ref": member["journal_ref"], "account_id": key,
        "state_id": state["state_id"], "revision": state["revision"], "financial_head": state["report"]["financial_head"],
        "pending_operation_ids": sorted(pending_account_operations(registry, key)),
        "pending_order_ids": state["pending_order_ids"], "pending_treasury_movements": state["pending_treasury_movements"],
        "pending_cash_fx": fx, "pending_income_claims": income,
        "financial_recovery_reviews": _financial_recovery_reviews(history, fx, income, at),
        "reconciliation_breaks": account["reconciliation_breaks"], "declared_trading_access_available": access}


def _member_recovery_status(members):
    if any(row["reconciliation_breaks"] for row in members):
        return "RECONCILIATION_REQUIRED"
    if any(row[name] for row in members for name in ("pending_operation_ids", "pending_order_ids",
            "pending_treasury_movements", "pending_cash_fx", "pending_income_claims")):
        return "RECOVERY_REQUIRED"
    return None


def _supervision_status(members, terms, at):
    recovery = _member_recovery_status(members)
    if recovery is not None:
        return recovery
    if at < terms.valid_from:
        return "POLICY_NOT_YET_VALID"
    if at >= terms.expires_at:
        return "POLICY_EXPIRED"
    if any(not row["declared_trading_access_available"] for row in members):
        return "WAIT_DECLARED_ACCESS"
    return "READY_FOR_ASSESSMENT"


def _inspect_group(registries, request, at):
    from .paper_account_history import (
        require_journal_portfolio_members,
        require_recorded_portfolio_members,
    )
    from .paper_clearing import verified_clearing_anchors
    from .paper_fx_batch import validate_batch_anchors
    from .paper_workspace import _verified_peer_pairs

    records = [current_enrollment(registry, request["owner_id"], request["mandate_id"]) for registry in registries.values()]
    body = _matching_body(records)
    if body is None or {row["journal_ref"] for row in body["members"]} != set(registries):
        raise ValueError("enrolled supervision requires all original counterpart journals")
    if any(instant(record["recorded_at"]) > at for record in records):
        raise ValueError("enrolled supervision clock precedes policy publication")
    terms, _ = _terms(body)
    for ref, registry in registries.items():
        require_journal_portfolio_members(registry, request["owner_id"], request["mandate_id"],
            (row["account_id"] for row in body["members"] if row["journal_ref"] == ref))
    histories, states, members = [], {}, []
    for member in body["members"]:
        ref = member["journal_ref"]
        history, projection = _supervision_member(registries[ref], request, member, at)
        histories.append((ref, history))
        states[ref, member["account_id"]] = set(history.identities)
        members.append(projection)
    _require_anchors(body, states)
    for ref, history in histories:
        require_recorded_portfolio_members(registries[ref], history, states)
    pairs = _verified_peer_pairs(registries, histories)
    fx_batch = validate_batch_anchors(registries, request, states)
    clearing = verified_clearing_anchors(registries, request, states)
    checkpoint = {"enrollment_sha256": digest(body), "members": [
        {key: row[key] for key in ("journal_ref", "account_id", "state_id", "pending_operation_ids")} for row in members],
        "cross_journal_pairs_verified": pairs, "fx_batch_receipt_sha256": fx_batch,
        "clearing_receipt_sha256": digest(clearing) if clearing is not None else None}
    identity = digest(checkpoint)
    if "expected_checkpoint_sha256" in request and request["expected_checkpoint_sha256"] != identity:
        raise ValueError("external portfolio checkpoint differs from current reciprocal member state")
    return {"schema": STATUS_SCHEMA, "status": _supervision_status(members, terms, at),
        "observed_at": iso(at), "owner_id": request["owner_id"], "mandate_id": request["mandate_id"],
        "enrollment_sha256": checkpoint["enrollment_sha256"], "policy_id": terms.mandate_id,
        "policy_valid_from": iso(terms.valid_from), "policy_expires_at": iso(terms.expires_at),
        "checkpoint_sha256": identity, "checkpoint": checkpoint, "members": members,
        "recovery_schedule": _recovery_schedule(members, clearing, at),
        "clearing": None if clearing is None else {"clearing_id": clearing["clearing_id"], "status": clearing["status"],
            "receipt_sha256": digest(clearing), "settlement_due_at": clearing["origin"]["settlement_due_at"]},
        "read_only": True, "atomic_admission": False, "funded_authority": False,
        "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}


def inspect_enrolled_portfolio(root, request, *, peer_roots=(), store="demo"):
    """Read the coherent enrolled group, including blocked or expired recovery states."""
    from .paper_workspace import _assessment_paths, read_paper_journals

    request = json.loads(json.dumps(request, allow_nan=False))
    fields(request, "schema owner_id mandate_id" + (" expected_checkpoint_sha256" if "expected_checkpoint_sha256" in request else ""))
    if request["schema"] != STATUS_SCHEMA:
        raise ValueError("explicit enrolled supervision schema required")
    for key in ("owner_id", "mandate_id"):
        identifier(request[key], key)
    if "expected_checkpoint_sha256" in request:
        digest_ref(request["expected_checkpoint_sha256"], "external portfolio checkpoint")
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    with read_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        return _inspect_group(registries, request, now_utc())


def _discovered_members(registries, request):
    from .paper_account_history import journal_portfolio_member_ids

    members = []
    for ref, registry in registries.items():
        owner, mandate = request["owner_id"], request["mandate_id"]
        if current_enrollment(registry, owner, mandate) is not None:
            raise ValueError("portfolio already enrolled; use paper-portfolio-status with all counterpart journals")
        ids = journal_portfolio_member_ids(registry, owner, mandate)
        if not ids:
            raise ValueError("each supplied journal must contain a matching initialized account")
        members.extend({"journal_ref": ref, "account_id": key} for key in ids)
    if len(members) > 8 or len({row["account_id"] for row in members}) != len(members):
        raise ValueError("portfolio discovery requires at most eight distinct account identities across journals")
    return members


def _discover_group(registries, request, at):
    from .paper_account_history import require_recorded_portfolio_members
    from .paper_clearing import verified_clearing_anchors
    from .paper_fx_batch import validate_batch_anchors
    from .paper_workspace import _verified_peer_pairs

    refs = list(registries)
    histories, states, projections, candidates = [], {}, [], []
    for member in _discovered_members(registries, request):
        ref, key = member["journal_ref"], member["account_id"]
        history, projection = _supervision_member(registries[ref], request, member, at)
        histories.append((ref, history))
        states[ref, key] = set(history.identities)
        projections.append(projection)
        candidates.append({"journal_index": refs.index(ref), "account_id": key,
                           "expected_state_id": projection["state_id"]})
    for ref, history in histories:
        require_recorded_portfolio_members(registries[ref], history, states)
    pairs = _verified_peer_pairs(registries, histories)
    if validate_batch_anchors(registries, request, states) is not None or verified_clearing_anchors(registries, request, states) is not None:
        raise ValueError("previously enrolled portfolio receipts require the original enrollment")
    membership = {"owner_id": request["owner_id"], "mandate_id": request["mandate_id"],
                  "journal_refs": refs, "members": candidates}
    return {"schema": DISCOVERY_SCHEMA, **membership, "membership_sha256": digest(membership),
            "status": _member_recovery_status(projections) or (
                "CANDIDATES_DISCOVERED" if len(candidates) >= 2 else "INSUFFICIENT_MEMBERS"),
            "observed_at": iso(at), "account_status": projections, "cross_journal_pairs_verified": pairs,
            "read_only": True, "supplied_journal_membership_verified": True,
            "complete_portfolio_membership_verified": False, "owner_authenticated": False,
            "enrollment_registered": False, "atomic_admission": False, "funded_authority": False}


def discover_paper_portfolio(root, request, *, peer_roots=(), store="demo"):
    """Read canonical unenrolled membership within explicitly supplied existing journals."""
    from .paper_workspace import _assessment_paths, read_paper_journals

    request = json.loads(json.dumps(request, allow_nan=False))
    fields(request, "schema owner_id mandate_id")
    if request["schema"] != DISCOVERY_SCHEMA:
        raise ValueError("explicit portfolio discovery schema required")
    for key in ("owner_id", "mandate_id"):
        identifier(request[key], key)
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    with read_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        return _discover_group(registries, request, now_utc())
