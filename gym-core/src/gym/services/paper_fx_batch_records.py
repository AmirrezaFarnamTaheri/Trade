"""Tier 0 read-only PAPER FX batch receipt and anchor verification."""

from ..domain.persistent_paper import FAMILY
from ..domain.strategy import digest

SCHEMA = "tradinggym-paper-fx-batch/1"
RECORD = "PAPER_FX_BATCH_RESULT"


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
