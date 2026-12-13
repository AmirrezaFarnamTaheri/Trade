"""Immutable paired transfer identities and per-account lineage verification."""

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import fields, instant
from ..domain.paper_account_transfers import (
    BATCH_NET_SCHEMA,
    NET_OPERATIONS,
    NET_PENDING,
    SIDES,
    is_cross_journal,
    net_settlement_amounts,
    pending_movement_ids,
    pending_net_amounts,
    pending_net_movements,
    plan_net_settlement,
    source_request,
    transfer_binding,
    transfer_scale,
    validate_consumption,
    validate_request,
)
from ..domain.paper_instruments import account_instruments
from ..domain.paper_treasury_actions import quanta
from ..domain.paper_treasury_transition import plan_treasury_transition
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import treasury_state
from ..domain.strategy import digest
from .paper_account_verification import verify_account_state

BATCH = "ACCOUNT_TRANSFER"
LEG = "ACCOUNT_TRANSFER_LEG"
RESULT = "ACCOUNT_TRANSFER_RESULT"


def _through(sequence):
    through = 2**63 - 1 if sequence is None else sequence
    if type(through) is not int or not 0 <= through < 2**63:
        raise ValueError("transfer history requires an exact nonnegative registry sequence")
    return through


def read_record(registry, key, *, through_seq=None):
    row = registry.event_query("SELECT id,body FROM {events} WHERE id=? AND seq<=?", (key, _through(through_seq))).fetchone()
    if row is None:
        raise ValueError("paired transfer record is missing")
    return registry.read_record(*row)


def find_batches(registry, field, value):
    if field not in ("request_id", "transfer_id"):
        raise ValueError("unsupported paired transfer identity field")
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
        "AND json_extract(body,?)=? ORDER BY seq LIMIT 4",
        (FAMILY, BATCH, registry.store, "$.request." + field, value)).fetchall()
    return [registry.read_record(*row) for row in rows]


def children(registry, parent, record_type, *, through_seq=None):
    rows = registry.event_query("SELECT id,body FROM {events} WHERE parent=? AND seq<=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? ORDER BY seq LIMIT 3",
        (parent, _through(through_seq), FAMILY, record_type, registry.store)).fetchall()
    return [registry.read_record(*row) for row in rows]


def pending_transfers(registry, account_id, through_seq=None):
    """Return native transfer barriers, optionally at a retained journal boundary."""
    through = _through(through_seq)
    rows = registry.event_query("SELECT a.id,a.body FROM {events} a WHERE a.seq<=? AND json_extract(a.body,'$.family')=? "
        "AND json_extract(a.body,'$.record_type')=? AND json_extract(a.body,'$.store')=? "
        "AND json_extract(a.body,'$.request.operation.type')='INITIATE' "
        "AND (json_extract(a.body,'$.request.source.account_id')=? OR "
        "json_extract(a.body,'$.request.destination.account_id')=?) "
        "AND EXISTS(SELECT 1 FROM {events} r WHERE r.seq<=? AND r.parent=a.id "
        "AND json_extract(r.body,'$.family')=? AND json_extract(r.body,'$.store')=? "
        "AND json_extract(r.body,'$.record_type')=?) ORDER BY a.seq",
        (through, FAMILY, BATCH, registry.store, account_id, account_id, through, FAMILY, registry.store, RESULT)).fetchall()
    return [registry.read_record(*row)["id"] for row in rows if not _completed_ack(registry, row[0], through)]


def _completed_ack(registry, initial_id, through):
    rows = registry.event_query("SELECT c.id,c.body FROM {events} c WHERE c.seq<=? "
        "AND json_extract(c.body,'$.initial_batch_id')=? AND json_extract(c.body,'$.family')=? "
        "AND json_extract(c.body,'$.record_type')=? AND json_extract(c.body,'$.store')=? "
        "AND json_extract(c.body,'$.request.operation.type')='ACKNOWLEDGE' ORDER BY c.seq",
        (through, initial_id, FAMILY, BATCH, registry.store)).fetchall()
    completed = sum(_native_pair_complete(registry, registry.read_record(*row), through) for row in rows)
    if completed > 1:
        raise ValueError("conflicting paired transfer completion records")
    return completed == 1


