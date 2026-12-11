"""Portable paper reports are escaped, script-free and allowlisted."""
import asyncio
import base64
import json
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser

import pytest
from aiohttp.test_utils import TestClient, TestServer

from gym.adapters.run_store import save_run
from gym.adapters.store import SegmentWriter
from gym.api.server import make_app
from gym.cli import main
from gym.domain.sim import CostModel
from gym.domain.strategy import digest
from gym.services.collector import Collector
from gym.services.paper import paper
from gym.services.portable_report import render_html
from gym.services.reports import economic_report, paper_summary
from gym.services.rules import RuleService
from tests.portable_report_fixtures import portable_review_cases
from tests.support import START, market_db, quote_history


def test_portable_exports_keep_optional_execution_assumptions(tmp_path):
    db = market_db(tmp_path, quote_history(n=100))
    try:
        cost = CostModel(order_type="limit", maker_fee_rate=Decimal("0.0002"),
                         max_participation=Decimal("0.25"), max_fraction=Decimal("0.3"))
        out = paper(db, "BTCUSDT", START, START + timedelta(minutes=17), resolution="1min",
                    fast=2, slow=3, cost=cost)
        out["inputs"]["cost"]["private_notes"] = "private-canary"
        expected = {**cost.describe(), "max_wait_s": "60.0"}
        card = paper_summary(out)
        assert card["cost_assumptions"] == expected
        html = render_html(out)
        assert "private-canary" not in html
        exported = json.loads(unescape(html.split("<pre>", 1)[1].split("</pre>", 1)[0]))
        assert exported["cost_assumptions"] == expected
    finally:
        db.c.close()


def test_html_download_requires_token_and_uses_the_existing_allowlisted_report(tmp_path):
    db = market_db(tmp_path, quote_history(n=180))
    out = paper(db, "BTCUSDT", START, START + timedelta(minutes=29), resolution="1min", fast=2, slow=3)
    out["private_notes"] = "private-canary"
    save_run(out, tmp_path / "runs")
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])

    async def check():
        async with TestClient(TestServer(make_app(col, RuleService(db), "tok", tmp_path / "runs"))) as client:
            route = "/api/runs/" + out["run_id"] + "/summary.html"
            assert (await client.get(route)).status == 403
            result = await client.get(route, headers={"X-Gym-Token": "tok"})
            assert result.status == 200 and result.content_type == "text/html"
            assert await result.text() == render_html(out)
            assert result.headers["Cache-Control"] == "no-store"
            assert result.headers["Content-Disposition"].endswith('.html"')
            assert (await client.get(route, headers={"X-Gym-Token": "tok", "Host": "evil.example"})).status == 403
            (tmp_path / "runs" / (out["run_id"] + ".json")).write_text(json.dumps({**out, "run_id": "forged"}), encoding="utf-8")
            assert (await client.get(route, headers={"X-Gym-Token": "tok"})).status == 400
    try:
        asyncio.run(check())
    finally:
        db.c.close()


