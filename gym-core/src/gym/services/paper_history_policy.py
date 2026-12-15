"""Verify paper-history migration anchors and enforce snapshot capacity."""

from ..domain.decision_contracts import identifier
from ..domain.decision_workflow import integer
from ..domain.market_models import fields
from ..domain.paper_financial_actions import pending_cash_fx
from ..domain.persistent_paper import FAMILY, LEGACY_MAX_REVISIONS, MAX_REVISIONS
from ..domain.strategy import digest
from .paper_snapshot_pages import FORMAT, MAX_BYTES

SCHEMA = "tradinggym-paper-history-migration/1"
NEW_OPERATION_HEADROOM_BYTES = 4 * 1024 * 1024


def account_revision_limit(registry, account_id):
    return MAX_REVISIONS if storage_migration(registry, account_id) is not None else LEGACY_MAX_REVISIONS


def require_revision_capacity(registry, previous, *, additional=1, closing_fx=False):
    pending = len(pending_cash_fx(previous["report"]["account"]["balances"]))
    if previous["revision"] + additional + max(0, pending - int(closing_fx)) > account_revision_limit(registry, previous["account_id"]):
        raise ValueError("account revision budget exhausted; legacy accounts require explicit durable history migration")


def treasury_order_closure_revisions(verified):
    """Reserve conservative revision headroom for existing native obligations."""
    needed = len(verified["pending_treasury_movements"])
    for order in verified["order_continuity"]["orders"]:
        if order["lifecycle"] != "CLOSED":
            terminal = order["terminal_reported_quanta"]
            needed += 3 if terminal is None else 1 + int(order["filled_quanta"] < terminal)
    return needed


def require_snapshot_headroom(registry, previous):
    """Keep four MiB of raw snapshot space for an already admitted lifecycle.

    This conservative admission guard rejects predictably full journals before
    registration. Captures still enforce the exact byte cap. It is a capacity
    policy, not a proof of future venue activity or arbitrary lifecycle growth.
    """
    limit = MAX_BYTES if storage_migration(registry, previous["account_id"]) else 8 * 1024 * 1024
    if previous["financial_journal_snapshot"]["bytes"] > limit - NEW_OPERATION_HEADROOM_BYTES:
        raise ValueError("paper snapshot capacity requires explicit migration or archival before new operations")


def validate_migration_request(request):
    fields(request, "schema request_id owner_id mandate_id account_id expected_account_revision")
    if request["schema"] != SCHEMA:
        raise ValueError("explicit paper history migration schema required")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(request[key], key)
    integer(request["expected_account_revision"], "account revision", 1, MAX_REVISIONS)


def storage_migration(registry, account_id):
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='HISTORY_STORAGE' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? LIMIT 2", (FAMILY, registry.store, account_id)).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate paper history storage migration")
    if not rows:
        return None
    record = registry.read_record(*rows[0])
    validate_migration_request(record["request"])
    source_row = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (record["parent"],)).fetchone()
    source = registry.read_record(*source_row) if source_row else None
    if (source is None or source.get("family") != FAMILY or source.get("record_type") != "ACCOUNT_STATE"
            or source["account_id"] != account_id or record["request"]["account_id"] != account_id
            or record["request_sha256"] != digest({"request": record["request"], "store": registry.store})
            or record["source_revision"] != source["revision"]
            or record["request"]["expected_account_revision"] != source["revision"]
            or any(record["request"][key] != source["opening_declaration"][key]
                   for key in ("owner_id", "mandate_id", "account_id"))
            or record["max_revisions"] != MAX_REVISIONS
            or record["snapshot"]["format"] != FORMAT
            or any(record["snapshot"][key] != source["financial_journal_snapshot"][key]
                   for key in ("sha256", "bytes", "scope", "head"))):
        raise ValueError("paper history migration differs from its canonical account or source")
    return record
