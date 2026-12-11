"""Adversarial subset conformance, not filing/accounting adjudication."""
from decimal import Decimal, localcontext

import pytest

from gym.adapters.financial_statement_xbrl import parse_instance
from gym.adapters.financial_xml import parse_xml
from gym.domain.financial_statements import (
    GAAP,
    accuracy,
    calendar_boundary,
    concept_contract,
    number,
    residual,
)

PREFIX = '''<x:xbrl xmlns:x="http://www.xbrl.org/2003/instance"
 xmlns:g="http://fasb.org/us-gaap/2025" xmlns:custom="https://example.invalid/taxonomy"
 xmlns:iso="http://www.xbrl.org/2003/iso4217" xmlns:d="http://xbrl.org/2006/xbrldi"
 xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xl="http://www.w3.org/1999/xlink"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'''


def context(identifier="close", *, instant="2025-12-31", start=None, segment="", entity="issuer-1"):
    period = f"<x:instant>{instant}</x:instant>" if start is None else f"<x:startDate>{start}</x:startDate><x:endDate>{instant}</x:endDate>"
    return (f'<x:context id="{identifier}"><x:entity><x:identifier scheme="urn:entity">{entity}</x:identifier>'
            f'{segment}</x:entity><x:period>{period}</x:period></x:context>')


def fact(name="Assets", value="100", *, ctx="close", unit="usd", identifier="assets", decimals="INF", extra=""):
    return f'<g:{name} contextRef="{ctx}" unitRef="{unit}" id="{identifier}" decimals="{decimals}" {extra}>{value}</g:{name}>'


def instance(*facts, contexts=None, extra=""):
    return (PREFIX + (context() if contexts is None else contexts)
            + '<x:unit id="usd"><x:measure>iso:USD</x:measure></x:unit>'
            + extra + "".join(facts or [fact()]) + '</x:xbrl>')


def test_numeric_value_is_not_multiplied_by_accuracy():
    parsed = parse_instance(instance(fact(value="123000000", decimals="-6")))
    row = parsed["facts"][0]
    assert (row["value"], row["scale"], row["decimals"]) == ("123000000", 0, "-6")
    assert row["locator"].endswith("id=assets;contextRef=close")
    assert not parsed["network_accessed"] and not parsed["dts_validated"]
    assert parsed["contexts"]["close"]["end_boundary"] == "2026-01-01T00:00:00"


def test_duration_and_instant_calendar_boundaries_are_distinct():
    assert calendar_boundary("2025-12-31", end=True) == "2026-01-01T00:00:00"
    assert calendar_boundary("2025-01-01", end=False) == "2025-01-01T00:00:00"
    parsed = parse_instance(instance(fact(ctx="year"), contexts=context("year", start="2025-01-01")))
    assert parsed["contexts"]["year"]["timezone"] == "UNSPECIFIED_CALENDAR"


@pytest.mark.parametrize("declaration", [
    '<!DOCTYPE x:xbrl [<!ENTITY bomb "expanded">]>',
    '<!DOCTYPE x:xbrl SYSTEM "https://example.invalid/evil.dtd">',
    '<!DOCTYPE x:xbrl [<!ENTITY secret SYSTEM "file:///etc/passwd">]>',
    '<?fetch https://example.invalid/evil?>',
])
def test_dtd_entities_and_processing_instructions_are_rejected(declaration):
    with pytest.raises(ValueError, match="forbidden"):
        parse_instance(declaration + instance())


def test_no_network_or_files_are_opened_when_schema_is_declared(monkeypatch):
    import builtins
    import socket
    def forbidden(*_args, **_kwargs):
        raise AssertionError("unexpected I/O")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(builtins, "open", forbidden)
    parsed = parse_instance(instance(extra='<link:schemaRef xl:type="simple" xl:href="https://example.invalid/missing.xsd"/>'))
    assert parsed["schema_refs_not_loaded"] == ["https://example.invalid/missing.xsd"]


@pytest.mark.parametrize("xml,reason", [
    ("<html/>", "standalone"),
    ("<x>", "malformed"),
    ('<?xml version="1.0" encoding="ISO-8859-1"?>' + instance(), "UTF-8"),
    (instance().replace('contextRef="close"', 'contextRef="absent"'), "context reference"),
    (instance().replace('unitRef="usd"', 'unitRef="absent"'), "unit reference"),
    (instance(fact(), fact(identifier="assets")), "duplicate XML id"),
    (instance(fact(extra='scale="6"')), "attributes"),
    (instance(fact(extra='precision="6"')), "attributes"),
    (instance(fact(decimals="-19")), "decimals"),
    (instance(fact(value="NaN")), "decimal"),
    (instance(fact(value="1E100")), "decimal"),
    (instance(fact(value="2", extra='xsi:nil="true"')), "nil fact"),
    (instance(fact(extra='xsi:nil="yes"')), "nil flag"),
    (instance(fact(value="<g:Assets>1</g:Assets>")), "nested"),
    (instance(contexts=context(instant="2025-01-01T00:00:00Z")), "date-only"),
    (instance(contexts=context(start="2026-01-01")), "duration"),
    (instance(contexts=context(instant="2025-02-30")), "calendar date"),
])
def test_malformed_unsupported_and_ambiguous_inputs_fail(xml, reason):
    with pytest.raises(ValueError, match=reason):
        parse_instance(xml)


