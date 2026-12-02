"""Read-only Workspace projections across all 8 Audit sections, 5 Counterfactual Twins, and Scrubbed Incident Bundles."""

from __future__ import annotations

import re
from typing import Any

from ...domain.bars import qualified
from ...domain.model import book_top, iso, now_utc
from ...domain.strategy import digest
from ..governance.qualification import FAMILY_NULL_BENCHMARKS, QualificationRecord

TWIN_MODES = (
    "NO_TRADE",
    "DELAYED",
    "ALTERNATE_VENUE",
    "BUFFER_EDGE_VS_CENTER",
    "NO_RISK_OVERLAY",
)

_SECRET_KEYS = frozenset({
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "passphrase",
    "password",
    "private_key",
    "secret",
    "token",
    "x_gym_token",
})
_SECRET_VALUE_RE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._-]+|sk-[A-Za-z0-9]{12,}|ghp_[A-Za-z0-9]{16,}|-----BEGIN[^-]+PRIVATE KEY-----)"
)

SPECIALIST_DESK_REGISTRY: tuple[dict[str, str], ...] = (
    {
        "strategy_id": "maker-as-glft",
        "family_id": "MAKER",
        "role": "Continuous passive maker spread capture",
        "controller": "MakerSpecialistController",
    },
    {
        "strategy_id": "rv-cross-venue-arb",
        "family_id": "ARBITRAGE",
        "role": "Cross-venue / cross-quote atomic arbitrage",
        "controller": "RelativeValueArbController",
    },
    {
        "strategy_id": "majors-swing-trend",
        "family_id": "MAJORS_SWING",
        "role": "Majors trend, vol-target & hedged funding",
        "controller": "MajorsSwingController",
    },
    {
        "strategy_id": "rare-ignition-alts",
        "family_id": "RARE_ALTS",
        "role": "High-conviction altcoin ignition & trail",
        "controller": "RareConvictionAltsController",
    },
    {
        "strategy_id": "defensive-macro-hedges",
        "family_id": "DEFENSIVE_MACRO",
        "role": "Gold parity & USDTTMN macro carry buffer",
        "controller": "DefensiveMacroController",
    },
)


def _scrub_value(key: str | None, value: Any) -> Any:
    if key is not None and key.lower() in _SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        return _SECRET_VALUE_RE.sub("[REDACTED]", value)
    if isinstance(value, dict):
        return {str(k): _scrub_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub_value(None, item) for item in value]
    return value


def sanitize_incident_bundle(payload: dict[str, Any]) -> dict[str, Any]:
    """Redact credentials/secrets from any incident export and bind deterministic digest (G29)."""
    if not isinstance(payload, dict):
        raise ValueError("incident payload must be an object")
    clean = _scrub_value(None, payload)
    clean["funded_authority"] = False
    clean["schema"] = "tradinggym-incident-bundle/1"
    return {**clean, "bundle_sha256": digest(clean)}


def build_desk_overview(col, rules, account_observation: dict | None = None) -> dict[str, Any]:
    """Section 1: Consolidated Command Deck summary without mutating or arming custody."""
    now = now_utc()
    limits = col.lim
    healthy_symbols = 0
    for sym in col.books:
        sides = col.books[sym]
        top = book_top(sym, sides["bid"], sides["ask"], now, limits)
        if top is not None and qualified(top):
            healthy_symbols += 1
    fx_top = book_top("USDTTMN", col.books["USDTTMN"]["bid"], col.books["USDTTMN"]["ask"], now, limits) if "USDTTMN" in col.books else None
    fx_mid = str((fx_top.bid + fx_top.ask) / 2) if fx_top is not None and qualified(fx_top) else None
    return {
        "schema": "desk-overview/1",
        "as_of": iso(now),
        "demo": bool(col.demo),
        "funded_authority": False,
        "custody_authority": "DISARMED",
        "custody_mode": "PASSIVE_OBSERVE",
        "markets_observed": len(col.insts),
        "markets_qualified": healthy_symbols,
        "usdttmn_mid": fx_mid,
        "specialists": list(SPECIALIST_DESK_REGISTRY),
        "has_account_observation": account_observation is not None,
    }


def build_strategies_projection() -> dict[str, Any]:
    """Section 2: Multi-engine Specialist & Qualification surface with per-family benchmarks."""
    rows = []
    for entry in SPECIALIST_DESK_REGISTRY:
        rec = QualificationRecord(
            strategy_id=entry["strategy_id"],
            family_id=entry["family_id"],
            research_evidence="EXPLORATORY",
            prospective_evidence="NONE",
            economic_qualification="UNQUALIFIED",
            operational_integration="VERIFIED",
            host_certification="PENDING",
            owner_authorization="DISARMED",
        )
        rows.append({
            **entry,
            "benchmarks": list(FAMILY_NULL_BENCHMARKS[entry["family_id"]]),
            "eligible_for_paper_allocator": rec.eligible_for_paper_allocator,
            "eligible_for_custody_consideration": rec.eligible_for_custody_consideration,
            "qualification": {
                "research_evidence": rec.research_evidence,
                "prospective_evidence": rec.prospective_evidence,
                "economic_qualification": rec.economic_qualification,
                "operational_integration": rec.operational_integration,
                "host_certification": rec.host_certification,
                "owner_authorization": rec.owner_authorization,
            },
        })
    return {
        "schema": "desk-strategies/1",
        "funded_authority": False,
        "specialists": rows,
        "meta_allocator_paradigms": ["MVO_SHRINKAGE", "HRP", "HERC", "NCO", "EQUAL_RISK"],
    }