def _native_pair_complete(registry, batch, through):
    """A marker cannot close a barrier without both verified native account effects."""
    try:
        results = children(registry, batch["id"], RESULT, through_seq=through)
        legs = children(registry, batch["id"], LEG, through_seq=through)
        if len(results) != 1 or len(legs) != 2 or {row["side"] for row in legs} != set(SIDES):
            return False
        records = [batch, *results, *legs]
        for leg in legs:
            states = children(registry, leg["id"], "ACCOUNT_STATE", through_seq=through)
            if len(states) != 1:
                return False
            state = states[0]
            previous = read_record(registry, leg["previous_state_id"], through_seq=through)
            verify_account_transfer_lineage(registry, state, previous, leg, through_seq=through)
            verify_account_state(state, registry=registry)
            records.append(state)
        return all(registry.event_query("SELECT seq FROM {events} WHERE id=?", (row["id"],)).fetchone()[0] <= through
                   for row in records)
    except (KeyError, TypeError, ValueError):
        return False


def require_unpaired_treasury_action(registry, request):
    operation = request["operation"]
    if operation["type"] != "TRANSFER_ACKNOWLEDGE":
        return
    batches = find_batches(registry, "transfer_id", operation["movement_id"])
    if any(row["request"]["operation"]["type"] == "INITIATE"
           and row["request"]["source"]["account_id"] == request["account_id"] for row in batches):
        raise ValueError("paired transfer must be acknowledged through its paired account action")


def require_unpaired_pending(registry, request, side):
    if request["operation"]["type"] == NET_PENDING:
        for key in pending_movement_ids(request, side):
            require_unpaired_treasury_action(registry, {"account_id": request[side]["account_id"],
                "operation": {"type": "TRANSFER_ACKNOWLEDGE", "movement_id": key}})


def initial_transfer(registry, request):
    rows = find_batches(registry, "transfer_id", request["transfer_id"])
    initial = [row for row in rows if row["request"]["operation"]["type"] == "INITIATE"]
    if request["operation"]["type"] in ("INITIATE", *NET_OPERATIONS):
        if rows:
            raise ValueError("paired transfer identity cannot be reused")
        from .paper_clearing import require_unused_clearing_ids

        require_unused_clearing_ids(registry, (request["transfer_id"],))
        return None
    if len(initial) != 1 or len(rows) != 1:
        raise ValueError("paired acknowledgement requires one unacknowledged registered initiation")
    origin = initial[0]
    if transfer_binding(origin["request"]) != transfer_binding(request):
        raise ValueError("paired transfer acknowledgement cannot change its source or destination binding")
    if not children(registry, origin["id"], RESULT):
        raise ValueError("paired transfer initiation is unfinished; retry its exact request")
    scale = transfer_scale(request)
    if (quanta(request["operation"]["acknowledgement"]["amount"], "acknowledged principal", scale=scale) !=
            quanta(origin["request"]["operation"]["amount"], "initiated principal", scale=scale)):
        raise ValueError("paired transfer acknowledgement principal differs from initiation")
    return origin


def validate_account_request(previous, request, side, consumed):
    opening, account = previous["opening_declaration"], request[side]
    if (any(opening[key] != account[key] for key in ("account_id", "mandate_id"))
            or opening["owner_id"] != request["owner_id"]):
        raise ValueError("paired transfer cannot cross its declared owner, account, mandate or denomination")
    scale = transfer_scale(request)
    if ("instruments" in opening and any(bundle.base.asset == scale.asset for bundle in
                                         account_instruments(opening).values())):
        raise ValueError("paired cash transfer cannot use a declared spot base asset")
    if any(row["asset"] == scale.asset and row["atomic_exponent"] != scale.atomic_exponent
           for row in previous["report"]["account"]["balances"]):
        raise ValueError("paired transfer denomination conflicts with native account scale")
    if previous["revision"] != account["expected_account_revision"]:
        raise ValueError("stale paired transfer expected account revision")
    bound = account_predecessor_cutoff(previous)
    if min(instant(request["as_of"]), consumed) < bound:
        raise ValueError("paired transfer clock precedes authoritative account availability")


def verify_account_transfer_lineage(registry, record, previous, leg, *, through_seq=None):
    batch = read_record(registry, leg["batch_id"], through_seq=through_seq)
    request, side = batch["request"], leg["side"]
    validate_request(request)
    consumed = instant(batch["consumed_at"])
    validate_consumption(request, consumed)
    if (batch.get("family") != FAMILY or batch.get("record_type") != BATCH
            or batch["request_sha256"] != digest({"request": request, "store": registry.store})
            or side not in SIDES or leg.get("family") != FAMILY or leg["record_type"] != LEG):
        raise ValueError("paired transfer registration identity mismatch")
    _verify_origin(registry, batch, through_seq=through_seq)
    _verify_leg_effect(registry, record, previous, leg, batch)
    if is_cross_journal(request):
        _verify_cross_journal_local(registry, batch, record, previous, leg, through_seq=through_seq)
    else:
        _verify_complete_pair(registry, batch, record, side, through_seq=through_seq)


