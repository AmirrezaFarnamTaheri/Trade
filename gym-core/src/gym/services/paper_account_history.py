"""Canonical account history, lineage verification and state publication."""

import json

from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.paper_treasury_actions import validate_consumption, validate_request
from ..domain.paper_treasury_transition import plan_treasury_transition
from ..domain.persistent_paper import (
    FAMILY,
    LEGACY_MAX_REVISIONS,
    MAX_REVISIONS,
    account_publication_cutoff,
)
from ..domain.persistent_paper_treasury import treasury_state, validate_state
from ..domain.strategy import digest
from .paper_account_transfer_records import (
    pending_transfers,
    require_unpaired_treasury_action,
    verify_account_transfer_lineage,
)
from .paper_financial_records import verify_financial_lineage
from .paper_history_policy import storage_migration
from .paper_order_records import verify_order_lineage
from .paper_snapshot_pages import FORMAT as PAGE_FORMAT
from .paper_snapshot_pages import JournalRecordSequence, bind_state, store_snapshot
from .persistent_paper_snapshots import LEGACY_MAX_SNAPSHOT_BYTES

# Legacy import; the record sequence is owned by snapshot storage.
AccountHistory = JournalRecordSequence


def journal_portfolio_member_ids(registry, owner_id, mandate_id):
    """Derive the declared owner/mandate census in this journal and store."""
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.revision')=1 AND json_extract(body,'$.opening_declaration.owner_id')=? "
        "AND json_extract(body,'$.opening_declaration.mandate_id')=? LIMIT 9",
        (FAMILY, registry.store, owner_id, mandate_id)).fetchall()
    if len(rows) > 8:
        raise ValueError("portfolio guard supports at most eight accounts in a journal")
    known = set()
    for key, body in rows:
        record = registry.read_record(key, body)
        opening = record["opening_declaration"]
        account_id = record["account_id"]
        if (account_id in known or account_id != opening["account_id"]
                or record["opening_sha256"] != digest(opening)):
            raise ValueError("inconsistent portfolio opening membership")
        known.add(account_id)
    return tuple(sorted(known))


def require_journal_portfolio_members(registry, owner_id, mandate_id, account_ids):
    """Require the entire declared owner/mandate group in this locked journal.

    This cannot discover independent journal files or authenticate ownership.
    """
    if set(journal_portfolio_member_ids(registry, owner_id, mandate_id)) != set(account_ids):
        raise ValueError("portfolio guard must include every initialized account with this owner and mandate in the journal")


def require_recorded_portfolio_members(registry, history, member_states):
    """Keep previously observed membership and peer state ancestry in new execution.

    The caller has verified the account history and holds the journal locks.
    Receipts link known local accounts, not undiscovered journals or authenticated owners.
    """
    opening = history[-1]["opening_declaration"]
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND (json_type(body,'$.report.portfolio_guard')='object' "
        "OR json_type(body,'$.report.paired_transfer.journal_refs')='object' "
        "OR json_type(body,'$.report.paired_transfer.guard_sha256')='text')",
        (FAMILY, registry.store, opening["account_id"]))
    verified = set(history.identities)
    for key, body in rows:
        if key not in verified:
            raise ValueError("recorded portfolio member evidence is outside canonical history")
        report = registry.read_record(key, body)["report"]
        receipt = report.get("paired_transfer", {})
        proof = report.get("portfolio_guard")
        if "guard_sha256" in receipt:
            from .paper_account_transfer_records import RESULT, children

            results = children(registry, receipt["batch_id"], RESULT)
            if len(results) != 1 or results[0].get("portfolio_guard", {}).get("guard_sha256") != receipt["guard_sha256"]:
                raise ValueError("recorded paired portfolio guard is missing or inconsistent")
            proof = results[0]["portfolio_guard"]
        if proof is not None:
            for member in proof["members"]:
                identity = (proof["journal_refs"][member["journal_index"]], member["account_id"])
                if identity not in member_states:
                    raise ValueError("recorded portfolio member requires its original journal and account")
                if member["expected_state_id"] not in member_states[identity]:
                    raise ValueError("recorded portfolio member history omits a previously observed state")
        if "journal_refs" in receipt and all(receipt[side]["mandate_id"] == opening["mandate_id"]
                                             for side in ("source", "destination")):
            required = {(receipt["journal_refs"][side], receipt[side]["account_id"])
                        for side in ("source", "destination")}
            if not required <= member_states.keys():
                raise ValueError("recorded portfolio member requires its original journal and account")


