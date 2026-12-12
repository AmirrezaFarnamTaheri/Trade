"""Immutable documentary review receipts bound to verified canonical PAPER holdings."""

import json
from fractions import Fraction
from pathlib import Path

from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.persistent_paper import account_publication_cutoff
from ..domain.portfolio_evidence_review import (
    MAX_REVIEWS,
    SCHEMA,
    validate_consumption,
    validate_request,
)
from ..domain.portfolio_review_routing import (
    holding_exposure,
    review_item,
    route_reviews,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_verification import verify_account_state
from .persistent_paper import read_paper_account
from .portfolio_evidence_sources import capture_review_sources
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PORTFOLIO_EVIDENCE_REVIEW_V1"


def _records(registry, account_id, request_id):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.store')=? ORDER BY seq LIMIT ?",
        (FAMILY, account_id, registry.store, MAX_REVIEWS + 1))
    count, previous, found = 0, None, []
    for row in rows:
        count += 1
        if count > MAX_REVIEWS:
            raise ValueError("portfolio review history exceeds its bounded scope")
        previous = registry.read_record(*row)
        if previous["request_id"] == request_id:
            found.append(previous)
            if len(found) > 1:
                raise ValueError("duplicate portfolio review request identity")
    return count, previous, found


def _source_account(account):
    return {**{key: account[key] for key in ("state_id", "revision", "account_id", "owner_id", "mandate_id",
                                            "recorded_at", "decision_as_of", "report_sha256")},
            "financial_head": account["report"]["financial_head"],
            "financial_journal_sha256": account["report"]["financial_journal"]["sha256"],
            "balances": account["report"]["account"]["balances"]}


def _response(registry, record):
    report = record["report"]
    source = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (record["parent"],)).fetchone()
    if source is None:
        raise ValueError("portfolio review canonical source is missing")
    state = registry.read_record(*source)
    if (record["record_type"] != "REVIEW" or record.get("family") != FAMILY
            or digest(report) != record["report_sha256"]
            or state.get("family") != ACCOUNT_FAMILY or state.get("record_type") != "ACCOUNT_STATE"):
        raise ValueError("portfolio review no longer matches its canonical source")
    account = verify_account_state(state, registry=registry)
    if report["source_account"] != _source_account(account):
        raise ValueError("portfolio review no longer matches its canonical source")
    _validate_saved_request(registry, record, account)
    return {"schema": SCHEMA, "record_id": record["id"], "request_id": record["request_id"],
            "account_id": record["account_id"], "request_sha256": record["request_sha256"],
            "report_sha256": record["report_sha256"], "report": report}


