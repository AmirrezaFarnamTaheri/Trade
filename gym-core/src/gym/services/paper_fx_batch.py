"""Atomic FX allocation across a fixed, enrolled group of PAPER accounts."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.accounting.cash_fx import CashFXPhase
from ..domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
from ..domain.decision_contracts import identifier
from ..domain.market_models import fields
from ..domain.model import iso
from ..domain.paper_financial_actions import validate_request
from ..domain.paper_order_actions import validate_portfolio_guard
from ..domain.persistent_paper import FAMILY
from ..domain.portfolio.paper_sizing import (
    cash_allocation_no_trade,
    cash_allocation_targets,
    cash_choice_count,
    choose_cash_alternatives,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from . import paper_financial_actions as financial
from .paper_account_transfers import atomic_paper_journals
from .paper_financial_records import instruction_identity, require_unused_quote
from .paper_workspace import (
    _assessment_cash_policy,
    _assessment_paths,
    prepare_enrolled_cash_guard,
    read_paper_journals,
)
from .persistent_paper_snapshots import account_scope, restore_journal
from .trading.account_twin import risk_bounds

SCHEMA = "tradinggym-paper-fx-batch/1"
PLAN_SCHEMA = "tradinggym-paper-fx-plan/1"
RECORD = "PAPER_FX_BATCH_RESULT"


def _local_guard(guard, index):
    refs = guard["journal_refs"]
    indices = [index, *(i for i in range(len(refs)) if i != index)]
    return {**guard, "journal_refs": [refs[i] for i in indices],
            "members": [{**row, "journal_index": indices.index(row["journal_index"])} for row in guard["members"]]}


def _validate_action_choices(actions, *, planning):
    counts = Counter(request["account_id"] for request in actions)
    if planning:
        cash_choice_count(counts.values())
        if len({request["request_id"] for request in actions}) != len(actions):
            raise ValueError("FX allocation requires distinct candidate request identities")
    elif len(counts) != len(actions):
        raise ValueError("FX batch requires distinct account conversions")
    quotes = {}
    for request in actions:
        terms = request["operation"]["terms"]
        ref = terms["quote_evidence_ref"]
        # The same finite quote can offer alternative sizes to one account.
        # Its denomination, rate, capacity, fees, rights and clocks must agree.
        binding = (request["account_id"], {key: value for key, value in terms.items()
                   if key not in ("conversion_id", "source_quanta")})
        if ref in quotes and (not planning or quotes[ref] != binding):
            raise ValueError("FX batch requires distinct quote evidence references across accounts or differing quote terms")
        quotes[ref] = binding


def _actions(packet, refs, *, planning=False, planning_anchor=None):
    if planning_anchor is not None and not planning:
        raise ValueError("a preserved guard anchor is only valid during planning")
    fields(packet, "schema request_id portfolio_guard actions")
    if packet["schema"] != SCHEMA or len(json.dumps(packet, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("a bounded PAPER FX batch is required")
    identifier(packet["request_id"], "FX batch request")
    actions, guard = packet["actions"], packet["portfolio_guard"]
    minimum, maximum = (1, 16) if planning else (2, 8)
    if type(actions) is not list or not minimum <= len(actions) <= maximum:
        raise ValueError(f"FX allocation requires {minimum} to {maximum} conversion candidates")
    for request in actions:
        validate_request(request)
        if request["operation"]["type"] != CashFXPhase.EXECUTE.value or "portfolio_guard" in request:
            raise ValueError("FX batch accepts only new native FX execution instructions without individual guards")
    first = actions[0]
    validate_portfolio_guard(guard, first["account_id"] if planning_anchor is None else planning_anchor)
    if guard["journal_refs"] != refs:
        raise ValueError("portfolio guard journal path binding differs")
    if any(any(request[key] != first[key] for key in ("owner_id", "mandate_id", "as_of")) for request in actions):
        raise ValueError("FX batch requires one owner, mandate and execution cutoff")
    _validate_action_choices(actions, planning=planning)
    membership = {row["account_id"]: row["journal_index"] for row in guard["members"]}
    localized = []
    for request in actions:
        index = membership.get(request["account_id"])
        if index is None:
            raise ValueError("FX batch account is outside the declared portfolio")
        local = {**request, "portfolio_guard": _local_guard(guard, index)}
        localized.append((refs[index], local, validate_request(local)))
    return localized


def _receipt(registry, owner, mandate, *, request_id=None, identity=None):
    sql = ("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
           "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
           "AND json_extract(body,'$.batch.owner_id')=? AND json_extract(body,'$.batch.mandate_id')=?")
    params = (FAMILY, RECORD, registry.store, owner, mandate)
    if request_id is not None:
        sql += " AND json_extract(body,'$.batch.request_id')=?"
        params += (request_id,)
    if identity is not None:
        sql += " AND json_extract(body,'$.batch.batch_sha256')=?"
        params += (identity,)
    rows = registry.event_query(sql + " ORDER BY seq DESC LIMIT 2", params).fetchall()
    if not rows:
        return None
    if (request_id is not None or identity is not None) and len(rows) != 1:
        raise ValueError("duplicate FX batch receipt identity")
    record = registry.read_record(*rows[0])
    body = record["batch"]
    ref = digest(str((registry.root / "experiments.sqlite3").resolve()))
    if (body["schema"] != SCHEMA or record.get("funded_authority") is not False
            or ref not in body["journal_refs"] or record.get("batch_receipt_sha256") != digest(body)):
        raise ValueError("invalid FX batch receipt journal binding")
    return body


def _reciprocal(registries, request, **lookup):
    records = [_receipt(registry, request["owner_id"], request["mandate_id"], **lookup)
               for registry in registries.values()]
    if all(record is None for record in records):
        return None
    if any(record is None for record in records):
        raise ValueError("FX batch receipt counterpart is missing")
    if any(record != records[0] for record in records):
        raise ValueError("FX batch receipt counterparts disagree")
    return records[0]


def validate_batch_anchors(registries, request, member_states):
    """A surviving group must retain the most recent batch's reciprocal state anchors."""
    body = _reciprocal(registries, request)
    if body is None:
        return
    anchors = {(row["journal_ref"], row["account_id"]): row["state_id"] for row in body["members"]}
    if set(body["journal_refs"]) != set(registries) or anchors.keys() != member_states.keys():
        raise ValueError("FX batch receipt membership differs")
    if any(state_id not in member_states[key] for key, state_id in anchors.items()):
        raise ValueError("FX batch history omits a previously observed member state")
    return digest(body)