def _verify_leg_effect(registry, record, previous, leg, batch):
    request, side = batch["request"], leg["side"]
    consumed = instant(batch["consumed_at"])
    require_unpaired_pending(registry, request, side)
    validate_account_request(previous, request, side, consumed)
    bindings = ((leg["parent"], batch["id"]), (leg["batch_id"], batch["id"]),
                (record["parent"], leg["id"]), (previous["account_id"], record["account_id"]),
                (leg["previous_state_id"], previous["id"]),
                (leg["previous_revision"], previous["revision"]), (leg["account_id"], record["account_id"]),
                (leg["request_id"], request["request_id"]), (record["request_id"], request["request_id"]),
                (record["previous_state_id"], previous["id"]),
                (record["revision"], previous["revision"] + 1))
    if any(actual != expected for actual, expected in bindings):
        raise ValueError("paired transfer crosses its registered leg or predecessor")
    expected = treasury_state(previous)
    if request["operation"]["type"] in NET_OPERATIONS:
        expected, _ = plan_net_settlement(previous, request, side)
    elif side == "source":
        expected, _ = plan_treasury_transition(previous, source_request(request),
                                               initiated_at=batch["consumed_at"], capture_access=True, scale=transfer_scale(request))
    if (treasury_state(record) != expected or digest(expected) != batch["planned_treasury_sha256"][side]
            or record["report"].get("paired_transfer") != transfer_receipt(batch, side)
            or instant(record["decision_as_of"]) != instant(request["as_of"])
            or instant(record["report"].get("consumed_at")) != consumed):
        raise ValueError("paired transfer state differs from its frozen transition")
    _verify_delta(previous, record, batch, side)


def _verify_origin(registry, batch, *, through_seq=None):
    request = batch["request"]
    scale = transfer_scale(request)
    if request["operation"]["type"] in ("INITIATE", *NET_OPERATIONS):
        if batch["initial_batch_id"] is not None:
            raise ValueError("paired initiation cannot borrow another transfer origin")
        operation = request["operation"]
    else:
        initial = read_record(registry, batch["initial_batch_id"], through_seq=through_seq)
        if (initial.get("record_type") != BATCH or initial.get("family") != FAMILY
                or initial["request"]["operation"]["type"] != "INITIATE"
                or transfer_binding(initial["request"]) != transfer_binding(request)
                or len(children(registry, initial["id"], RESULT, through_seq=through_seq)) != 1):
            raise ValueError("paired settlement lacks its exact completed initiation")
        operation = initial["request"]["operation"]
        ack = request["operation"]["acknowledgement"]
        if (instant(ack["observed_at"]) < instant(initial["consumed_at"])
                or quanta(ack["amount"], "acknowledged principal", scale=scale) != batch["principal_quanta"]):
            raise ValueError("paired settlement precedes or changes its initiated principal")
    if (batch["principal_quanta"] != quanta(operation["amount"], "principal", positive=True, scale=scale)
            or batch["fee_quanta"] != quanta(operation["fee"], "fee", scale=scale)):
        raise ValueError("paired transfer monetary identity differs from its initiation")


def transfer_receipt(batch, side):
    request = batch["request"]
    result = {"batch_id": batch["id"], "request_sha256": batch["request_sha256"], "side": side,
            **transfer_binding(request), "operation": request["operation"],
            "principal_quanta": batch["principal_quanta"], "fee_quanta": batch["fee_quanta"],
            "initial_batch_id": batch["initial_batch_id"]}
    if request["operation"]["type"] in NET_OPERATIONS:
        principal, fee = net_settlement_amounts(request, side)
        operation, scale = request["operation"], transfer_scale(request)
        result.update(net_payable_quanta=principal, participant_fee_quanta=fee,
                      reverse_principal_quanta=quanta(operation["reverse_amount"], "reverse principal", scale=scale),
                      reverse_fee_quanta=quanta(operation["reverse_fee"], "reverse fee", scale=scale),
                      agreement_authenticated=False, external_settlement_verified=False)
    if request["operation"]["type"] == NET_PENDING:
        ids = pending_movement_ids(request, side)
        result.update(previously_charged_fee_quanta=result["participant_fee_quanta"], participant_fee_quanta=0)
        if request["schema"] == BATCH_NET_SCHEMA:
            result["pending_movement_ids"] = ids
        else:
            result["pending_movement_id"] = ids[0]
    if "portfolio_guard" in request:
        result["guard_sha256"] = digest(request["portfolio_guard"])
    if is_cross_journal(request):
        result.update(cross_journal_receipt(batch))
    return result


