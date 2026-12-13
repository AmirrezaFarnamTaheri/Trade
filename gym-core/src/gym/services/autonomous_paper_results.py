"""Shared result and conservation contracts for autonomous PAPER replay modes."""

from fractions import Fraction

from ..adapters.run_store import save_run
from .trading.account_twin import decimal_amount


def capture_intent(intents, intent):
    """Retain the same per-account bounded evidence in both replay modes."""
    if len(intents) >= 4096:
        raise ValueError("generated strategy intent count exceeds 4096 per account")
    intents.append(intent)


def _conservation(account, treasury, replay):
    quote = account["quote_asset"]
    opening = Fraction(account["opening_cash"])
    scale = 10**account["quote_exponent"]
    investable = Fraction(treasury["investable_quanta"], scale) if replay is not None else Fraction(0)
    inventory = {asset: Fraction(row["quantity"]) for asset, row in account["opening_holdings"].items()}
    observed = {quote: investable, **inventory}
    minimum_quote = investable
    postings = replay["result"]["postings"] if replay is not None else []
    for row in postings:
        asset = row["ccy"]
        observed[asset] = observed.get(asset, Fraction(0)) + Fraction(row["amount"])
        if observed[asset] < 0:
            raise ValueError("native replay overspent an account asset")
        minimum_quote = min(minimum_quote, observed[quote])
    actual = ({asset: Fraction(amount) for asset, amount in replay["result"]["balances"].items()}
              if replay is not None else {quote: Fraction(0), **inventory})
    if any(observed.get(asset, 0) != actual.get(asset, 0) for asset in observed.keys() | actual.keys()):
        raise ValueError("native portfolio postings do not exactly reconcile to balances")
    baseline = treasury["ladder"]["baseline"]
    paid = Fraction(sum(row["paid_on_time_quanta"] + row["paid_late_quanta"] for row in baseline["liabilities"]), scale)
    remaining = Fraction(baseline["balances"][0]["available_quanta"], scale) - investable
    quote_effects = sum((Fraction(row["amount"]) for row in postings if row["ccy"] == quote), Fraction(0))
    combined = actual[quote] + remaining
    if remaining < 0 or opening - paid + quote_effects != combined:
        raise ValueError("treasury and trading cash partitions do not conserve quote currency")
    balances = {asset: decimal_amount(value) for asset, value in actual.items()}
    balances[quote] = decimal_amount(combined)
    return {"status": "EXACT", "quote_asset": quote, "opening_cash": decimal_amount(opening),
        "trading_opening_cash": decimal_amount(investable), "modeled_liability_payments": decimal_amount(paid),
        "treasury_closing_cash": decimal_amount(remaining), "trading_quote_postings": decimal_amount(quote_effects),
        "minimum_trading_quote_cash": decimal_amount(minimum_quote), "combined_balances": balances,
        **({"opening_holdings": {asset: decimal_amount(quantity) for asset, quantity in inventory.items()}} if inventory else {}),
        "identity": "opening cash - modeled liabilities + trading quote postings = combined closing quote cash",
        "liability_payments_executed": False}


def native_result(root, account, treasury, out, intents):
    conservation = _conservation(account, treasury, out)
    path = save_run(out, root / "runs" / "portfolios")
    fills = sum(row["fills"] for row in out["result"]["markets"].values())
    running = all(row["running_at"] is not None for row in out["result"]["markets"].values())
    reason = None if fills else "INSUFFICIENT_HISTORY" if not running else "NO_EXECUTABLE_FILL" if intents else "STRATEGY_NO_TRADE"
    return {"status": "REPLAYED" if fills else "NO_TRADE", "reason": reason,
        "run_id": out["run_id"], "outputs_digest": out["outputs_digest"], "run_artifact": str(path.relative_to(root)),
        "native_engine": out["inputs"]["engine"], "native_inputs": out["inputs"], "portfolio": out["result"],
        "generated_intents": intents, "targets": [row for row in out["result"].get("policy_events", []) if row["kind"] == "TARGETS"],
        "conservation": conservation}


def report_result(registration, results):
    request = registration["request"]
    return {"status": "REPLAYED" if any(row["status"] == "REPLAYED" for row in results) else "NO_TRADE",
        "accounts": results, "source": registration["source"], "hypotheses": registration["hypotheses"],
        "strategy": registration["strategy"], "mandate": request["mandate"],
        "accounting": "NATIVE_PORTFOLIO_BOOKED_NOTIONAL_V1", "treasury_scope": "EXACT_READ_ONLY_LIQUIDITY_SCENARIO",
        "execution_rounding": "NATIVE_DECIMAL_BOOKED_NOTIONAL_NOT_FINANCIAL_QUANTA",
        "cross_account_capacity": "INDEPENDENT_REPLAY_SCENARIOS_NOT_SHARED_MARKET_CAPACITY",
        "effect_scope": "ISOLATED_HISTORICAL_PAPER_RESEARCH", "financial_account_updated": False,
        "funded_authority": False, "order_submitted": False, "promotion_authority": False,
        "owner_authenticated": False, "source_authenticity_verified": False, "prospective_efficacy": "NOT_ESTABLISHED",
        "persistent_working_account_recovery": False, "implicit_fx_or_conditional_receivable_spending": False}
