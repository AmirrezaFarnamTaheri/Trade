"""Read-only Workspace projections across all 8 Audit sections, 5 Counterfactual Twins, and Scrubbed Incident Bundles."""

from __future__ import annotations

import re
from typing import Any

from ...domain.bars import qualified
from ...domain.model import book_top, iso, now_utc
from ...domain.portfolio.meta_allocator import AllocationParadigm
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


ALLOCATOR_IMPLEMENTATIONS: tuple[dict[str, str], ...] = (
    {
        "paradigm": AllocationParadigm.STATIC_EQUAL.value,
        "implementation": "STATIC_EQUAL_WEIGHT",
        "model_fidelity": "EXACT",
        "note": "Equal weights over active engines; no covariance estimate is used.",
    },
    {
        "paradigm": AllocationParadigm.EQUAL_RISK_CONTRIBUTION.value,
        "implementation": "ITERATIVE_ERC_ON_SHRUNK_COVARIANCE",
        "model_fidelity": "APPROXIMATE",
        "note": "Iterative ERC on a shrunk covariance built from positionally aligned prefixes.",
    },
    {
        "paradigm": AllocationParadigm.BLACK_LITTERMAN_UNCERTAINTY.value,
        "implementation": "HEURISTIC_CONFIDENCE_TILT",
        "model_fidelity": "HEURISTIC",
        "note": "ERC plus a 0.05-scaled confidence tilt; not a Black-Litterman posterior.",
    },
    {
        "paradigm": AllocationParadigm.OPPORTUNITY_CONDITIONED.value,
        "implementation": "DECAYED_COMBINER_OPPORTUNITY_TILT",
        "model_fidelity": "HEURISTIC",
        "note": "Decayed shrinkage combiner weights scaled by the opportunity score.",
    },
)

UNIMPLEMENTED_ALLOCATOR_LABELS: tuple[str, ...] = ("MVO_SHRINKAGE", "HRP", "HERC", "NCO", "EQUAL_RISK")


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
        "meta_allocator_paradigms": [impl["paradigm"] for impl in ALLOCATOR_IMPLEMENTATIONS],
        "meta_allocator_implementations": list(ALLOCATOR_IMPLEMENTATIONS),
        "covariance_alignment": {
            "method": "POSITIONAL_PREFIX",
            "requires": "a common dated net-return calendar before a risk-weighted allocation",
            "fallback": "DIAGONAL_PRIOR below two observations",
            "caveat": "Streams carry no timestamps; this is not a dated covariance estimate.",
        },
        "unimplemented_allocator_labels": list(UNIMPLEMENTED_ALLOCATOR_LABELS),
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
        "method": "ARITHMETIC_SCENARIO",
        "assumptions": [
            "Inputs are supplied edges and cost assumptions, not observed fills or receipts.",
            "Queue position, venue routing, settlement and ledger effects are not modelled.",
            "A journal-based result requires the account twin, not this calculator.",
        ],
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


FEE_TOTAL_COMPLETE = "COMPLETE"
FEE_TOTAL_QUOTE_ONLY = "QUOTE_ONLY"
_QUOTE_ONLY_REASON = (
    "this slot predates the receipt's base-asset fee valuation, so the total is the quote leg only"
)