def _leg_binding(ref, registration, state):
    return {"journal_ref": ref, "account_id": state["account_id"], "registration_id": registration["id"],
            "request_sha256": registration["request_sha256"], "state_id": state["id"],
            "proof_sha256": digest(state["report"]["portfolio_guard"])}


def verify_batch_leg(registry, registration, state):
    proof, request = state["report"]["portfolio_guard"], registration["request"]
    body = _receipt(registry, request["owner_id"], request["mandate_id"], identity=proof["fx_batch_sha256"])
    ref = digest(str((registry.root / "experiments.sqlite3").resolve()))
    binding = _leg_binding(ref, registration, state)
    if body is None or ref != proof["journal_refs"][0] or binding not in body["legs"]:
        raise ValueError("FX batch leg lacks its local atomic completion receipt")


def _prepare_candidates(registries, actions, assessment, consumed, *, planning=False):
    risk = assessment[0]
    effects, post_states = [], {}
    for ref, request, terms in actions:
        registry = registries[ref]
        if financial._existing(registry, request) is not None:
            raise ValueError("FX batch leg is already registered outside this batch identity")
        for peer in registries.values():
            require_unused_quote(peer, request)
        previous = financial._predecessor(registry, request, terms, consumed)
        identity = instruction_identity(request, registry.store)
        effect = financial._apply_native(previous, request, terms, identity)
        with TemporaryDirectory(prefix="tradinggym-fx-batch-") as temporary:
            native = restore_journal(effect[0], request["account_id"], Path(temporary) / "financial.sqlite3")
        if native.reconciliation_breaks:
            raise ValueError("FX batch cannot authorize an unreconciled cash effect")
        _assessment_cash_policy(previous["opening_declaration"], native, risk.policy)
        scope = account_scope(request["account_id"])
        state = (native.balances, native.orders)
        if planning:
            post_states.setdefault(scope, {})[request["request_id"]] = state
        else:
            post_states[scope] = state
            effects.append((ref, request, identity, previous, effect))
    return effects, post_states


def _prepare_effects(registries, actions, assessment, consumed):
    effects, post_states = _prepare_candidates(registries, actions, assessment, consumed)
    risk, _, inputs, _, _ = assessment
    result = risk.policy.assess_cash_batch(inputs, post_states)
    if not result.allowed:
        raise ValueError(result.reason)
    return effects, result


