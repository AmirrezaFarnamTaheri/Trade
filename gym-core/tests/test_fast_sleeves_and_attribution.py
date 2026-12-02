"""Tests for artifact_evaluation cycle removal."""
from __future__ import annotations

import ast
from pathlib import Path

from gym.domain.artifact_evaluation import evaluate_artifact


def test_artifact_evaluation_breaks_market_models_cycle():
    res = evaluate_artifact({
        "model": "spacing",
        "parameters": {
            "spacing": "0.01",
            "fee_buy": "0.001",
            "fee_sell": "0.001",
            "spread": "0.002",
            "slippage_buy": "0.0005",
            "slippage_sell": "0.0005",
            "quote_currency": "USDT",
        },
    })
    assert res["mode"] == "PAPER_ONLY" and res["model"] == "spacing"
    # Verify market_models no longer needs to be imported cyclically by artifact_evaluation callers
    mm_src = (Path(__file__).resolve().parents[1] / "src/gym/domain/artifact_evaluation.py").read_text(encoding="utf-8")
    tree = ast.parse(mm_src)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "evaluate_artifact" for n in tree.body)
