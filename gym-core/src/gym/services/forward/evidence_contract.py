"""Frozen, explicit contracts for newly recorded forward paper cohorts.

The contract is an accounting and reproducibility receipt, not a certificate of
market availability, actual account fees, statistical qualification, or authority.
Legacy registration files are read but never upgraded or overwritten here.
"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ...domain.model import parse_ts
from .._journal_lock import journal_lock
from .io_utils import semantic_engine_digest, write_json_atomic

CONTRACT_SCHEMA = "forward-paper-contract/2"
REGISTRATION_SCHEMA = "prospective-forward-registration/2"
MARK_POLICY = "RECORDED_CAUSAL_QUOTES_ONLY_NO_DATABASE_FALLBACK"
FILL_POLICY = "FRESH_SIDE_AND_DISPLAYED_SIZE"
MAX_MARK_AGE_S = 1800.0
MAX_FILL_AGE_S = 30.0


def canonical_digest(value: dict) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def exact_decimal(value: object, *, name: str, maximum: str) -> str:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} must be a finite nonnegative number") from exc
    if not number.is_finite() or not 0 <= number <= Decimal(maximum):
        raise ValueError(f"{name} must be finite and between 0 and {maximum}")
    return "0" if number == 0 else format(number.normalize(), "f")


def paper_fee_policy(leg_fee_bps: object) -> dict:
    return {"kind": "REGISTERED_PAPER_ASSUMPTION",
            "leg_fee_bps": exact_decimal(leg_fee_bps, name="leg_fee_bps", maximum="9999"),
            "fee_currency": "USDT", "charging_model": "QUOTE_NOTIONAL_EACH_FILLED_LEG",
            "arithmetic": "FLOAT_SHADOW_MODEL", "actual_account_verified": False}


def resolve_registered_fee(registration_path: Path | None, requested: float | None) -> float:
    """Require a new explicit assumption, or resume the exact frozen assumption."""
    if registration_path is None:
        raise ValueError("a registration_path is required for a new forward-paper contract")
    existing = None
    if registration_path.is_file():
        existing = json.loads(registration_path.read_text(encoding="utf-8"))
        if existing.get("schema") != REGISTRATION_SCHEMA:
            raise ValueError("legacy registration cannot be upgraded in place; use a new registration path and cohort")
        if not valid_contract(existing.get("forward_contract")):
            raise ValueError("registration has an invalid or incomplete forward-paper contract")
    if requested is None:
        if existing is None:
            raise ValueError("leg_fee_bps must be explicitly supplied for a new paper registration")
        requested = existing["forward_contract"]["fee_policy"]["leg_fee_bps"]
    return float(paper_fee_policy(requested)["leg_fee_bps"])


def build_forward_contract(*, journal_schema: str, model_sha: str, engine_digest: str,
                           slow_weight: float, ignition_weight: float, slow_universe: tuple[str, ...],
                           ignition_universe: tuple[str, ...], all_symbols: tuple[str, ...],
                           gold_symbol: str, db_path: Path, multi_venue_db: Path | None,
                           leg_fee_bps: float) -> dict:
    slow = exact_decimal(slow_weight, name="slow_weight", maximum="1")
    ignition = exact_decimal(ignition_weight, name="ignition_weight", maximum="1")
    if Decimal(slow) + Decimal(ignition) > 1:
        raise ValueError("slow_weight + ignition_weight must not exceed one")
    return {"schema": CONTRACT_SCHEMA, "journal_schema": journal_schema,
            "model_sha256": model_sha, "engine_digest": engine_digest,
            "configuration": {"slow_weight": slow, "ignition_weight": ignition,
                              "gold_symbol": gold_symbol, "slow_universe": list(slow_universe),
                              "ignition_universe": list(ignition_universe), "all_symbols": list(all_symbols),
                              "market_source": str(db_path.resolve()),
                              "multi_venue_source": str(multi_venue_db.resolve()) if multi_venue_db else None},
            "fee_policy": paper_fee_policy(leg_fee_bps),
            "mark_policy": MARK_POLICY, "max_mark_age_s": MAX_MARK_AGE_S,
            "fill_policy": FILL_POLICY, "max_fill_age_s": MAX_FILL_AGE_S,
            "initial_cash_usdt": "1000", "funded_authority": False}


def valid_contract(contract: object) -> bool:
    if not isinstance(contract, dict) or contract.get("schema") != CONTRACT_SCHEMA:
        return False
    try:
        config = contract["configuration"]
        policy = contract["fee_policy"]
        if policy != paper_fee_policy(policy["leg_fee_bps"]):
            return False
        slow = exact_decimal(config["slow_weight"], name="slow_weight", maximum="1")
        ignition = exact_decimal(config["ignition_weight"], name="ignition_weight", maximum="1")
        if Decimal(slow) + Decimal(ignition) > 1:
            return False
        if any(not isinstance(config[k], list) or not config[k]
               for k in ("slow_universe", "ignition_universe", "all_symbols")):
            return False
        if not config["gold_symbol"] or not config["market_source"] or "multi_venue_source" not in config:
            return False
        for field in ("model_sha256", "engine_digest"):
            value = contract[field]
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                return False
        return (contract["journal_schema"] in ("champion-forward-journal/2", "champion-v2-forward-journal/2")
                and contract["mark_policy"] == MARK_POLICY and contract["max_mark_age_s"] == MAX_MARK_AGE_S
                and contract["fill_policy"] == FILL_POLICY and contract["max_fill_age_s"] == MAX_FILL_AGE_S
                and contract["initial_cash_usdt"] == "1000" and contract["funded_authority"] is False)
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return False


def freeze_registration(path: Path, *, contract: dict, manifest: dict, now: datetime,
                        model_path: Path, model_meta: dict) -> dict:
    if not valid_contract(contract) or semantic_engine_digest(manifest) != contract["engine_digest"]:
        raise ValueError("cannot register an incomplete contract or mismatched engine manifest")
    digest = canonical_digest(contract)
    path.parent.mkdir(parents=True, exist_ok=True)
    with journal_lock(path):
        if path.is_file():
            registration = json.loads(path.read_text(encoding="utf-8"))
            if registration.get("schema") != REGISTRATION_SCHEMA:
                raise ValueError("legacy registration cannot be upgraded in place; use a new registration path and cohort")
            if (registration.get("forward_contract") != contract or registration.get("config_sha256") != digest
                    or registration.get("cohort_id") != digest
                    or registration.get("engine_manifest") != manifest):
                raise ValueError("frozen registration mismatch: code, model, source, fee or configuration changed; use a new cohort")
            if parse_ts(registration["registered_at"]) > now:
                raise ValueError("registration is later than the requested observation")
        else:
            registration = {"schema": REGISTRATION_SCHEMA, "registered_at": now.isoformat(),
                            "registration_written_at": datetime.now(UTC).isoformat(),
                            "cohort_id": digest, "config_sha256": digest, "forward_contract": contract,
                            "engine_digest": contract["engine_digest"], "engine_manifest": manifest,
                            "gru_model_sha256": contract["model_sha256"], "gru_model_path": str(model_path),
                            "gru_model_meta": model_meta, "funded_authority": False, "executor_state": "DISARMED",
                            "executor_state_scope": "VIRTUAL_PAPER_ONLY", "installed_executor_state": "UNOBSERVED",
                            "qualified_for_inference": False}
            write_json_atomic(path, registration)
        receipt_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"cohort_id": digest, "config_sha256": digest, "forward_contract": contract,
            "registration_sha256": receipt_hash, "registered_at": registration["registered_at"],
            "registration_status": "FROZEN_PAPER_CONTRACT", "qualified_for_inference": False,
            "executor_state_scope": "VIRTUAL_PAPER_ONLY", "installed_executor_state": "UNOBSERVED"}


def event_contract_status(record: dict) -> str:
    contract = record.get("forward_contract")
    if contract is None:
        return "LEGACY_CONTRACT_MISSING"
    if not valid_contract(contract):
        return "INVALID_CONTRACT"
    digest = canonical_digest(contract)
    if (record.get("cohort_id") != digest or record.get("config_sha256") != digest
            or record.get("engine_digest") != contract["engine_digest"]
            or record.get("gru_model_sha256") != contract["model_sha256"]
            or record.get("schema") != contract["journal_schema"]):
        return "CONTRACT_IDENTITY_MISMATCH"
    try:
        if parse_ts(record["registered_at"]) > parse_ts(record["as_of"]):
            return "REGISTRATION_AFTER_OBSERVATION"
        if record.get("capture_mode") != "LIVE_CAPTURE":
            return "NON_PROSPECTIVE_AS_OF_CAPTURE"
        delay = (parse_ts(record["recorded_at"]) - parse_ts(record["as_of"])).total_seconds()
        if not 0 <= delay <= MAX_MARK_AGE_S:
            return "CAPTURE_CLOCK_OUT_OF_BOUNDS"
    except (KeyError, TypeError, ValueError):
        return "REGISTRATION_RECEIPT_MISSING"
    receipt = record.get("registration_sha256")
    if (record.get("registration_status") != "FROZEN_PAPER_CONTRACT" or not isinstance(receipt, str)
            or len(receipt) != 64 or any(c not in "0123456789abcdef" for c in receipt)):
        return "REGISTRATION_RECEIPT_MISSING"
    return "RECORDED_CONTRACT_BOUND"