def _response(registries, actions, body):
    states = {}
    for ref, request, _ in actions:
        registry = registries[ref]
        registration = financial._existing(registry, request)
        if registration is None or registration["request"] != request:
            raise ValueError("FX batch receipt lacks its original leg registration")
        state = financial._saved_response(registry, registration)
        if not any(row["state_id"] == state["state_id"] and row["registration_id"] == registration["id"]
                   for row in body["legs"]):
            raise ValueError("FX batch receipt differs from its leg result")
        states[request["account_id"]] = state
    return {"schema": SCHEMA, "batch_sha256": body["batch_sha256"], "states": states, "funded_authority": False}


def _execute(registries, refs, packet, actions, identity):
    first = actions[0][1]
    existing = _reciprocal(registries, first, request_id=packet["request_id"])
    if existing is not None:
        if existing["batch_sha256"] != identity:
            raise ValueError("FX batch identity is bound to different inputs")
        return _response(registries, actions, existing)
    consumed = financial.now_utc()
    assessment = prepare_enrolled_cash_guard(registries, refs, first, consumed_at=consumed)
    effects, result = _prepare_effects(registries, actions, assessment, consumed)
    _, histories, _, enrollment, pairs = assessment
    anchors = {(ref, history[-1]["account_id"]): history[-1]["id"] for ref, history in histories}
    legs = []
    for ref, request, leg_identity, previous, effect in effects:
        guard = request["portfolio_guard"]
        proof = {"guard_sha256": digest(guard), "journal_refs": guard["journal_refs"], "members": guard["members"],
                 "enrollment_sha256": enrollment, "financial_head": effect[0]["head"], "allowed": True,
                 "reason": result.reason, "bounds": risk_bounds(result), "cross_journal_pairs_verified": pairs,
                 "atomic_local_publication": True, "funded_authority": False, "fx_batch_sha256": identity,
                 "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}
        registration, state = financial.publish_financial_effect(registries[ref], request, leg_identity, consumed,
                                                           previous, effect, {"portfolio_guard": proof})
        anchors[ref, state["account_id"]] = state["id"]
        legs.append(_leg_binding(ref, registration, state))
    body = {"schema": SCHEMA, "request_id": packet["request_id"], "batch_sha256": identity,
            "owner_id": first["owner_id"], "mandate_id": first["mandate_id"], "journal_refs": refs,
            "members": [{"journal_ref": ref, "account_id": account, "state_id": state}
                        for (ref, account), state in sorted(anchors.items())], "legs": legs}
    for registry in registries.values():
        registry.append("RESULT", None, {"family": FAMILY, "record_type": RECORD, "batch": body,
                                        "batch_receipt_sha256": digest(body), "funded_authority": False})
    return _response(registries, actions, body)


def apply_paper_fx_batch(root, packet, *, peer_roots=(), store="demo"):
    """Publish two to eight independently funded conversions, or none of them."""
    packet = json.loads(json.dumps(packet, allow_nan=False))
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    actions = _actions(packet, refs)
    identity = digest({"request": packet, "store": store})
    with atomic_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        return _execute(registries, refs, packet, actions, identity)


def _execution_packet(packet, selected):
    chosen = [request for request in packet["actions"] if request["request_id"] in selected]
    if not chosen:
        return None
    guard = packet["portfolio_guard"]
    primary = next(row["journal_index"] for row in guard["members"] if row["account_id"] == chosen[0]["account_id"])
    local = _local_guard(guard, primary)
    if len(chosen) == 1:
        return {"command": "paper-financial-action", "journal_refs": local["journal_refs"],
                "request": {**chosen[0], "portfolio_guard": local}}
    return {"command": "paper-fx-batch", "journal_refs": local["journal_refs"],
            "request": {"schema": SCHEMA, "request_id": packet["request_id"], "portfolio_guard": local, "actions": chosen}}


def _size_plan_candidates(batch, actions, targets, inputs):
    if type(targets) is not dict or not targets.keys() <= {row[1]["request_id"] for row in actions}:
        raise ValueError("FX sizing targets must bind known candidate request identities")
    sized, audit = {}, {}
    for _, request, terms in actions:
        key = request["request_id"]
        if key not in targets:
            continue
        target = targets[key]
        if (type(target) is not str or not 1 <= len(target) <= 31 or not target.isascii()
                or not target.isdecimal() or str(int(target)) != target or int(target) <= 0):
            raise ValueError("destination credit targets require canonical positive integer quanta strings")
        balances, _ = inputs[account_scope(request["account_id"])]
        available = dict(balances).get(LedgerAccount(terms.source_scale, AccountClass.ASSET_AVAILABLE), 0)
        quote = terms.size_for_credit(int(target), available_source_quanta=available, at=terms.send_at)
        sized[key] = quote.body()
        audit[key] = {"destination_asset": quote.destination_scale.asset, "target_credit_quanta": target,
                      "destination_credit_quanta": str(quote.destination_credit_quanta),
                      "source_asset": quote.source_scale.asset, "source_quanta": str(quote.source_quanta),
                      "source_debit_quanta": str(quote.source_debit_quanta)}
    return {**batch, "actions": [{**request, "operation": {**request["operation"], "terms": sized[request["request_id"]]}}
                                if request["request_id"] in sized else request for request in batch["actions"]]}, audit


def _gap_limit(value, policy, scale):
    return min(10**31, max(0, value * 10**scale.atomic_exponent // policy.mark(scale.asset)))


def _gap_audit(terms, quote, debit, credit):
    row = {"source_asset": terms.source_scale.asset, "destination_asset": terms.destination_scale.asset,
           "source_debit_limit_quanta": str(debit), "destination_credit_limit_quanta": str(credit),
           "status": "NO_FEASIBLE_GAP" if quote is None else "SIZED"}
    if quote is not None:
        row.update(source_quanta=str(quote.source_quanta), source_debit_quanta=str(quote.source_debit_quanta),
                   destination_credit_quanta=str(quote.destination_credit_quanta))
    return row


def _shared_gap_candidates(batch, feasible, audit):
    """Offer smaller alternatives for competing accounts without replacing full-gap quotes."""
    sources, destinations = defaultdict(set), defaultdict(set)
    originals = {request["request_id"]: request for request in batch["actions"]}
    for request, quote, _ in feasible:
        sources[quote.source_scale.asset].add(request["account_id"])
        destinations[quote.destination_scale.asset].add(request["account_id"])
    proposals = []
    for request, quote, available in feasible:
        parent = request["request_id"]
        debit = int(audit[parent]["source_debit_limit_quanta"]) // len(sources[quote.source_scale.asset])
        credit = int(audit[parent]["destination_credit_limit_quanta"]) // len(destinations[quote.destination_scale.asset])
        # The maximally sized quote already fits these smaller bounds, or a
        # shared slice cannot cover its fixed fees and minimum native quanta.
        if quote.source_debit_quanta <= debit and quote.destination_credit_quanta <= credit:
            continue
        shared = quote.size_within_cash_gaps(debit, credit, available_source_quanta=available, at=quote.send_at)
        if shared is None:
            continue
        body = shared.body()
        key = digest({"schema": "fx-shared-gap/1", "parent_request_id": parent, "terms": body})
        if key in originals:
            raise ValueError("generated FX shared-gap candidate identity collides with a supplied request")
        original = originals[parent]
        alternative = {**original, "request_id": key, "operation": {**original["operation"], "terms": body}}
        proposals.append((parent, alternative, {**_gap_audit(quote, shared, debit, credit), "derived_from_request_id": parent}))
    if not proposals:
        return []
    counts = Counter(request["account_id"] for request, _, _ in feasible)
    counts.update(alternative["account_id"] for _, alternative, _ in proposals)
    try:
        cash_choice_count(counts.values())
    except ValueError:
        # Do not silently evict explicit alternatives or exceed the native
        # preparation/selection budget when the generated set cannot fit.
        for parent, _, _ in proposals:
            audit[parent]["shared_gap_status"] = "CANDIDATE_BOUND"
        return []
    for parent, alternative, row in proposals:
        key = alternative["request_id"]
        audit[parent]["shared_gap_candidate_id"] = key
        audit[parent]["shared_gap_status"] = "GENERATED"
        audit[key] = row
    return [alternative for _, alternative, _ in proposals]


def _derive_gap_candidates(batch, actions, policy, inputs, weights):
    _, before, targets = cash_allocation_targets(policy, inputs, weights)
    sized, audit, feasible = {}, {}, []
    for _, request, terms in actions:
        key = request["request_id"]
        source, destination = terms.source_scale, terms.destination_scale
        if not {source.asset, destination.asset} <= before.keys():
            raise ValueError("FX gap sizing requires both registered cash marks")
        debit = _gap_limit(before[source.asset] - targets[source.asset], policy, source)
        credit = _gap_limit(targets[destination.asset] - before[destination.asset], policy, destination)
        balances, _ = inputs[account_scope(request["account_id"])]
        available = min(10**31, dict(balances).get(LedgerAccount(source, AccountClass.ASSET_AVAILABLE), 0))
        quote = terms.size_within_cash_gaps(debit, credit, available_source_quanta=available, at=terms.send_at)
        audit[key] = _gap_audit(terms, quote, debit, credit)
        if quote is not None:
            sized[key] = quote.body()
            feasible.append((request, quote, available))
    full = [{**request, "operation": {**request["operation"], "terms": sized[request["request_id"]]}}
            for request in batch["actions"] if request["request_id"] in sized]
    return {**batch, "actions": full + _shared_gap_candidates(batch, feasible, audit)}, audit

def plan_paper_fx_batch(root, packet, *, peer_roots=(), store="demo"):
    """Read-only exact candidate selection; every later execution revalidates the group."""
    packet = json.loads(json.dumps(packet, allow_nan=False))
    fields(packet, "schema request_id portfolio_guard actions target_cash_weights max_marked_loss_quote"
           + (" destination_credit_targets" if "destination_credit_targets" in packet else "")
           + (" derive_cash_targets" if "derive_cash_targets" in packet else ""))
    derive = packet.get("derive_cash_targets", False)
    if type(derive) is not bool or derive and "destination_credit_targets" in packet:
        raise ValueError("automatic gap sizing and explicit destination targets are mutually exclusive")
    if packet["schema"] != PLAN_SCHEMA or len(json.dumps(packet, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("a bounded PAPER FX allocation plan is required")
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    batch = {"schema": SCHEMA, **{key: packet[key] for key in ("request_id", "portfolio_guard", "actions")}}
    actions = _actions(batch, refs, planning=True)
    first = actions[0][1]
    with research_decimal_context(160), read_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        if _reciprocal(registries, first, request_id=packet["request_id"]) is not None:
            raise ValueError("FX allocation plan requires an unused batch request identity")
        consumed = financial.now_utc()
        assessment = prepare_enrolled_cash_guard(registries, refs, first, consumed_at=consumed)
        risk, _, inputs, enrollment, _ = assessment
        sizing = {}
        if "destination_credit_targets" in packet:
            batch, sizing = _size_plan_candidates(batch, actions, packet["destination_credit_targets"], inputs)
            actions = _actions(batch, refs, planning=True)
        if derive:
            batch, sizing = _derive_gap_candidates(batch, actions, risk.policy, inputs, packet["target_cash_weights"])
            # Sizing can remove the primary candidate while retaining peer candidates.
            # Keep the original local validation anchor; each surviving leg is
            # still independently localized and validated by _actions.
            actions = (_actions(batch, refs, planning=True, planning_anchor=first["account_id"])
                       if batch["actions"] else [])
        if actions:
            _, post_states = _prepare_candidates(registries, actions, assessment, consumed, planning=True)
            choice = choose_cash_alternatives(risk.policy, inputs, post_states, packet["target_cash_weights"],
                                             packet["max_marked_loss_quote"], respect_target_gaps=derive)
        else:
            choice = cash_allocation_no_trade(risk.policy, inputs, packet["target_cash_weights"], packet["max_marked_loss_quote"])
    selected = [scope.account_id for scope in choice["selected"]]
    request_ids = [key for _, key in choice["selected_candidates"]]
    report = choice["risk_report"]
    return {"schema": PLAN_SCHEMA, "status": "PROPOSED" if selected else "NO_IMPROVING_FEASIBLE_ALLOCATION",
            "request_sha256": digest({"request": packet, "store": store}), "enrollment_sha256": enrollment,
            "as_of": first["as_of"], "observed_at": iso(consumed), "quote_asset": risk.policy.quote_asset,
            "selected_account_ids": selected, "selected_request_ids": request_ids,
            "subsets_considered": choice["subsets_considered"],
            **{key: {asset: str(value) for asset, value in choice[key].items()}
               for key in ("before_values", "target_values", "projected_values")},
            **{key: str(choice[key]) for key in ("deviation_before", "deviation_after",
                                                "marked_loss_budget_used", "net_marked_loss")},
            "risk_bounds": risk_bounds(report) if report is not None else [],
            **({"sizing": sizing} if derive or "destination_credit_targets" in packet else {}),
            "execution": _execution_packet(batch, request_ids), "read_only": True, "atomic_admission": False,
            "financial_account_updated": False, "funded_authority": False, "marks_authenticity_verified": False}