def test_portable_report_escapes_fields_and_omits_private_records(tmp_path, capsys):
    db = market_db(tmp_path, quote_history(n=180))
    try:
        out = paper(db, "BTCUSDT", START, START + timedelta(minutes=29), resolution="1min", fast=2, slow=3)
    finally:
        db.c.close()
    out["private_notes"] = "private-canary"
    out["warnings"].append("private-canary")
    html = render_html(out)
    assert "private-canary" not in html
    assert "<script" not in html and "http://" not in html and "https://" not in html
    assert paper_summary(out)["summary_digest"] in html
    assert "PAPER ONLY" in html and "default-src 'none'" in unescape(html)
    assert 'name="viewport"' in html
    out["inputs"]["symbol"] = '<img src=x onerror="alert(1)">'
    assert "<img" not in render_html(out) and "&lt;img" in render_html(out)
    out["inputs"]["symbol"] = "BTCUSDT"
    live = tmp_path / "data" / "live"
    save_run(out, live / "runs")
    target = tmp_path / "paper.html"
    args = ["--data", str(live.parent), "summary", out["run_id"], "--format", "html", "--output", str(target)]
    assert main(args) == 0
    assert target.read_text(encoding="utf-8") == render_html(out)
    assert main(args) == 2
    assert not (live / "research.sqlite3").exists()
    assert main(["--data", str(live.parent), "summary", out["run_id"]]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert json.loads(lines[-1])["summary_digest"] == paper_summary(out)["summary_digest"]


@pytest.mark.parametrize("format", ["json", "html"])
@pytest.mark.parametrize("content", ["{}", "null", "[]", "[" * 1100 + "]" * 1100])
def test_malformed_summary_is_rejected_without_partial_output(tmp_path, capsys, format, content):
    root = tmp_path / "live" / "runs"
    root.mkdir(parents=True)
    (root / ("0" * 16 + ".json")).write_text(content)
    output = tmp_path / "report.html"
    assert main(["--data", str(tmp_path), "summary", "0" * 16,
                 "--format", format, "--output", str(output)]) == 2
    assert "error:" in capsys.readouterr().err and not output.exists()


@pytest.fixture
def review_cases(tmp_path):
    return portable_review_cases(tmp_path)


def test_review_context_exposes_exact_same_run_evidence_without_new_qualification(review_cases):
    out = review_cases["current-open"]
    before = deepcopy(out)
    evidence, card = economic_report(out), paper_summary(out)
    review = card["review_context"]
    cash, hold = review["references"]
    assert cash["net"] == "0" and cash["status"] == "RECORDED_CASH_REFERENCE"
    assert hold["net"] == out["baselines"]["hold BTC"]["end"]["net"]
    assert hold["status"] == "RECORDED_SAME_RUN_REFERENCE"
    assert hold["parity"] == "NOT_ESTABLISHED" and hold["incremental_performance_claim"] is None
    assert Decimal(out["result"]["end"]["net"]) < Decimal(hold["net"]), "positive result alone does not beat the holding reference"
    assert review["coverage"]["coverage_share"] == evidence["observed_bar_coverage"]["coverage_share"] == "1"
    assert review["terminal_holdings"]["base_quantity"] == out["result"]["balances"]["BTC"]
    assert Decimal(review["terminal_holdings"]["base_quantity"]) > 0
    assert review["liquidation"]["equity_estimate"] == evidence["liquidation"]["equity_estimate"]
    assert Decimal(review["liquidation"]["equity_estimate"]) < Decimal(card["end"]["equity"])
    assert review["liquidation"]["depth_validated"] is False
    assert review["claim_ceiling"] == "NONE" and review["gate_eligible"] is False
    assert card["performance"] == {k: v for k, v in json.loads(json.dumps(evidence["performance"]), parse_float=str).items() if k != "ledger"}
    html = render_html(out)
    assert "Synthetic DEMO data cannot support a strategy claim" in html
    assert "independent comparison parity not established" in html
    assert out == before, "rendering cannot mutate the canonical run"
    assert card["summary_digest"] == digest({k: v for k, v in card.items() if k != "summary_digest"})


@pytest.mark.parametrize("name,status", [
    ("stale-cutoff", "CUTOFF_VALUATION_NOT_CURRENT"),
    ("missing-baseline-lineage", "BASELINE_PROVENANCE_UNAVAILABLE"),
    ("missing-terminal-mark", "CUTOFF_VALUATION_NOT_CURRENT"),
])
def test_incomplete_records_withhold_reference_comparisons(review_cases, name, status):
    card = paper_summary(review_cases[name])
    hold = card["review_context"]["references"][1]
    assert hold["status"] == status
    assert hold["net"] is None and hold["equity"] is None
    assert hold["incremental_performance_claim"] is None
    html = render_html(review_cases[name])
    assert "Unavailable" in html
    if name == "stale-cutoff":
        assert card["review_context"]["coverage"]["coverage_share"] == "0.75"
        assert card["valuation"]["status"] == "STALE" and card["valuation"]["age_seconds"] == "610.0"
    if name == "missing-terminal-mark":
        assert card["end"] is None
        assert card["review_context"]["liquidation"]["equity_estimate"] is None
        assert "<dt>Recorded closing equity</dt><dd><bdi dir=\"ltr\">Unavailable</bdi>" in html


@pytest.mark.parametrize("change,expected", [("symbol", "SYMBOL_MISMATCH"), ("mark", "MARK_TIME_MISMATCH"), ("missing", "UNAVAILABLE")])
def test_reference_mismatch_is_not_treated_as_compatible(review_cases, change, expected):
    out = review_cases["current-open"]
    if change == "symbol":
        out["baselines"]["hold BTC"]["symbol"] = "ETHUSDT"
    elif change == "mark":
        out["baselines"]["hold BTC"]["end"]["mark_time"] = "2026-10-29T09:10:50.000000Z"
    else:
        out["baselines"].pop("hold BTC")
    reference = paper_summary(out)["review_context"]["references"][1]
    assert reference["status"] == expected and reference["net"] is None


def test_new_allowlist_excludes_private_baselines_holdings_and_malformed_money(review_cases):
    out = review_cases["current-open"]
    out["result"]["balances"]["client_secret"] = "private-canary"
    out["result"]["end"]["net_liquidation_estimate"] = "private-canary"
    out["baselines"]["private-canary"] = {"end": {"net": "9999", "equity": "10999"}, "private_note": "private-canary"}
    out["baselines"]["hold BTC"]["client_secret"] = "private-canary"
    out["inputs"]["auxiliary_evidence"]["baselines"]["BTCUSDT"] = "private-canary"
    card = paper_summary(out)
    assert "private-canary" not in json.dumps(card) and "private-canary" not in render_html(out)
    assert card["review_context"]["liquidation"]["status"] == "UNAVAILABLE"
    assert card["review_context"]["references"][1]["status"] == "BASELINE_PROVENANCE_UNAVAILABLE"


class _PortableDocument(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def test_enhanced_report_preserves_csp_first_pre_summary_and_exact_values(review_cases):
    for out in review_cases.values():
        html = render_html(out)
        document = _PortableDocument()
        document.feed(html)
        assert not {tag for tag, _ in document.tags} & {"script", "form", "iframe", "img", "link", "object", "embed"}
        assert all(not key.lower().startswith("on") and key not in {"src", "href", "action"}
                   for _, attrs in document.tags for key in attrs)
        policy = next(attrs["content"] for tag, attrs in document.tags if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy")
        style = html.split("<style>", 1)[1].split("</style>", 1)[0]
        expected = base64.b64encode(sha256(style.encode()).digest()).decode("ascii")
        assert policy == "default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-" + expected + "'"
        exported = json.loads(unescape(html.split("<pre>", 1)[1].split("</pre>", 1)[0]))
        assert exported == paper_summary(out)
        assert exported["cost_assumptions"]["max_wait_s"] == "60.0"
        assert exported["summary_digest"] == digest({k: v for k, v in exported.items() if k != "summary_digest"})
        if out["result"]["end"]:
            assert out["result"]["end"]["equity"] in html
        assert 'scope="col"' in html and 'role="region"' in html
