"""Artifact evaluation dispatcher separated from market_models primitives (breaks domain cycle)."""
from __future__ import annotations

import inspect

from .forecast_evaluation import (
    forecast_calibration,
    historical_direction_diagnostics,
    historical_network_diagnostics,
)
from .market_models import (
    fields,
    financing,
    implied_fx,
    liquidity,
    position_sizing,
    roundtrip_spacing,
    trade_economics,
)
from .offline_policy_evaluation import logged_policy_diagnostics
from .portfolio import cashflow_returns, portfolio_sizing
from .research_arithmetic import research_decimal_context


def evaluate_artifact(artifact):
    fields(artifact, "model parameters")
    models = {
        "liquidity": liquidity,
        "spacing": roundtrip_spacing,
        "fx": implied_fx,
        "financing": financing,
        "position-sizing": position_sizing,
        "trade-economics": trade_economics,
        "portfolio-sizing": portfolio_sizing,
        "cashflow-returns": cashflow_returns,
        "forecast-calibration": forecast_calibration,
        "historical-direction-calibration": historical_direction_diagnostics,
        "historical-network-calibration": historical_network_diagnostics,
        "logged-policy-diagnostics": logged_policy_diagnostics,
    }
    name = artifact["model"]
    if not isinstance(name, str) or name not in models:
        raise ValueError("unknown paper market model")
    function = models[name]
    fields(artifact["parameters"], " ".join(inspect.signature(function).parameters))
    with research_decimal_context(160):
        result = function(**artifact["parameters"])
    return {
        "mode": "PAPER_ONLY",
        "funded_authority": False,
        "order_submitted": False,
        "model": name,
        "result": result,
    }