def _statement_fees(statement: dict[str, Any], fees: dict[str, Any] | None) -> dict[str, Any]:
    """The complete posted-fee figure for one declared statement version.

    `statement["posted_fees_quote"]` is only ever the quote `EXPENSE_FEE` total. On a venue whose
    contract debits a BUY taker fee in the received (base) asset that single number under-reports
    what the receipt cost, so `commands/paper_pilot.run_receipt` also publishes a `fees` block whose
    `posted_fees_total_quote` is the quote leg plus the base leg valued at the receipt's own mark.

    A slot that carries that block reports both numbers: the quote leg keeps exactly the meaning it
    already had and the total is labelled `COMPLETE`, with the base quanta and the valuation rule
    carried alongside so the desk can show why the total differs from the quote leg. A slot written
    before the block existed reports the quote leg as the total but labels it `QUOTE_ONLY` with a
    reason, so an older slot is never read as a complete cost and no stored slot is rewritten.
    """
    quote_leg = statement.get("posted_fees_quote")
    block = fees if isinstance(fees, dict) else {}
    total = block.get("posted_fees_total_quote")
    if total is None:
        return {
            "posted_fees_quote": quote_leg,
            "posted_fees_total_quote": quote_leg,
            "posted_fees_total_scope": FEE_TOTAL_QUOTE_ONLY,
            "posted_fees_total_reason": _QUOTE_ONLY_REASON,
            "posted_fees_base_quanta": None,
            "posted_fees_base_asset": None,
            "posted_fees_base_quote_quanta": None,
            "posted_fees_valuation_mark_quote": None,
            "posted_fees_valuation_rule": None,
        }
    return {
        "posted_fees_quote": quote_leg if quote_leg is not None else block.get("posted_fees_quote"),
        "posted_fees_total_quote": total,
        "posted_fees_total_scope": FEE_TOTAL_COMPLETE,
        "posted_fees_total_reason": None,
        "posted_fees_base_quanta": block.get("posted_fees_base_quanta"),
        "posted_fees_base_asset": block.get("posted_fees_base_asset"),
        "posted_fees_base_quote_quanta": block.get("posted_fees_base_quote_quanta"),
        "posted_fees_valuation_mark_quote": block.get("valuation_mark_quote"),
        "posted_fees_valuation_rule": block.get("valuation_rule"),
    }


def build_live_operations_projection(
    *,
    generation: dict[str, Any] | None,
    statement: dict[str, Any] | None,
    facts_obtained_at: str,
    fees: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """C5: one immutable market generation plus a declared statement version, every field labelled.

    ``observed`` is something a receipt attests, ``provisional`` is valued from an aging mark,
    ``missing`` is unknown. A response never mixes two generations.

    ``fees`` is the receipt's additive `fees` block, when the slot has one. Without it the fee total
    is the quote leg and is labelled `QUOTE_ONLY` (see `_statement_fees`); a slot is never rewritten.
    """
    if generation is None:
        return {
            "schema": "desk-live-operations/1",
            "funded_authority": False,
            "facts_obtained_at": facts_obtained_at,
            "state": "NO_MARKET_GENERATION",
            "markets": [],
            "statement": None,
            "reason": "no published market generation; the desk does not invent a market",
        }

    markets = []
    for symbol, row in sorted((generation.get("books") or {}).items()):
        qualified = bool(row.get("qualified"))
        markets.append({
            "symbol": symbol,
            "bid": row.get("bid"),
            "ask": row.get("ask"),
            "owner": generation.get("owner"),
            "source": generation.get("source"),
            "published_at": generation.get("as_of"),
            "observation": "observed" if qualified else "missing",
            "reason": None if qualified else row.get("reason", "NOT_QUALIFIED"),
        })

    if statement is None:
        statement_block: dict[str, Any] = {
            "state": "MISSING",
            "reason": "no reconciled statement for this generation",
        }
    else:
        statement_block = {
            "state": "PROVISIONAL" if statement.get("nav_state") != "COMPLETE" else "OBSERVED",
            "nav_marked": statement.get("nav_marked"),
            "nav_liquidation": statement.get("nav_liquidation"),
            "liquidation_state": statement.get("liquidation_state"),
            "unpriced_assets": statement.get("unpriced_assets", []),
            "stale_assets": statement.get("stale_assets", []),
            "reconciliation_state": statement.get("reconciliation_state"),
            "drawdown_state": statement.get("drawdown_state"),
            **_statement_fees(statement, fees),
            "as_of": statement.get("as_of"),
        }

    return {
        "schema": "desk-live-operations/1",
        "funded_authority": False,
        "facts_obtained_at": facts_obtained_at,
        "state": "LIVE",
        "generation_owner": generation.get("owner"),
        "generation_published_at": generation.get("as_of"),
        "markets": markets,
        "statement": statement_block,
        "missing_market_count": sum(1 for market in markets if market["observation"] == "missing"),
    }
