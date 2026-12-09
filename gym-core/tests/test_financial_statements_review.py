"""Independent adversarial and rational-oracle review; no accounting approval."""

import json
import random
from copy import deepcopy
from decimal import Inexact, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from gym.adapters.financial_statement_xbrl import parse_instance
from gym.domain.financial_statements import computed_number, number
from gym.services.financial_statements import review_financial_statements
from tests.test_financial_statement_xbrl import context, fact, instance
from tests.test_financial_statements import NOW, adjustment, replace_xml, request


def _adjustments(deltas):
    rows = []
    for index, delta in enumerate(deltas):
        row = adjustment(delta=delta)
        row.update(id=f"review-{index}", event_id=f"review-event-{index}")
        rows.append(row)
    return rows


def _decimal_text(quanta, places):
    digits = str(abs(quanta)).rjust(places + 1, "0")
    result = digits if not places else digits[:-places] + "." + digits[-places:]
    return ("-" if quanta < 0 else "") + result


@pytest.mark.parametrize("deltas", [["1", "-1"], ["-1", "1"],
                                   ["0." + "0" * 31 + "1", "-0." + "0" * 31 + "1"]])
def test_accepted_offsets_survive_wider_intermediates_without_widening_source_inputs(deltas):
    body = request()
    large = "9" * 96
    replace_xml(body, 'id="earnings" decimals="INF" >12', 'id="earnings" decimals="INF" >' + large)
    body["adjustments"] = _adjustments(deltas)
    result = review_financial_statements(body, now=NOW)
    assert Fraction(result["normalized"]["earnings"]["value"]) == Fraction(large)
    assert result["reported"]["earnings"]["value"] == large
    assert result["adjustment_audit"][0]["applied_to_scenario"]
    assert not result["accounting_review_verified"] and not result["funded_authority"]
    with pytest.raises(ValueError, match="bounded"):
        number("1" + "0" * 96)
    with pytest.raises(ValueError, match="bounded"):
        computed_number("9" * 161)


def test_wide_normalized_residual_remains_visible_and_exact():
    body = request()
    delta = "9" * 96
    row = adjustment(target="assets", delta=delta)
    row["category"] = "REPORTED_ERROR_SCENARIO"
    body["adjustments"] = [row]
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "UNRECONCILED"
    assert Fraction(result["normalized"]["assets"]["value"]) == Fraction(delta) + 100
    assert result["normalized_checks"][0]["residual"] == delta
    assert result["reported_checks"][0]["residual"] == "0"


def test_calculation_is_independent_of_ambient_exponent_range_and_inexact_trap():
    body = request()
    replace_xml(body, 'id="assets" decimals="INF" >100', 'id="assets" decimals="INF" >1000')
    body["adjustments"] = _adjustments(["1000000000000000.000000000000000000000000000001"])
    with localcontext() as ambient:
        ambient.prec, ambient.Emax, ambient.Emin = 2, 2, -2
        ambient.traps[Inexact] = True
        result = review_financial_statements(body, now=NOW)
    assert result["reported_checks"][0]["residual"] == "900"
    assert Fraction(result["normalized"]["earnings"]["value"]) == Fraction(body["adjustments"][0]["delta"]) + 12
    assert result["status"] == "UNRECONCILED"


def test_128_signed_adjustment_cases_match_independent_fraction_oracle():
    rng = random.Random(20261209)
    for case in range(128):
        places = (0, 7, 32)[case % 3]
        source = _decimal_text(rng.randrange(-10**50, 10**50), places)
        deltas = [_decimal_text(rng.choice((-1, 1)) * rng.randrange(1, 10**48), places) for _ in range(5)]
        body = request()
        replace_xml(body, 'id="earnings" decimals="INF" >12', 'id="earnings" decimals="INF" >' + source)
        body["adjustments"] = _adjustments(deltas)
        with localcontext() as ambient:
            ambient.prec, ambient.Emax, ambient.Emin = 2, 2, -2
            result = review_financial_statements(body, now=NOW)
        expected = Fraction(source) + sum(map(Fraction, deltas))
        assert Fraction(result["normalized"]["earnings"]["value"]) == expected
        assert Fraction(result["reported"]["earnings"]["value"]) == Fraction(source)