def build_execution_projection(col) -> dict[str, Any]:
    """Sections 3 & 4: Order lifecycle states and spread/liquidity execution telemetry."""
    now = now_utc()
    limits = col.lim
    spreads: list[dict[str, Any]] = []
    for sym in sorted(col.books):
        sides = col.books[sym]
        top = book_top(sym, sides["bid"], sides["ask"], now, limits)
        if top is None:
            continue
        spreads.append({
            "symbol": sym,
            "spread_bps": str(top.spread_bps),
            "qualified": bool(qualified(top)),
            "flags": sorted(top.flags),
        })
    return {
        "schema": "desk-execution/1",
        "as_of": iso(now),
        "funded_authority": False,
        "spread_telemetry": spreads[:25],
        "lifecycle_invariants": [
            "Submitted -> PartiallyFilled -> Filled",
            "CancelPending -> Cancelled (fixed-origin DELETE)",
            "UnknownOutcome -> Reconciling (blocks duplicate submit)",
        ],
    }


def build_operations_projection(col, rules) -> dict[str, Any]:
    """Sections 5-8: Treasury status, Hedged Margin, Custody Authority & Incident posture."""
    return {
        "schema": "desk-operations/1",
        "as_of": iso(now_utc()),
        "funded_authority": False,
        "treasury": {
            "venue_statuses": ["HEALTHY", "DEGRADED", "WITHDRAWAL_HALTED", "TRADING_HALTED", "RECONCILE_LOCK"],
            "rule": "WITHDRAWAL_HALTED remains locally spendable/closable on-venue while blocked as transfer source.",
        },
        "hedged_margin": {
            "ws8a_paper_ready": True,
            "ws8b_margin_authority_enabled": False,
            "tmn_borrow_stress_paper_ready": True,
            "margin_authority_enabled": False,
            "ipc_contract": "spot-only active; margin compiled-disabled",
        },
        "custody": {
            "authority_state": "Disarmed",
            "operating_mode": "PassiveObserve",
            "implicit_authority_escalation": False,
        },
        "twin_modes": list(TWIN_MODES),
    }


def _bounded_float(raw: Any, name: str, lo: float, hi: float, default: float) -> float:
    val = default if raw is None else float(raw)
    if not lo <= val <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    return val


def run_counterfactual_twins(request: dict[str, Any]) -> dict[str, Any]:
    """Compute all 5 counterfactual twins and multi-shock Stress Lab scenarios (G27, G28)."""
    if not isinstance(request, dict):
        raise ValueError("twins request must be an object")
    gross_bps = _bounded_float(request.get("gross_edge_bps"), "gross_edge_bps", -5000.0, 5000.0, 18.0)
    cost_bps = _bounded_float(request.get("cost_bps"), "cost_bps", 0.0, 2000.0, 6.0)
    delay_decay = _bounded_float(request.get("delay_decay_bps"), "delay_decay_bps", 0.0, 2000.0, 4.5)
    alt_venue_delta = _bounded_float(request.get("alt_venue_edge_bps"), "alt_venue_edge_bps", -2000.0, 2000.0, -2.0)
    buffer_delta = _bounded_float(request.get("buffer_edge_bps"), "buffer_edge_bps", -2000.0, 2000.0, 1.5)
    overlay_save = _bounded_float(request.get("risk_overlay_save_bps"), "risk_overlay_save_bps", -2000.0, 2000.0, 3.0)

    stress = request.get("stress") or {}
    fee_mult = _bounded_float(stress.get("fee_multiplier"), "fee_multiplier", 0.5, 10.0, 1.0)
    spread_mult = _bounded_float(stress.get("spread_multiplier"), "spread_multiplier", 0.5, 10.0, 1.0)
    fill_mult = _bounded_float(stress.get("fill_prob_multiplier"), "fill_prob_multiplier", 0.0, 1.0, 1.0)
    delay_bars = int(_bounded_float(stress.get("delay_bars"), "delay_bars", 0.0, 20.0, 0.0))
    crash_shock = _bounded_float(stress.get("crash_shock_bps"), "crash_shock_bps", -5000.0, 0.0, 0.0)
    depeg_bps = _bounded_float(stress.get("usdt_depeg_bps"), "usdt_depeg_bps", -5000.0, 5000.0, 0.0)
    outage_penalty = 10.0 if bool(stress.get("venue_outage")) else 0.0

    baseline_net = gross_bps - cost_bps
    stressed_cost = cost_bps * fee_mult * (0.5 + 0.5 * spread_mult)
    stressed_gross = gross_bps * fill_mult - (delay_bars * delay_decay) + crash_shock * 0.1 + depeg_bps * 0.05 - outage_penalty
    stressed_net = stressed_gross - stressed_cost

    twins = {
        "NO_TRADE": round(0.0, 4),
        "DELAYED": round(baseline_net - delay_decay, 4),
        "ALTERNATE_VENUE": round(baseline_net + alt_venue_delta, 4),
        "BUFFER_EDGE_VS_CENTER": round(baseline_net + buffer_delta, 4),
        "NO_RISK_OVERLAY": round(baseline_net - overlay_save, 4),
    }
    return {
        "schema": "desk-counterfactual-twins/1",
        "funded_authority": False,
        "read_only": True,
        "baseline_net_bps": round(baseline_net, 4),
        "stressed_net_bps": round(stressed_net, 4),
        "stress_inputs": {
            "fee_multiplier": fee_mult,
            "spread_multiplier": spread_mult,
            "fill_prob_multiplier": fill_mult,
            "delay_bars": delay_bars,
            "crash_shock_bps": crash_shock,
            "usdt_depeg_bps": depeg_bps,
            "venue_outage": bool(stress.get("venue_outage")),
        },
        "twins_net_bps": twins,
    }
