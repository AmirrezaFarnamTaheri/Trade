"""Strict request/result adapter for read-only claim dependency assessment."""

import json
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from ...domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.market_models import decimal
from ...domain.model import now_utc
from ...domain.venue_contracts import InstrumentMaster
from .assessment import assess_claim_exposure
from .contracts import (
    ClaimRegistry,
    ClaimTerms,
    ClaimVersion,
    DependencyEdge,
    DependencyNode,
    EvidenceBinding,
    GraphRef,
    Holding,
    Party,
    ProductVersion,
    RecordValidity,
    StressScenario,
    Valuation,
    VersionRef,
    instant,
)

CLAIM_SCHEMA = "tradinggym-claim-dependencies/1"
MAX_REQUEST_BYTES = 1024 * 1024


def _keys(row, names):
    if type(row) is not dict or set(row) != set(names.split()):
        raise ValueError("claim JSON fields do not match the strict schema")


def _time(value):
    if type(value) is not str:
        raise ValueError("claim timestamp requires an ISO-8601 string")
    result = datetime.fromisoformat(value)
    instant(result)
    return result


def _ref(value):
    if value is None:
        return None
    _keys(value, "id version")
    return VersionRef(**value)


def _scale(value):
    _keys(value, "asset atomic_exponent")
    return AssetScaleSpec(**value)


def _scope(value):
    _keys(value, "environment venue_id account_id")
    return LedgerScope(FinancialEnvironment(value["environment"]), value["venue_id"], value["account_id"])


def _validity(value):
    _keys(value, "known_at effective_from effective_until review_by evidence_id")
    result = {name: None if value[name] is None else _time(value[name])
              for name in ("known_at", "effective_from", "effective_until", "review_by")}
    return RecordValidity(**result, evidence_id=value["evidence_id"])


def _rows(value, parser, limit=4096):
    if type(value) is not list or len(value) > limit:
        raise ValueError("bounded JSON array required")
    return tuple(parser(row) for row in value)


def _decimal(value):
    if type(value) is not str:
        raise ValueError("instrument amount requires an exact decimal string")
    if len(value) > 64:
        raise ValueError("instrument amount exceeds the 64-character plain-decimal limit")
    return decimal(value, "instrument amount")


def _product(value):
    _keys(value, "ref instrument quantity_scale validity")
    raw = value["instrument"]
    _keys(raw, "venue symbol underlying_id issuer product_kind trading_calendar price_decimals qty_decimals "
          "min_qty min_notional market_order_enabled post_only_supported custody_eligible")
    instrument = InstrumentMaster(**{**raw, "min_qty": _decimal(raw["min_qty"]), "min_notional": _decimal(raw["min_notional"])})
    return ProductVersion(_ref(value["ref"]), instrument, _scale(value["quantity_scale"]), _validity(value["validity"]))


def _party(value):
    _keys(value, "status node")
    return Party(value["status"], _ref(value["node"]))


def _claim(value):
    _keys(value, "ref product beneficiary_id issuer custodian claim_scale terms dependency_coverage dependency_ids validity")
    terms = value["terms"]
    _keys(terms, "segregation lien rehypothecation seniority redemption enforceability route_eligibility")
    return ClaimVersion(
        _ref(value["ref"]), _ref(value["product"]), value["beneficiary_id"], _party(value["issuer"]),
        _party(value["custodian"]), _scale(value["claim_scale"]), ClaimTerms(**terms), value["dependency_coverage"],
        _rows(value["dependency_ids"], lambda item: item), _validity(value["validity"]),
    )


def _node(value):
    _keys(value, "ref kind dependency_coverage dependency_ids validity")
    return DependencyNode(_ref(value["ref"]), value["kind"], value["dependency_coverage"],
                          _rows(value["dependency_ids"], lambda item: item), _validity(value["validity"]))


def _edge(value):
    _keys(value, "edge_id source target materiality validity")
    _keys(value["source"], "kind ref")
    return DependencyEdge(value["edge_id"], GraphRef(value["source"]["kind"], _ref(value["source"]["ref"])),
                          _ref(value["target"]), value["materiality"], _validity(value["validity"]))


def _binding(value):
    _keys(value, "evidence_id source_id series subject kind unit context_id observation_id document_sha256")
    return EvidenceBinding(**value)