def test_semantically_equal_contexts_do_not_hide_conflicting_duplicate_facts():
    body = request()
    replacement = context("equivalent-context") + fact("Assets", "101", ctx="equivalent-context", identifier="foreign-copy")
    replace_xml(body, "</x:xbrl>", replacement + "</x:xbrl>")
    result = review_financial_statements(body, now=NOW)
    assert result["reason"] == "CONFLICTING_DUPLICATE_FACTS"
    assert set(result["refusal_details"]["fact_ids"]) == {"assets", "foreign-copy"}


def test_same_spelling_in_shadowed_taxonomy_is_not_selected_as_gaap():
    body = request()
    replace_xml(body, '<g:Assets contextRef=', '<g:Assets xmlns:g="https://example.invalid/lookalike" contextRef=')
    result = review_financial_statements(body, now=NOW)
    assert result["reason"] == "EXACT_FACT_CONTEXT_OR_UNIT_NOT_FOUND"


def test_derived_excerpt_cannot_claim_original_document_digest():
    root = Path(__file__).parent / "fixtures/financial_statements"
    manifest = json.loads((root / "aapl-2025-source-manifest.json").read_text())
    excerpt = (root / "aapl-2025-numeric-excerpt.xml").read_text()
    body = request()
    body["xml"] = excerpt
    body["document"].update(uri=manifest["original_url"], sha256=manifest["original_sha256"])
    result = review_financial_statements(body, now=NOW)
    assert result["reason"] == "DOCUMENT_DIGEST_MISMATCH"
    assert result["reported"] == {} and not result["source_authenticity_verified"]


def test_schema_and_footnote_uris_never_open_local_or_remote_resources(monkeypatch):
    import builtins
    import socket

    def forbidden(*_args, **_kwargs):
        raise AssertionError("review parser performed I/O")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    xml = instance(extra='<link:schemaRef xl:type="simple" xl:href="file:///unreadable.xsd"/>'
                         '<link:footnoteLink><link:loc xl:type="locator" xl:href="https://example.invalid/remote#fact"/>'
                         '</link:footnoteLink>')
    result = parse_instance(xml)
    assert result["schema_refs_not_loaded"] == ["file:///unreadable.xsd"]
    assert result["unreviewed_links"] and not result["network_accessed"]
    assert not result["document_semantics_fully_reviewed"]


def test_nonnumeric_disputed_support_is_visible_and_cannot_change_reported_values():
    body = request()
    footnote = '<custom:Note contextRef="year" id="support-note">A disputed explanatory assertion.</custom:Note>'
    replace_xml(body, "</x:xbrl>", footnote + "</x:xbrl>")
    change = adjustment(decision="DISPUTED")
    change["evidence_fact_ids"] = ["support-note"]
    body["adjustments"] = [change]
    before = deepcopy(body)
    result = review_financial_statements(body, now=NOW)
    assert body == before
    assert result["normalized"]["earnings"]["value"] == result["reported"]["earnings"]["value"] == "12"
    assert result["status"] == "UNRESOLVED_ADJUSTMENTS"
    assert result["adjustment_audit"][0]["evidence_locators"][0].endswith("id=support-note;contextRef=year")
    assert not result["accounting_review_verified"]


def test_unit_allowlist_and_currency_scope_remain_explicit():
    body = request()
    replace_xml(body, "iso:USD", "iso:EUR")
    for row in body["selections"]:
        row["unit"] = "EUR"
    result = review_financial_statements(body, now=NOW)
    assert result["all_reported_checks_exact"]
    assert all(row["unit"] == "EUR" for row in result["reported"].values())
    replace_xml(body, "iso:EUR", "iso:XXX")
    for row in body["selections"]:
        row["unit"] = "XXX"
    result = review_financial_statements(body, now=NOW)
    assert result["reason"] == "UNAVAILABLE_OR_UNSUPPORTED_SELECTED_FACT"


def test_unchanged_document_is_not_its_own_restatement():
    body = request()
    body["document"].update(revision=1, supersedes_sha256=[sha256(body["xml"].encode()).hexdigest()])
    with pytest.raises(ValueError, match="self-supersession"):
        review_financial_statements(body, now=NOW)