def require_single_account_portfolio(registry, history, *, cash=False):
    from .paper_portfolio_enrollment import current_enrollment

    opening = history[-1]["opening_declaration"]
    if current_enrollment(registry, opening["owner_id"], opening["mandate_id"]) is not None:
        action = "cash execution" if cash else "execution"
        raise ValueError(f"enrolled portfolio requires guarded group {action}")
    account_id = opening["account_id"]
    require_journal_portfolio_members(registry, opening["owner_id"], opening["mandate_id"], (account_id,))
    ref = digest(str((registry.root / "experiments.sqlite3").resolve()))
    require_recorded_portfolio_members(registry, history, {(ref, account_id): set(history.identities)})


def read_account_history(registry, account_id):
    """Load every revision and verify its immutable predecessor and transition."""
    rows = registry.event_query("SELECT id FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? ORDER BY seq LIMIT ?",
        (FAMILY, registry.store, account_id, MAX_REVISIONS + 1)).fetchall()
    if len(rows) > MAX_REVISIONS:
        raise ValueError("persistent account revision budget exceeded")
    migration = storage_migration(registry, account_id)
    if migration is None and len(rows) > LEGACY_MAX_REVISIONS:
        raise ValueError("legacy paper history requires explicit durable storage migration")
    history = JournalRecordSequence(registry, [row[0] for row in rows])
    previous = None
    for revision, row in enumerate(history, 1):
        if (row["revision"] != revision or row["previous_state_id"] != (previous["id"] if previous else None)
                or row["opening_declaration"]["account_id"] != account_id
                or row["opening_sha256"] != digest(row["opening_declaration"])
                or (previous and (row["opening_sha256"] != previous["opening_sha256"]
                    or instant(row["decision_as_of"]) < instant(previous["decision_as_of"])))):
            raise ValueError("persistent account lineage is inconsistent")
        verify_treasury_lineage(registry, row, previous)
        if migration is not None and row["revision"] > migration["source_revision"]:
            if row["financial_journal_snapshot"]["format"] != PAGE_FORMAT:
                raise ValueError("migrated account revision lost its durable snapshot storage")
        if previous is not None:
            verify_order_lineage(registry, row, previous)
        verify_financial_lineage(registry, row, previous)
        previous = row
    if migration is not None and (len(history) < migration["source_revision"]
            or history[migration["source_revision"] - 1]["id"] != migration["parent"]):
        raise ValueError("paper history migration anchor is not in canonical history")
    return history


def verify_treasury_lineage(registry, record, previous):
    current = treasury_state(record)
    expected = treasury_state(previous if previous else {"opening_declaration": record["opening_declaration"]})
    if previous is None:
        if current != expected or record["report"].get("clearing") is not None:
            raise ValueError("initial treasury state differs from its immutable opening declaration")
        return
    row = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (record["parent"],)).fetchone()
    registration = registry.read_record(*row) if row else None
    if registration is not None and registration.get("record_type") == "ACCOUNT_TRANSFER_LEG":
        verify_account_transfer_lineage(registry, record, previous, registration)
        return
    if record["report"].get("clearing") is not None or (registration is not None and registration.get("record_type") == "PAPER_CLEARING_LEG"):
        from .paper_clearing import verify_clearing_lineage

        verify_clearing_lineage(registry, record, previous, registration)
        return
    if current == expected and (registration is None or registration.get("record_type") != "TREASURY_ACTION"):
        return
    if (registration is None or registration.get("family") != FAMILY
            or registration.get("record_type") != "TREASURY_ACTION"
            or registration.get("previous_state_id") != previous["id"]
            or registration.get("planned_treasury_sha256") != digest(current)
            or registration.get("request_sha256") != digest({"request": registration["request"], "store": registry.store})):
        raise ValueError("treasury contract changed without its registered canonical action")
    validate_treasury_registration(record, previous, registration)
    if "portfolio_guard" in registration["request"] or "portfolio_guard" in record["report"]:
        from .paper_portfolio_enrollment import verify_single_cash_guard

        seq = registry.event_query("SELECT seq FROM {events} WHERE id=?", (registration["id"],)).fetchone()[0]
        proof = verify_single_cash_guard(registry, registration["request"], previous, record["report"],
                                         instant(registration["consumed_at"]), before_seq=seq)
        expected = {"SETTLED", "RETURNED"} if registration["request"]["operation"]["type"].endswith("_INITIATE") else set()
        if proof is not None and (type(proof.get("outcome_bounds")) is not dict
                                  or proof["outcome_bounds"].keys() != expected):
            raise ValueError("treasury portfolio guard lacks its terminal outcome checks")
    require_unpaired_treasury_action(registry, registration["request"])
    version = registration.get("transition_version", 1)
    if version not in (1, 2):
        raise ValueError("unsupported registered treasury transition version")
    planned, _ = plan_treasury_transition(previous, registration["request"], initiated_at=registration["consumed_at"],
                                         capture_access=version == 2)
    if planned != current:
        raise ValueError("treasury state differs from its registered transition")


