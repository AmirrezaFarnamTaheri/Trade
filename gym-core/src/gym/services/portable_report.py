"""A self-contained, script-free view of the existing allowlisted paper evidence."""
import base64
import json
from hashlib import sha256
from html import escape

from .reports import paper_summary

_STYLE = """body{font:16px/1.6 system-ui,sans-serif;max-width:64rem;margin:auto;padding:1.5rem;color:#27231e;background:#faf9f6}h1{line-height:1.2}h2{border-top:1px solid #c9c4bb;padding-top:1.2rem;margin-top:2rem}dl{display:grid;grid-template-columns:minmax(12rem,1fr) 2fr;gap:.6rem}dd{margin:0;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eeece6;padding:1rem}li{margin:.5rem 0}.notice{border-left:4px solid #965322;padding:1rem;background:#f0e8dc}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}caption{text-align:left;font-weight:bold;padding:.5rem 0}th,td{text-align:left;vertical-align:top;padding:.65rem;border-bottom:1px solid #c9c4bb;overflow-wrap:anywhere}bdi{font-variant-numeric:tabular-nums}summary{cursor:pointer}a:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:3px solid #965322;outline-offset:3px}@media(max-width:480px){body{padding:1rem}dl{display:block}dt{font-weight:bold}dd{margin-bottom:.8rem}table{min-width:36rem}}"""

_REFERENCE_STATUS = {
    "RECORDED_CASH_REFERENCE": "Recorded cash reference; no interest modeled",
    "RECORDED_SAME_RUN_REFERENCE": "Same-run value; independent comparison parity not established",
    "SYMBOL_MISMATCH": "Unavailable: asset does not match",
    "CUTOFF_VALUATION_NOT_CURRENT": "Unavailable: the cutoff valuation is not current",
    "MARK_TIME_MISMATCH": "Unavailable: terminal mark times do not match",
    "BASELINE_PROVENANCE_UNAVAILABLE": "Unavailable: baseline fingerprint is missing",
    "UNAVAILABLE": "Unavailable: no valid compatible reference record",
}
_COST_LABELS = {
    "fee_rate": "Modeled fee rate · fraction", "latency_ms": "Latency · milliseconds",
    "max_wait_s": "Maximum wait · seconds", "fee_assumption": "Fee assumption",
    "max_participation": "Maximum participation · fraction", "walk_depth": "Walk recorded depth",
    "carry_remainder": "Carry unfilled remainder", "max_fraction": "Maximum position fraction",
    "vol_target": "Volatility target", "vol_lookback": "Volatility lookback",
    "order_type": "Order type", "maker_fee_rate": "Modeled maker fee rate · fraction",
    "limit_fill_model": "Limit fill model",
}


def _display(value):
    if value is None:
        return "Unavailable"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _facts(values):
    return "<dl>" + "".join(
        "<dt>" + escape(label) + "</dt><dd><bdi dir=\"ltr\">" + escape(_display(value)) + "</bdi></dd>"
        for label, value in values) + "</dl>"


def _amount(value, currency):
    return "Unavailable" if value is None else str(value) + " " + currency