def cross_journal_receipt(batch):
    coordination = batch.get("coordination")
    fields(coordination, "journal_refs predecessor_ids")
    for key in ("journal_refs", "predecessor_ids"):
        fields(coordination[key], "source destination")
        for value in coordination[key].values():
            digest_ref(value, key)
        if coordination[key]["source"] == coordination[key]["destination"]:
            raise ValueError("cross-journal settlement requires distinct participants")
    return {"coordination_sha256": digest(coordination), "journal_refs": coordination["journal_refs"],
            "counterpart_verification": "REQUIRES_BOTH_JOURNALS"}


def _verify_transfer_guard(registry, batch, record, result, side):
    guard = batch["request"].get("portfolio_guard")
    proof = result.get("portfolio_guard")
    if guard is None:
        if proof is not None:
            raise ValueError("unguarded transfer cannot invent portfolio authorization")
        return
    request = batch["request"]
    ref = digest(str((registry.root / "experiments.sqlite3").resolve()))
    if (type(proof) is not dict or proof.get("guard_sha256") != digest(guard)
            or proof.get("allowed") is not True or proof.get("atomic_local_publication") is not True
            or proof.get("funded_authority") is not False or proof.get("journal_refs") != guard["journal_refs"]
            or proof.get("members") != guard["members"]
            or proof.get("financial_heads", {}).get(side) != record["financial_journal_snapshot"]["head"]
            or not any(guard["journal_refs"][row["journal_index"]] == ref
                       and row["account_id"] == record["account_id"]
                       and row["expected_state_id"] == record["previous_state_id"] for row in guard["members"])):
        raise ValueError("transfer portfolio guard proof differs from its registered action")
    from .paper_portfolio_enrollment import verify_historical_enrollment

    seq = registry.event_query("SELECT seq FROM {events} WHERE id=?", (batch["id"],)).fetchone()[0]
    verify_historical_enrollment(registry, {**request, "mandate_id": request[side]["mandate_id"]}, proof,
                                 instant(batch["consumed_at"]), before_seq=seq)


def _verify_cross_journal_local(registry, batch, record, previous, leg, *, through_seq=None):
    """Verify the local effect and its paired commit receipt, not the absent peer database."""
    side = leg["side"]
    binding = cross_journal_receipt(batch)
    if (batch.get("local_side") != side or batch["coordination"]["predecessor_ids"][side] != previous["id"]
            or batch.get("funded_authority") is not False):
        raise ValueError("cross-journal settlement differs from its registered participant")
    legs = children(registry, batch["id"], LEG, through_seq=through_seq)
    results = children(registry, batch["id"], RESULT, through_seq=through_seq)
    if len(legs) != 1 or legs[0]["id"] != leg["id"] or len(results) != 1:
        raise ValueError("cross-journal settlement lacks its local paired commit receipt")
    result = results[0]
    for key in ("batch_ids", "state_ids"):
        fields(result.get(key), "source destination")
        for value in result[key].values():
            digest_ref(value, key)
        if result[key]["source"] == result[key]["destination"]:
            raise ValueError("cross-journal settlement receipt has indistinct participants")
    states = children(registry, leg["id"], "ACCOUNT_STATE", through_seq=through_seq)
    if (len(states) != 1 or states[0]["id"] != record["id"]
            or result["request_sha256"] != batch["request_sha256"]
            or result.get("coordination_sha256") != binding["coordination_sha256"]
            or result["batch_ids"][side] != batch["id"] or result["state_ids"][side] != record["id"]
            or result.get("funded_authority") is not False
            or record["report"].get("settlement_scope") != f"ATOMIC_LOCAL_CROSS_JOURNAL_{batch['request']['asset']}_PAPER_ACCOUNTS"):
        raise ValueError("cross-journal settlement receipt differs from its local financial effect")
    _verify_transfer_guard(registry, batch, record, result, side)
    verify_account_state(record, ancestor_heads=[previous["financial_journal_snapshot"]["head"]], registry=registry)


