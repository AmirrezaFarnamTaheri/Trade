"""Read exact native policy records without converting simulated executions to facts."""

from datetime import timedelta
from pathlib import Path

from ..domain.decision_workflow import QUOTE, SYMBOLS, amount
from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.persistent_paper import treasury_reserve
from ..domain.strategy import digest
from .autonomous_paper import FAMILY, _response
from .experiment_registry import ExperimentRegistry


def canonical_treasury(value):
    treasury_reserve({"treasury": value})
    return {"minimum_buffer": QUOTE.encode(QUOTE.quanta(amount(value["minimum_buffer"], "minimum buffer"))),
            "liabilities": [{**row, "amount": QUOTE.encode(QUOTE.quanta(amount(row["amount"], "liability amount"))),
                "due_at": iso(instant(row["due_at"]))} for row in sorted(value["liabilities"], key=lambda row: row["liability_id"])]}


def _record(registry, key, kind):
    row = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("selected autonomous registration or result is missing")
    record = registry.read_record(*row)
    if record.get("family") != FAMILY or record.get("record_type") != kind:
        raise ValueError("selected source is not the requested native autonomous record")
    return record


def _select_account(request, report, source):
    native = [row for row in request["accounts"]
              if (row["account_id"], row["venue"]) == (source["account_id"], source["venue_id"])]
    outputs = [row for row in report["accounts"] if (row["scope"]["account_id"], row["scope"]["venue_id"])
               == (source["account_id"], source["venue_id"])]
    if len(native) != 1 or len(outputs) != 1:
        raise ValueError("autonomous account selection must be exact and unambiguous")
    account, output = native[0], outputs[0]
    if account["quote_asset"] != "USDT" or account["quote_exponent"] != 6 or not set(account["symbols"]) <= SYMBOLS:
        raise ValueError("bridge supports only the canonical BTC/ETH-USDT scope")
    if output["treasury"]["reason"] is not None or account["status"] not in ("ACTIVE", "WITHDRAWAL_HALTED"):
        raise ValueError("autonomous source account was unavailable or treasury-blocked")
    return account, output


def _select_target(output, source, at, recorded_at):
    cutoff = instant(source["target_at"])
    if not cutoff <= instant(recorded_at) <= at:
        raise ValueError("autonomous target and result publication must precede the new decision")
    if at - cutoff > timedelta(seconds=source["max_target_age_seconds"]):
        raise ValueError("selected autonomous allocation target is stale")
    targets = [row for row in output["targets"] if instant(row["at"]) == cutoff]
    if len(targets) != 1 or targets[0].get("kind") != "TARGETS" or targets[0].get("status") != "READY":
        raise ValueError("select exactly one READY autonomous allocation target")
    target = targets[0]
    weights = target["weights"]
    if type(weights) is not dict or not 1 <= len(weights) <= 2 or not set(weights) <= SYMBOLS:
        raise ValueError("selected allocation lacks bounded canonical target weights")
    for weight in weights.values():
        amount(weight, "autonomous target weight", ceiling="1")
    return target


def read_bridge_source(root, request, store):
    root = Path(root)
    journal = root / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular autonomous research journal is required")
    source = request["source"]
    with ExperimentRegistry(root, store=store) as registry:
        registration = _record(registry, source["registration_id"], "REGISTRATION")
        result = _record(registry, source["result_id"], "RESULT")
        if result["parent"] != registration["id"] or result["report_sha256"] != source["report_sha256"]:
            raise ValueError("autonomous result does not match the selected registration and report")
        expected = digest({"request": registration["request"], "location": registration["source"]["location"], "store": store})
        if (registration["request_sha256"] != expected
                or digest(registration["source"]) != registration["source_sha256"]):
            raise ValueError("autonomous frozen request or source digest mismatch")
        _response(result, registration, root)
    native, output = _select_account(registration["request"], result["report"], source)
    mandate = request["mandate"]
    if (source["account_id"] != mandate["account_id"]
            or any(registration["request"]["mandate"][key] != mandate[key] for key in ("owner_id", "mandate_id"))):
        raise ValueError("autonomous source cannot cross the declared owner, mandate or account")
    at = instant(request["as_of"])
    start, end = (instant(registration["request"][key]) for key in ("from", "to"))
    if not start <= instant(source["target_at"]) <= end <= instant(registration["recorded_at"]) <= instant(result["recorded_at"]) <= at:
        raise ValueError("autonomous window, registration and result chronology is inconsistent")
    if native["access_expires_at"] is not None and instant(native["access_expires_at"]) <= at:
        raise ValueError("autonomous source access declaration expired before the new decision")
    target = _select_target(output, source, at, result["recorded_at"])
    return {"kind": "NATIVE_AUTONOMOUS_POLICY_ALLOCATION", "autonomous_root": str(root.resolve()),
        "registration_id": registration["id"], "result_id": result["id"], "report_sha256": result["report_sha256"],
        "request_sha256": registration["request_sha256"], "source_sha256": registration["source_sha256"],
        "source_snapshot_sha256": registration["source"]["snapshot_sha256"],
        "source_engine_manifest_sha256": registration["engine_identity"]["manifest_sha256"],
        "source_recorded_at": result["recorded_at"], "source_account_id": native["account_id"],
        "max_target_age_seconds": source["max_target_age_seconds"], "access_expires_at": native["access_expires_at"],
        "source_venue_id": native["venue"], "source_strategy": registration["strategy"],
        "selected_target": target, "selected_target_sha256": digest(target),
        "treasury": canonical_treasury({"minimum_buffer": native["minimum_buffer"], "liabilities": native["liabilities"]}),
        "mapping": request["mapping"], "bridge_request_sha256": digest(request),
        "native_fills_imported": False, "native_balances_imported": False}
