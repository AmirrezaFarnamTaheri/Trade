"""Ranked paper entries share one cash reserve and one modeled loss budget."""
import json
from decimal import ROUND_UP, Decimal, Inexact, Rounded, localcontext

import pytest

from gym.cli import main
from gym.domain.artifact_evaluation import evaluate_artifact
from gym.domain.portfolio.paper_sizing import (
    cashflow_returns,
    portfolio_sizing,
    rebalance_preview,
)


def request():
    return {"model": "portfolio-sizing", "parameters": {
        "quote_currency": "USDT", "equity": "1000", "cash": "500",
        "total_risk_fraction": "0.03", "cash_buffer_fraction": "0.1",
        "max_allocation_fraction": "0.4", "fee_rate": "0", "slippage_rate": "0",
        "candidates": [{"symbol": symbol, "entry_price": "100", "stop_price": "90",
                        "risk_fraction": "0.02", "max_position_fraction": "0.3",
                        "quantity_step": "0.1"} for symbol in ("BTCUSDT", "ETHUSDT")]}}


def test_joint_risk_budget_prevents_individually_feasible_overspending():
    out = evaluate_artifact(request())["result"]
    assert [r["gross_base_quantity"] for r in out["allocations"]] == [Decimal(2), Decimal(1)]
    assert out["entry_cash_quote"] == 300 and out["modeled_loss_quote"] == 30
    assert out["remaining_cash_quote"] == 200
    assert out["cash_reserve_quote"] == 100 and not out["existing_exposure_verified"]


def test_shared_cash_reserve_and_rank_order_are_preserved():
    artifact = request()
    artifact["parameters"]["total_risk_fraction"] = "0.9"
    artifact["parameters"]["cash"] = "350"
    out = evaluate_artifact(artifact)["result"]
    assert [r["gross_base_quantity"] for r in out["allocations"]] == [Decimal(2), Decimal("0.5")]
    assert out["remaining_cash_quote"] == 100
    artifact["parameters"]["candidates"].reverse()
    assert evaluate_artifact(artifact)["result"]["allocations"][0]["symbol"] == "ETHUSDT"


def test_total_allocation_cap_fees_slippage_rounding_and_zero_capacity():
    artifact = request()
    artifact["parameters"].update(max_allocation_fraction="0.15", fee_rate="0.001", slippage_rate="0.005")
    out = evaluate_artifact(artifact)["result"]
    assert out["entry_cash_quote"] <= 150
    assert out["allocations"][0]["gross_base_quantity"] == Decimal("1.4")
    assert out["allocations"][0]["net_base_quantity"] == Decimal("1.3986")
    assert out["allocations"][1]["status"] == "NO_CAPACITY"
    artifact["parameters"]["cash"] = "50"
    assert evaluate_artifact(artifact)["result"]["entry_cash_quote"] == 0


@pytest.mark.parametrize("change", ["duplicate", "mixed_currency", "float", "extra", "empty", "too_many", "zero_risk"])
def test_ambiguous_or_unbounded_portfolios_fail(change):
    artifact = request()
    params = artifact["parameters"]
    if change == "duplicate":
        params["candidates"][1]["symbol"] = "BTCUSDT"
    elif change == "mixed_currency":
        params["candidates"][1]["symbol"] = "ETHTMN"
    elif change == "float":
        params["cash"] = 500.0
    elif change == "extra":
        params["candidates"][0]["approved"] = True
    elif change == "empty":
        params["candidates"] = []
    elif change == "too_many":
        params["candidates"] *= 51
    else:
        params["total_risk_fraction"] = "0"
    with pytest.raises(ValueError):
        evaluate_artifact(artifact)


def test_portfolio_cli_has_no_store_or_order_effect(tmp_path, capsys):
    source = tmp_path / "allocation.json"
    source.write_text(json.dumps(request()))
    data = tmp_path / "unused"
    assert main(["--data", str(data), "paper-research", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["funded_authority"] is False and report["order_submitted"] is False
    assert not data.exists()


def direct_rebalance_request():
    return {"quote_currency": "USDT", "cash": "1000", "reserved_cash": "5", "fee_rate": "0.01", "positions": [
        {"symbol": "BTCUSDT", "held": "10", "reserved": "8", "target_weight": "0", "bid": "10",
         "ask": "11", "quantity_step": "1", "minimum_quote": "1"},
        {"symbol": "ETHUSDT", "held": "0", "reserved": "0", "target_weight": "0.9", "bid": "10",
         "ask": "11", "quantity_step": "1", "minimum_quote": "1"}]}


@pytest.mark.parametrize("model", ["portfolio", "rebalance", "cashflow"])
@pytest.mark.parametrize("hostile_context", ["precision", "exponents", "traps"])
def test_direct_financial_calculations_are_context_independent(model, hostile_context):
    if model == "portfolio":
        parameters = request()["parameters"]
        parameters.update(fee_rate="0.001", slippage_rate="0.005")
        calculate = lambda: portfolio_sizing(**parameters)
    elif model == "rebalance":
        calculate = lambda: rebalance_preview(direct_rebalance_request())
    else:
        calculate = lambda: cashflow_returns("USDT", "2025-01-01T00:00:00Z", "2025-01-03T00:00:00Z",
            "100", "230", [{"at": "2025-01-02T00:00:00Z", "equity_before_flow": "110",
                            "flow_quote": "100", "equity_after_flow": "210"}])
    with localcontext() as context:
        context.prec = 160
        expected = calculate()
    with localcontext() as context:
        if hostile_context == "precision":
            context.prec, context.rounding = 4, ROUND_UP
        elif hostile_context == "exponents":
            context.Emax, context.Emin = 2, -2
        else:
            context.traps[Inexact] = context.traps[Rounded] = True
        before = context.copy()
        assert calculate() == expected
        assert (context.prec, context.rounding, context.Emax, context.Emin, dict(context.traps), dict(context.flags)) == (
            before.prec, before.rounding, before.Emax, before.Emin, dict(before.traps), dict(before.flags))
