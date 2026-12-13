"""Verify a canonical PAPER state against its native journal and treasury contract."""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.persistent_paper import TREASURY_HOLD
from ..domain.persistent_paper_treasury import (
    pending_movements,
    reserved_quanta,
    treasury_scale,
    treasury_state,
    validate_projection,
)
from ..domain.strategy import digest
from .paper_order_projection import order_projection
from .paper_snapshot_pages import bind_snapshot
from .persistent_paper_snapshots import (
    account_projection,
    require_history_prefix,
    restore_journal,
)


def verify_account_state(record, *, ancestor_heads=(), registry=None):
    """Restore and compare the native journal before returning an account report."""
    return verified_account_snapshot(record, ancestor_heads=ancestor_heads, registry=registry)[0]


def verified_account_snapshot(record, *, ancestor_heads=(), registry=None):
    """Return the verified report and typed native state from the same restoration."""
    report, artifact = record["report"], record["financial_journal_snapshot"]
    if registry is not None:
        artifact = bind_snapshot(registry, artifact)
    current_treasury = treasury_state(record)
    if (report.get("treasury_reserve_quanta", reserved_quanta(current_treasury)) != reserved_quanta(current_treasury)
            or report.get("current_treasury", current_treasury) != current_treasury):
        raise ValueError("persistent treasury report disagrees with its verified contract")
    metadata = {key: value for key, value in artifact.items() if key != "base64"}
    if (digest(report) != record["report_sha256"] or report["financial_head"] != artifact["head"]
            or report["financial_journal"] != metadata):
        raise ValueError("persistent paper report identity mismatch")
    with TemporaryDirectory(prefix="tradinggym-account-read-") as temporary:
        path = Path(temporary) / "financial.sqlite3"
        native = restore_journal(artifact, record["account_id"], path)
        require_history_prefix(path, ancestor_heads)
        if account_projection(path, record["account_id"]) != report["account"]:
            raise ValueError("persistent report disagrees with canonical account projection")
        scale = treasury_scale(current_treasury)
        holds = [row for row in report["account"]["balances"]
                 if row["class"] == "RESERVATION_HOLD" and row["sub_key"] == TREASURY_HOLD]
        if any(row["asset"] != scale.asset or row.get("atomic_exponent", 6) != scale.atomic_exponent
               for row in holds if int(row["quanta"])):
            raise ValueError("persistent treasury reserve has an incompatible denomination")
        actual = sum(int(row["quanta"]) for row in holds)
        if actual != reserved_quanta(current_treasury):
            raise ValueError("persistent account lost or changed its declared treasury reserve")
        validate_projection(current_treasury, report["account"]["balances"])
        continuity = order_projection(native)
        if report.get("order_continuity", continuity) != continuity:
            raise ValueError("paper order report disagrees with its native lifecycle and holds")
    return {"schema": record["opening_declaration"]["schema"],
            **({"quote_asset": record["opening_declaration"]["quote_asset"]}
               if record["opening_declaration"]["quote_asset"] != "USDT" else {}),
            **({"instruments": record["opening_declaration"]["instruments"]}
               if "instruments" in record["opening_declaration"] else {}),
            "state_id": record["id"], "account_id": record["account_id"],
            "owner_id": record["opening_declaration"]["owner_id"],
            "mandate_id": record["opening_declaration"]["mandate_id"],
            "treasury": current_treasury, "pending_treasury_movements": pending_movements(current_treasury),
            "order_continuity": continuity, "pending_order_ids": continuity["pending_order_ids"],
            "revision": record["revision"], "previous_state_id": record["previous_state_id"],
            "decision_as_of": record["decision_as_of"],
            "request_id": record["request_id"], "recorded_at": record["recorded_at"],
            "report_sha256": record["report_sha256"], "report": report}, native