def validate_treasury_registration(record, previous, registration):
    request = registration.get("request")
    validate_request(request)
    opening = previous["opening_declaration"]
    bindings = ((registration.get("parent"), previous["id"]),
                (registration.get("account_id"), opening["account_id"]),
                (record["account_id"], opening["account_id"]),
                (registration.get("previous_revision"), previous["revision"]),
                (request["expected_account_revision"], previous["revision"]),
                (registration.get("request_id"), request["request_id"]),
                (record["request_id"], request["request_id"]),
                (record["report"].get("request_sha256"), registration["request_sha256"]))
    if (opening["quote_asset"] != request.get("quote_asset", "USDT") or any(actual != expected for actual, expected in bindings)
            or any(request[key] != opening[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("treasury registration crosses its account mandate, operation or predecessor scope")
    consumed = instant(registration.get("consumed_at"))
    validate_consumption(request, consumed)
    cutoff = account_publication_cutoff(previous)
    if (instant(request["as_of"]) < cutoff or instant(record["decision_as_of"]) != instant(request["as_of"])
            or instant(record["report"].get("consumed_at")) != consumed):
        raise ValueError("treasury registration has inconsistent canonical account chronology")


def append_account_state(registry, parent, opening, previous, report, artifact, request_id, *, decision_as_of,
                  current_treasury=None):
    report = json.loads(json.dumps(report, default=str, allow_nan=False))
    migration = storage_migration(registry, opening["account_id"])
    revision = previous["revision"] + 1 if previous else 1
    if migration is None:
        if revision > LEGACY_MAX_REVISIONS or artifact["bytes"] > LEGACY_MAX_SNAPSHOT_BYTES:
            raise ValueError("paper account requires explicit durable history migration before continuing")
    else:
        if revision > MAX_REVISIONS:
            raise ValueError("persistent account revision budget exceeded")
        artifact = store_snapshot(registry, artifact)
        report["financial_journal"] = dict(artifact)
    current_treasury = current_treasury if current_treasury is not None else treasury_state(
        previous if previous else {"opening_declaration": opening})
    validate_state(current_treasury)
    result = registry.append("PORTFOLIO_CHECKPOINT", parent, {"family": FAMILY, "record_type": "ACCOUNT_STATE",
        "account_id": opening["account_id"], "request_id": request_id, "revision": revision,
        "previous_state_id": previous["id"] if previous else None, "opening_declaration": opening,
        "decision_as_of": iso(instant(decision_as_of)),
        "opening_sha256": digest(opening), "financial_journal_snapshot": artifact,
        "treasury_state": current_treasury, "treasury_state_sha256": digest(current_treasury),
        "report": report, "report_sha256": digest(report)})
    return bind_state(registry, result)


def outstanding_income_claims(registry, account_id, *, through_seq=None):
    from ..domain.paper_financial_actions import pending_income_claims

    sql = ("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
           "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
           "AND json_extract(body,'$.account_id')=?")
    params = (FAMILY, registry.store, account_id)
    if through_seq is not None:
        sql += " AND seq<=?"
        params += (through_seq,)
    sql = ("SELECT id,body FROM (" + sql + " ORDER BY seq DESC LIMIT 1) "
           "WHERE EXISTS (SELECT 1 FROM json_each(body,'$.report.account.balances') b "
           "WHERE json_extract(b.value,'$.class')='CLEARING_UNSETTLED' "
           "AND json_extract(b.value,'$.sub_key') LIKE 'investment-income:%')")
    row = registry.event_query(sql, params).fetchone()
    return pending_income_claims(registry.read_record(*row)["report"]["account"]["balances"]) if row else []


def pending_account_operations(registry, account_id):
    rows = registry.event_query("SELECT a.id FROM {events} a WHERE json_extract(a.body,'$.family')=? "
        "AND json_extract(a.body,'$.record_type') IN ('DECISION','TREASURY_ACTION','ORDER_ACTION','ACCOUNT_TRANSFER_LEG','FINANCIAL_ACTION','PAPER_CLEARING_LEG') "
        "AND json_extract(a.body,'$.store')=? AND json_extract(a.body,'$.account_id')=? "
        "AND NOT EXISTS (SELECT 1 FROM {events} r WHERE r.parent=a.id AND json_extract(r.body,'$.family')=? "
        "AND json_extract(r.body,'$.record_type')='ACCOUNT_STATE')",
        (FAMILY, registry.store, account_id, FAMILY)).fetchall()
    from .paper_clearing import pending_clearings

    return ([row[0] for row in rows] + pending_transfers(registry, account_id)
            + pending_clearings(registry, account_id) + outstanding_income_claims(registry, account_id))