def _verify_complete_pair(registry, batch, record, side, *, through_seq=None):
    completed = children(registry, batch["id"], RESULT, through_seq=through_seq)
    legs = children(registry, batch["id"], LEG, through_seq=through_seq)
    if len(completed) != 1 or len(legs) != 2 or {row["side"] for row in legs} != set(SIDES):
        raise ValueError("paired transfer has no complete atomic pair")
    result = completed[0]
    if (result["request_sha256"] != batch["request_sha256"] or result["state_ids"].get(side) != record["id"]):
        raise ValueError("paired transfer result does not identify its exact accounts")
    for item in legs:
        states = children(registry, item["id"], "ACCOUNT_STATE", through_seq=through_seq)
        if len(states) != 1 or states[0]["id"] != result["state_ids"].get(item["side"]):
            raise ValueError("paired transfer result is missing its matching account state")
        expected = batch["request"][item["side"]]
        if (states[0]["account_id"] != expected["account_id"]
                or states[0]["revision"] != expected["expected_account_revision"] + 1
                or states[0]["report"].get("paired_transfer") != transfer_receipt(batch, item["side"])):
            raise ValueError("paired transfer result contains a foreign account or amount")
        _verify_transfer_guard(registry, batch, states[0], result, item["side"])
        if batch["request"]["operation"]["type"] in NET_OPERATIONS:
            # A local terminal marker and two matching report headers do not
            # prove that both native ledger effects actually exist.
            state = states[0]
            prior = read_record(registry, item["previous_state_id"], through_seq=through_seq)
            if item["side"] != side:
                _verify_leg_effect(registry, state, prior, item, batch)
            verify_account_state(state, ancestor_heads=[prior["financial_journal_snapshot"]["head"]],
                                 registry=registry)


def _balances(account):
    return {(row["asset"], row["atomic_exponent"], row["class"], row["sub_key"]): int(row["quanta"])
            for row in account["balances"] if int(row["quanta"])}


def _verify_delta(previous, record, batch, side):
    before, after = previous["report"]["account"], record["report"]["account"]
    expected = _balances(before)
    operation = batch["request"]["operation"]
    scale = transfer_scale(batch["request"])
    amount, fee = batch["principal_quanta"], batch["fee_quanta"]
    transit = "paper-treasury:" + batch["request"]["transfer_id"]
    deltas = []
    if operation["type"] in NET_OPERATIONS:
        principal, fee = net_settlement_amounts(batch["request"], side)
        immutable_keys = (before.keys() | after.keys()) - {"balances", "head", "scope_seq", "journal_through"}
        if any(before.get(key) != after.get(key) for key in immutable_keys):
            raise ValueError("net settlement cannot alter unrelated native account state")
        if any(record["report"].get(key) is not False for key in ("funded_authority", "facts_authenticity_verified",
                                                                "order_submitted", "treasury_payments_executed")):
            raise ValueError("net settlement must remain non-authoritative PAPER")
        if operation["type"] == NET_PENDING:
            outgoing, incoming = pending_net_amounts(batch["request"], side)
            movements = pending_net_movements(previous, batch["request"], side, scale)
            deltas = [("ASSET_IN_TRANSIT", "paper-treasury:" + row["movement_id"], -row["amount_quanta"])
                      for row in movements]
            deltas.extend([("ASSET_AVAILABLE", "", incoming), ("EQUITY_EXTERNAL_FLOW", "", outgoing-incoming)])
        elif principal or fee:
            deltas = [("ASSET_AVAILABLE", "", -principal-fee), ("EQUITY_EXTERNAL_FLOW", "", principal),
                      ("EXPENSE_TRANSFER", "", fee)]
    elif side == "source":
        if operation["type"] == "INITIATE":
            deltas = [("ASSET_AVAILABLE", "", -amount-fee), ("ASSET_IN_TRANSIT", transit, amount),
                      ("EXPENSE_TRANSFER", "", fee)]
        else:
            target = "EQUITY_EXTERNAL_FLOW" if operation["outcome"] == "SETTLED" else "ASSET_AVAILABLE"
            deltas = [("ASSET_IN_TRANSIT", transit, -amount), (target, "", amount)]
    elif operation["type"] == "ACKNOWLEDGE" and operation["outcome"] == "SETTLED":
        deltas = [("EQUITY_EXTERNAL_FLOW", "", -amount), ("ASSET_AVAILABLE", "", amount)]
    for account_class, key, delta in deltas:
        name = (scale.asset, scale.atomic_exponent, account_class, key)
        expected[name] = expected.get(name, 0) + delta
    expected = {key: value for key, value in expected.items() if value}
    changed = bool(deltas)
    if (expected != _balances(after) or any(after[key] != before[key] for key in ("lots", "orders", "leases"))
            or record["financial_journal_snapshot"]["head"]["seq"] !=
            previous["financial_journal_snapshot"]["head"]["seq"] + int(changed)):
        raise ValueError("paired transfer financial effect differs from its exact principal and fee")