def _validate_saved_request(registry, record, account):
    request, report = record["request"], record["report"]
    validate_request(request)
    identity = digest({"request": request, "evidence_root": record["evidence_root"], "store": registry.store})
    bindings = ((record["request_sha256"], identity), (record["request_id"], request["request_id"]),
                (record["account_id"], account["account_id"]),
                (request["expected_account_revision"], account["revision"]),
                (report["as_of"], request["as_of"]), (report["expires_at"], request["expires_at"]))
    if (any(actual != expected for actual, expected in bindings)
            or any(request[key] != account[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("portfolio review request crosses its canonical account or operation scope")
    consumed = instant(report["consumed_at"])
    validate_consumption(request, consumed)
    if consumed > instant(record["recorded_at"]) or instant(request["as_of"]) < instant(account["recorded_at"]):
        raise ValueError("portfolio review receipt has inconsistent publication chronology")


def _validate_account(request, account, previous, consumed_at):
    if any(request[key] != account[key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("portfolio review cannot cross the initialized account mandate")
    if request["expected_account_revision"] != account["revision"]:
        raise ValueError("stale expected account revision")
    cutoff = account_publication_cutoff(account)
    if previous:
        cutoff = max(cutoff, instant(previous["report"]["consumed_at"]),
                     instant(previous["request"]["as_of"]), instant(previous["recorded_at"]))
    if instant(request["as_of"]) < cutoff:
        raise ValueError("review cutoff precedes authoritative account or prior review history")
    validate_consumption(request, consumed_at)


def _report(request, account, sources, consumed_at):
    exposure = holding_exposure(account["report"]["account"], request["marks"])
    minimum = Fraction(request["minimum_exposure_share"])
    items = [review_item(event, sources[event["event_id"]], exposure, minimum)
             for event in sorted(request["events"], key=lambda row: row["event_id"])]
    pending = sum(item["status"].startswith("REVIEW_") for item in items)
    return {"status": "REVIEW_REQUIRED" if pending else "NO_REVIEW_TRIGGERED", "source_account": _source_account(account),
            "as_of": request["as_of"], "consumed_at": iso(consumed_at), "expires_at": request["expires_at"],
            "quote_asset": "USDT", "gross_holding_value_quote": str(exposure["total"]) if exposure["total"] is not None else None,
            "missing_mark_assets": exposure["missing_assets"], "marks": request["marks"],
            "minimum_exposure_share": request["minimum_exposure_share"], "items": items,
            "routing": route_reviews(items, request["routes"]), "arithmetic": "EXACT_RATIONAL",
            "valuation_basis": "SUPPLIED_BID_MARKS_GROSS_HOLDINGS_NOT_NET_NAV_OR_EXECUTABLE_CASH",
            "exposure_association": "DECLARED_LINK_NOT_CAUSAL_ATTRIBUTION_EVENT_EXPOSURES_OVERLAP",
            "rules_basis": "EXPLICIT_THRESHOLDS_OR_EXACT_CASE_SENSITIVE_LITERAL_MATCHING",
            "facts_authenticity_verified": False, "rights_verified": False, "owner_authenticated": False,
            "materiality_calibration": "NOT_ESTABLISHED", "review_performed": False,
            "financial_account_updated": False, "order_submitted": False, "funded_authority": False,
            "strategy_qualification_granted": False, "promotion_authority": False}


def _append(registry, request, identity, account, sources, consumed_at, source_path):
    report = _report(request, account, sources, consumed_at)
    package = Path(__file__).resolve().parents[1]
    manifest = compute_reproducibility_manifest(package, ("gym.services.portfolio_evidence_review",),
                                               lockfile=package.parents[1] / "uv.lock")
    report["source_manifest_sha256"] = manifest["manifest_sha256"]
    report = json.loads(json.dumps(report, allow_nan=False))
    if len(json.dumps(report).encode()) > 1024 * 1024:
        raise ValueError("portfolio review report exceeds one MiB")
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        latest = registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.account_id')=? "
            "AND json_extract(body,'$.store')=? ORDER BY seq DESC LIMIT 1",
            (ACCOUNT_FAMILY, account["account_id"], registry.store)).fetchone()
        if latest != (account["state_id"],):
            raise ValueError("account changed before review publication; use a fresh request")
        record = registry.append("RESEARCH_NOTES", account["state_id"], {"family": FAMILY, "record_type": "REVIEW",
            "account_id": request["account_id"], "request_id": request["request_id"], "request": request,
            "request_sha256": identity, "evidence_root": source_path, "source_identity": manifest,
            "report": report, "report_sha256": digest(report)})
        result = _response(registry, record)
        registry.conn.commit()
        return result
    except BaseException:
        registry.conn.rollback()
        raise


def _assess(registry, request, source_path, consumed_at):
    identity = digest({"request": request, "evidence_root": source_path, "store": registry.store})
    count, previous, found = _records(registry, request["account_id"], request["request_id"])
    account = read_paper_account(registry.root, request["account_id"], store=registry.store)
    if found:
        if found[0]["request_sha256"] != identity or found[0]["request"] != request:
            raise ValueError("portfolio review identity is already bound to different inputs")
        return _response(registry, found[0])
    if count >= MAX_REVIEWS:
        raise ValueError("portfolio review budget exhausted")
    _validate_account(request, account, previous, consumed_at)
    sources = capture_review_sources(request, source_path, registry.store, consumed_at)
    return _append(registry, request, identity, account, sources, consumed_at, source_path)


def assess_portfolio_evidence(root, request, *, evidence_root, store="demo"):
    """Append a source-bound observational review; exact retries return the historical receipt."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    journal = Path(root) / "experiments.sqlite3"
    if journal.is_symlink() or not journal.is_file():
        raise ValueError("an existing regular paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "portfolio-evidence-review"),
          ExperimentRegistry(root, store=store) as registry):
        return _assess(registry, request, str(Path(evidence_root).resolve()), now_utc())