def _registry(value):
    _keys(value, "registry_id revision owner_id scope products claims nodes edges evidence")
    return ClaimRegistry(value["registry_id"], value["revision"], value["owner_id"], _scope(value["scope"]),
                         _rows(value["products"], _product), _rows(value["claims"], _claim),
                         _rows(value["nodes"], _node), _rows(value["edges"], _edge), _rows(value["evidence"], _binding))


def _valuation(value):
    if value is None:
        return None
    _keys(value, "scale numerator denominator validity")
    return Valuation(_scale(value["scale"]), value["numerator"], value["denominator"], _validity(value["validity"]))


def _holding(value):
    _keys(value, "holding_id economic_id owner_id scope claim quantity_scale quantity_quanta valuation "
          "ownership_evidence_id observed_at snapshot_ref")
    return Holding(**{**value, "scope": _scope(value["scope"]), "claim": _ref(value["claim"]),
                      "quantity_scale": _scale(value["quantity_scale"]), "valuation": _valuation(value["valuation"]),
                      "observed_at": _time(value["observed_at"])})


def _scenario(value):
    _keys(value, "scenario_id failed_nodes")
    return StressScenario(value["scenario_id"], _rows(value["failed_nodes"], _ref))


def evaluate_claim_exposure_body(body, *, evidence_resolver=None, projected_holdings=None):
    """Return exact JSON values. Only an internal journal adapter supplies projections.

    Raw JSON cannot assert reconciled balances, evidence availability or approval.
    It may describe a fixture, but every such holding remains explicitly unverified.
    """
    _keys(body, "schema as_of consumed_at max_balance_age_seconds registry holdings stress_scenarios")
    if body["schema"] != CLAIM_SCHEMA:
        raise ValueError("unsupported claim dependency schema")
    supplied = _rows(body["holdings"], _holding)
    if projected_holdings is not None and supplied:
        raise ValueError("do not mix caller balances with a journal projection")
    result = assess_claim_exposure(
        _registry(body["registry"]), supplied if projected_holdings is None else projected_holdings,
        _rows(body["stress_scenarios"], _scenario, 256), as_of=_time(body["as_of"]), consumed_at=_time(body["consumed_at"]),
        max_balance_age_seconds=body["max_balance_age_seconds"], evidence_resolver=evidence_resolver,
    )
    projection = None if projected_holdings is None else [asdict(row) for row in projected_holdings]
    canonical = json.dumps({"request": body, "journal_projection": projection}, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"), allow_nan=False, default=lambda value: value.isoformat())
    return {"schema": CLAIM_SCHEMA, "input_sha256": sha256(canonical.encode("ascii")).hexdigest(), **result}


def _journal_binding(value):
    from .sources import JournalClaimBinding

    _keys(value, "quantity_scale claim valuation ownership_evidence_id")
    return JournalClaimBinding(_scale(value["quantity_scale"]), _ref(value["claim"]),
                               _valuation(value["valuation"]), value["ownership_evidence_id"])


def evaluate_claim_journals_body(body, *, financial_path, evidence_path, bindings, store="live", clock=now_utc):
    """Convenience bridge over existing journals; neither path is initialized.

    The request must contain no caller holdings. Strict binding records map every
    positive scoped journal asset to its claim and declared valuation. Each
    source is read in its own consistent snapshot, not a cross-database commit.
    """
    from .sources import EvidenceJournalReader, holdings_from_journal

    _keys(body, "schema as_of consumed_at max_balance_age_seconds registry holdings stress_scenarios")
    if body["schema"] != CLAIM_SCHEMA or type(body["holdings"]) is not list or body["holdings"]:
        raise ValueError("journal assessment requires the claim schema and an empty holdings array")
    registry = _registry(body["registry"])
    projected = holdings_from_journal(Path(financial_path), registry.scope, registry.owner_id,
                                      _rows(bindings, _journal_binding))
    with EvidenceJournalReader(Path(evidence_path), store=store, clock=clock) as reader:
        return evaluate_claim_exposure_body(body, projected_holdings=projected, evidence_resolver=reader.resolve_observation)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate claim JSON key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def load_claim_request(path: Path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("claim request requires an existing regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError("claim request exceeds the 1 MiB byte limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except RecursionError as error:
        raise ValueError("claim request nesting exceeds the JSON parser limit") from error