def test_typed_dimension_context_is_visible_and_cannot_be_numeric():
    segment = '<x:segment><d:typedMember dimension="g:Axis"><custom:Value>x</custom:Value></d:typedMember></x:segment>'
    parsed = parse_instance(instance(contexts=context(segment=segment)))
    assert parsed["contexts"]["close"]["status"] == "UNSUPPORTED_CONTEXT"
    assert parsed["facts"][0]["status"] == "UNSUPPORTED_CONTEXT"


def test_unlabelled_fact_identity_cannot_collide_with_a_legal_xml_id():
    xml = instance(fact().replace(' id="assets"', ""), fact(identifier="element-10"))
    parsed = parse_instance(xml)
    assert parsed["facts"][0]["id"].startswith("xml-element:")
    assert len({row["id"] for row in parsed["facts"]}) == 2


def test_explicit_dimensions_preserve_expanded_qnames_and_scoped_namespaces():
    segment = '<x:segment><d:explicitMember xmlns:g="https://example.invalid/rebound" dimension="g:Axis">g:Member</d:explicitMember></x:segment>'
    parsed = parse_instance(instance(contexts=context(segment=segment)))
    assert parsed["contexts"]["close"]["dimensions"] == {
        "{https://example.invalid/rebound}Axis": "{https://example.invalid/rebound}Member"}
    assert parsed["facts"][0]["concept"] == "{" + GAAP + "}Assets"


def test_duplicate_dimensions_refuse_and_custom_local_name_is_not_gaap():
    member = '<d:explicitMember dimension="g:Axis">g:Member</d:explicitMember>'
    with pytest.raises(ValueError, match="duplicate"):
        parse_instance(instance(contexts=context(segment=f"<x:segment>{member}{member}</x:segment>")))
    with pytest.raises(ValueError, match="custom"):
        concept_contract("{https://example.invalid/taxonomy}Assets")


def test_compound_units_and_nonnumeric_facts_are_visible_unreviewed():
    extra = ('<x:unit id="compound"><x:divide><x:unitNumerator><x:measure>iso:USD</x:measure>'
             '</x:unitNumerator><x:unitDenominator><x:measure>x:shares</x:measure>'
             '</x:unitDenominator></x:divide></x:unit>'
             '<custom:Footnote contextRef="close">A &amp; B</custom:Footnote>')
    parsed = parse_instance(instance(fact(unit="compound"), extra=extra))
    assert [row["status"] for row in parsed["facts"]] == ["NONNUMERIC_UNREVIEWED", "UNSUPPORTED_UNIT"]
    assert "text_sha256" in parsed["facts"][0] and parsed["facts"][0]["value"] is None


def test_unqualified_currency_codes_are_not_accepted_as_money():
    parsed = parse_instance(instance().replace("iso:USD", "iso:ZZZ"))
    assert parsed["facts"][0]["status"] == "UNSUPPORTED_UNIT"


@pytest.mark.parametrize("payload", ["x" * 2_000_001, "<x>" * 33 + "</x>" * 33,
                                     "<x>" + "<a/>" * 20_000 + "</x>",
                                     "<x>" + "a" * 600_001 + "</x>"])
def test_resource_limits(payload):
    with pytest.raises(ValueError, match="bounded|resource limit"):
        parse_xml(payload)


def test_exact_arithmetic_does_not_promote_assumed_rounding_to_exact():
    result = residual([({"value": "100", "decimals": "0"}, 1), ({"value": "99.8", "decimals": "0"}, -1)])
    assert result["residual"] == "0.2" and result["within_assumed_rounding"]
    assert result["status"] == "UNRECONCILED" and not result["exact"]
    assert number("-123.45") == Decimal("-123.45")
    assert accuracy("-6") == "-6"


def test_rounding_diagnostic_does_not_use_ambient_decimal_precision():
    with localcontext() as ambient:
        ambient.prec = 1
        result = residual([({"value": "1.04", "decimals": "0"}, 1),
                           ({"value": "0", "decimals": "0"}, -1)])
    assert result["residual"] == "1.04"
    assert result["rounding_to_nearest_bound"] == "1.0"
    assert not result["within_assumed_rounding"]


@pytest.mark.parametrize("value", [True, 1.0, None, "NaN", "Infinity", "1e6", "0." + "0" * 33, "9" * 97])
def test_non_exact_unbounded_decimal_inputs_refuse(value):
    with pytest.raises(ValueError):
        number(value)