def render_html(out):
    card = paper_summary(out)
    inputs, end = card["inputs"], card["end"] or {}
    unit, review = card["currency"], card["review_context"]
    coverage, holdings, liquidation = review["coverage"], review["terminal_holdings"], review["liquidation"]
    demo = review["source"] == "SYNTHETIC_DEMO"
    scope = ("Synthetic DEMO data cannot support a strategy claim. Use it to inspect the workflow and arithmetic."
             if demo else "This is recorded paper evidence. Independent out-of-sample confirmation is not established by this report.")
    values = [("Run", card["run_id"]), ("Strategy", inputs["strategy"]),
              ("Requested period · UTC", inputs["from"] + " → " + inputs["to"]),
              ("Source store", inputs["store"]), ("Starting cash", _amount(card["starting_cash"], unit)),
              ("Recorded closing equity", _amount(end.get("equity"), unit)),
              ("Recorded net result", _amount(end.get("net"), unit)),
              ("Valuation at run cutoff", card["valuation"]["status"]),
              ("Last valuation mark · UTC", card["valuation"]["as_of"]),
              ("Mark age at cutoff · seconds", card["valuation"]["age_seconds"]),
              ("Modeled fills", card["counts"]["fills"]),
              ("Sampled maximum drawdown · %", card["sampled_drawdown"].get("maximum_percent"))]
    rows = [("Strategy", _amount(end.get("equity"), unit), _amount(end.get("net"), unit),
             card["valuation"]["as_of"], "Recorded marked result · " + card["valuation"]["status"])]
    rows += [("Hold " + ref["asset"], _amount(ref["equity"], unit), _amount(ref["net"], unit),
              "No market mark required" if ref["kind"] == "CASH" else ref["mark_time"],
              _REFERENCE_STATUS[ref["status"]]) for ref in review["references"]]
    reference_table = ("<div class=\"table-wrap\" tabindex=\"0\" role=\"region\" aria-label=\"Same-run reference values\"><table>"
                       "<caption>Recorded values in " + escape(unit) + "</caption><thead><tr>"
                       "<th scope=\"col\">Reference</th><th scope=\"col\">Closing equity</th><th scope=\"col\">Net result</th>"
                       "<th scope=\"col\">Mark · UTC</th><th scope=\"col\">Comparison limits</th></tr></thead><tbody>"
                       + "".join("<tr>" + "".join("<td>" + escape(_display(v)) + "</td>" for v in row) + "</tr>" for row in rows)
                       + "</tbody></table></div>")
    coverage_facts = _facts([
        ("Recorded receipts", card["counts"]["observations"]), ("Qualified receipts", card["counts"]["qualified"]),
        ("Strategy decision bars", card["counts"]["bars"]), ("Closed-bar coverage status", coverage["status"]),
        ("Observed closed buckets", coverage.get("observed_closed_buckets")),
        ("Eligible buckets", coverage.get("eligible_buckets")), ("Observed closed-bar share · 0 to 1", coverage.get("coverage_share")),
    ])
    cost_facts = _facts([(_COST_LABELS[key], value) for key, value in card["cost_assumptions"].items()])
    terminal_facts = _facts([
        ("Remaining base holding", _amount(holdings["base_quantity"], holdings["base_asset"])),
        ("Remaining quote cash", _amount(holdings["quote_quantity"], holdings["quote_asset"])),
        ("Fee-adjusted bid liquidation estimate", _amount(liquidation["equity_estimate"], unit)),
        ("Liquidation estimate status", liquidation["status"]),
        ("Liquidation mark status", liquidation["mark_status"]), ("Exit depth validated", liquidation["depth_validated"]),
    ])
    limitations = "".join("<li>" + escape(text) + "</li>" for text in card["limitations"])
    fingerprints = _facts([("Engine", inputs["engine"]), ("Strategy version", inputs["strategy_version"]),
                           ("Configuration fingerprint", inputs["config_hash"]), ("Market data fingerprint", inputs["data"]),
                           ("Snapshot fingerprint", inputs["snapshots"]), ("Output fingerprint", card["outputs_digest"]),
                           ("Summary checksum", card["summary_digest"])])
    style_hash = base64.b64encode(sha256(_STYLE.encode()).digest()).decode("ascii")
    policy = "default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-" + style_hash + "'"
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"" + escape(policy, quote=True) + "\">"
            "<title>Paper research · " + escape(inputs["symbol"]) + "</title><style>" + _STYLE + "</style></head>"
            "<body><main><p>TradingGYM · Paper research</p><h1>" + escape(inputs["symbol"]) + "</h1>"
            "<p class=\"notice\"><strong>PAPER ONLY · No capital authorized.</strong> "
            "Historical modeled results. This report does not certify profitability or live execution.</p>"
            "<h2>Review question</h2><p>Does this result warrant another bounded research trial?</p><p>" + scope + "</p>"
            "<p>Record the next hypothesis, window, comparator, cost stress, resource budget and stop condition separately. "
            "This report does not decide promotion or change trading authority.</p>"
            + _facts([("Claim ceiling", review["claim_ceiling"]), ("Gate eligible", review["gate_eligible"]),
                      ("Independent confirmation", review["independent_confirmation"])])
            + "<h2>Run and observed outcome</h2>" + _facts(values)
            + "<p>Closing equity is a recorded mark of cash and remaining holdings, not completed sale proceeds.</p>"
            "<h2>Same-run reference values</h2>" + reference_table
            + "<p>The native replay shares a requested window, starting cash and cost model. "
            "The archived asset baseline is reduced: its full input, cost and terminal-position manifest cannot be reconstructed here. "
            "A matching asset, terminal mark and fingerprint permit a descriptive reference only; "
            "they do not establish independent comparison parity or incremental performance. "
            "Other-asset and unrecorded comparators are excluded. Cash has no modeled interest.</p>"
            "<h2>Observation and valuation coverage</h2>" + coverage_facts
            + "<p>Closed-bar presence and qualified receipt counts do not measure continuous availability, stale-quote share "
            "or losses during gaps. Those questions require the original receipt-quality evidence.</p>"
            "<h2>Execution and cost assumptions</h2>" + cost_facts
            + "<p>These are the recorded model assumptions, not verified account fees or executable capacity.</p>"
            "<h2>Terminal holdings and exit limits</h2>" + terminal_facts
            + "<p>The liquidation estimate applies a modeled fee to the recorded bid. No terminal sale was performed, "
            "displayed exit depth was not validated, and a stale mark does not establish current proceeds.</p>"
            "<h2>Limitations</h2><ul>" + limitations + "</ul>"
            "<h2>Evidence fingerprints</h2>" + fingerprints
            + "<p>Fingerprints bind this summary to recorded content; they do not authenticate the market source or certify the strategy.</p>"
            "<details><summary>Allowlisted source summary and fingerprints</summary><pre>"
            + escape(json.dumps(card, ensure_ascii=False, indent=2)) + "</pre></details>"
            "</main></body></html>\n")
