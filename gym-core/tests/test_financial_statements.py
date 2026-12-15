"""Statement workflow fixtures are synthetic and are not expert accounting labels."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import localcontext
from hashlib import sha256

import pytest

from gym.domain.financial_statement_review import CASH, CASH_CHANGE, TOTAL_EQUITY
from gym.domain.financial_statements import GAAP, PROFILE
from gym.services.financial_statements import review_financial_statements
from gym.services.research_protocol import ResearchProtocol
from tests.test_financial_statement_xbrl import context, fact, instance

NOW = datetime(2026, 12, 9, tzinfo=UTC)


def selection(label, concept, *, start="2025-12-31", end="2025-12-31", basis="INSTANT", unit="USD", dimensions=None):
    return {"label": label, "concept": "{" + GAAP + "}" + concept, "unit": unit,
            "context": {"basis": basis, "start": start, "end": end, "dimensions": dimensions or {}}}


def request():
    contexts = context("close") + context("open", instant="2024-12-31") + context("year", start="2025-01-01")
    definitions = [
        ("assets", "Assets", "100", "close"),
        ("liabilities", "Liabilities", "60", "close"),
        ("equity", "StockholdersEquity", "35", "close"),
        ("nci", "MinorityInterest", "5", "close"),
        ("total", "LiabilitiesAndStockholdersEquity", "100", "close"),
        ("opening", CASH, "10", "open"),
        ("closing", CASH, "14", "close"),
        ("change", CASH_CHANGE, "4", "year"),
        ("earnings", "NetIncomeLoss", "12", "year"),
        ("sbc", "ShareBasedCompensation", "3", "year"),
    ]
    xml = instance(*(fact(name, value, ctx=ctx, identifier=label) for label, name, value, ctx in definitions), contexts=contexts)
    selections = []
    for label, name, _value, ctx in definitions:
        if ctx == "year":
            selections.append(selection(label, name, start="2025-01-01", basis="DURATION"))
        elif ctx == "open":
            selections.append(selection(label, name, start="2024-12-31", end="2024-12-31"))
        else:
            selections.append(selection(label, name))
    return {"profile": PROFILE, "xml": xml,
            "document": {"uri": "urn:synthetic:financial-statements:v1", "sha256": sha256(xml.encode()).hexdigest(),
                         "authority": "UNKNOWN", "published_at": "2026-02-01T12:00:00Z", "revision": 0,
                         "supersedes_sha256": [], "rights": {"status": "DECLARED_ALLOWED",
                         "uses": ["RESEARCH_READ", "DERIVE", "STORE"], "basis": "Project-owned synthetic fixture", "expires_at": None}},
            "entity": {"scheme": "urn:entity", "identifier": "issuer-1"}, "as_of": "2026-03-01T00:00:00Z",
            "selections": selections, "adjustments": [], "evidence_export": None,
            "checks": [{"id": "balance", "kind": "BALANCE_SHEET", "bindings": {"assets": "assets", "liabilities_and_equity": "total"}},
                       {"id": "equity", "kind": "EQUITY_BRIDGE", "bindings": {"assets": "assets", "liabilities": "liabilities", "equity": "equity", "noncontrolling_interest": "nci"}},
                       {"id": "cash", "kind": "CASH_ROLLFORWARD", "bindings": {"opening": "opening", "closing": "closing", "change": "change"}}]}


def replace_xml(body, old, new):
    body["xml"] = body["xml"].replace(old, new)
    body["document"]["sha256"] = sha256(body["xml"].encode()).hexdigest()


def adjustment(*, decision="DECLARED_ACCEPTED", target="earnings", delta="3"):
    return {"id": "adjust-sbc", "event_id": "event-sbc", "selection": target, "delta": delta, "unit": "USD",
            "category": "EARNINGS_NORMALIZATION", "reason": "Declared noncash addback scenario; not holder cash flow",
            "proposer": "analyst-a", "reviewer": "reviewer-b", "decision": decision,
            "decision_reason": "Synthetic scenario decision; no accounting approval", "evidence_fact_ids": ["sbc"]}


def test_exact_statement_equity_and_cash_reconcile_without_creating_authority():
    body = request()
    original = deepcopy(body)
    result = review_financial_statements(body, now=NOW)
    assert body == original
    assert result["status"] == "RECONCILED_REVIEW_REQUIRED"
    assert len(result["reported_checks"]) == 3
    assert all(row["residual"] == "0" and row["exact"] for row in result["reported_checks"])
    assert result["reported"]["opening"]["context"]["end_boundary"] == "2025-01-01T00:00:00"
    assert not result["accounting_review_verified"] and not result["funded_authority"]
    assert not result["source_authenticity_verified"] and not result["rights_verified"]


def test_accepted_normalization_is_separate_and_dispute_is_not_applied():
    body = request()
    accepted, disputed = adjustment(), adjustment(decision="DISPUTED", delta="8")
    disputed.update(id="disputed", event_id="separate-disputed-event")
    body["adjustments"] = [accepted, disputed]
    result = review_financial_statements(body, now=NOW)
    assert result["reported"]["earnings"]["value"] == "12"
    assert result["normalized"]["earnings"]["value"] == "15"
    assert result["status"] == "UNRESOLVED_ADJUSTMENTS"
    assert result["unresolved_adjustment_ids"] == ["disputed"]
    assert [row["applied_to_scenario"] for row in result["adjustment_audit"]] == [True, False]
    assert result["adjustment_audit"][1]["scenario_after"] == "15"
    assert all(row["evidence_locators"] and not row["reviewer_identity_verified"] for row in result["adjustment_audit"])


@pytest.mark.parametrize("decision", ["PROPOSED", "DISPUTED", "REJECTED"])
def test_nonaccepted_decisions_preserve_original_amount(decision):
    body = request()
    body["adjustments"] = [adjustment(decision=decision)]
    result = review_financial_statements(body, now=NOW)
    assert result["normalized"]["earnings"]["value"] == "12"
    assert not result["adjustment_audit"][0]["applied_to_scenario"]


def test_normalized_balance_failure_remains_visible():
    body = request()
    change = adjustment(target="assets")
    change["category"] = "REPORTED_ERROR_SCENARIO"
    body["adjustments"] = [change]
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "UNRECONCILED"
    assert result["reported_checks"][0]["residual"] == "0"
    assert result["normalized_checks"][0]["residual"] == "3"


@pytest.mark.parametrize("mutation,reason", [
    (lambda row: row.update(reviewer=None), "distinct declared reviewer"),
    (lambda row: row.update(reviewer="analyst-a"), "distinct declared reviewer"),
    (lambda row: row.update(unit="EUR"), "selected unit"),
    (lambda row: row.update(selection="closing"), "accounting concept"),
    (lambda row: row.update(evidence_fact_ids=["absent"]), "actual facts"),
    (lambda row: row.update(delta=3.0), "decimal"),
    (lambda row: row.update(delta="0"), "nonzero"),
    (lambda row: row.update(decision=True), "decision"),
])
def test_ambiguous_or_unauditable_adjustments_refuse(mutation, reason):
    body, change = request(), adjustment()
    mutation(change)
    body["adjustments"] = [change]
    with pytest.raises(ValueError, match=reason):
        review_financial_statements(body, now=NOW)


def test_duplicate_economic_event_cannot_count_twice():
    body = request()
    other = adjustment()
    other["id"] = "second-id"
    body["adjustments"] = [adjustment(), other]
    with pytest.raises(ValueError, match="double-count"):
        review_financial_statements(body, now=NOW)


@pytest.mark.parametrize("delta", ["-0.000000000000000000000000000001", "999999999999999999999999999999"])
def test_normalization_remains_exact_under_hostile_ambient_precision(delta):
    body = request()
    body["adjustments"] = [adjustment(delta=delta)]
    with localcontext() as ambient:
        ambient.prec = 2
        result = review_financial_statements(body, now=NOW)
    expected = "11.999999999999999999999999999999" if delta.startswith("-") else "1000000000000000000000000000011"
    assert result["normalized"]["earnings"]["value"] == expected


@pytest.mark.parametrize("mutation,reason", [
    (lambda body: body["document"].update(sha256="a" * 64), "DOCUMENT_DIGEST_MISMATCH"),
    (lambda body: body["entity"].update(identifier="another-issuer"), "EXACT_FACT_CONTEXT_OR_UNIT_NOT_FOUND"),
    (lambda body: body["document"]["rights"].update(status="UNKNOWN"), "USAGE_RIGHTS_UNAVAILABLE"),
    (lambda body: body["document"]["rights"].update(uses=["RESEARCH_READ"]), "USAGE_RIGHTS_UNAVAILABLE"),
    (lambda body: body["document"]["rights"].update(expires_at="2026-12-08T00:00:00Z"), "EXPIRED_USAGE_RIGHTS"),
    (lambda body: body.update(as_of="2026-01-01T00:00:00Z"), "DOCUMENT_NOT_AVAILABLE_AT_DECLARED_CUTOFF"),
    (lambda body: body.update(as_of="2027-01-01T00:00:00Z"), "DOCUMENT_NOT_AVAILABLE_AT_DECLARED_CUTOFF"),
    (lambda body: body["selections"][0].update(concept="{https://example.invalid/custom}Assets"), "UNREVIEWED_CONCEPT"),
    (lambda body: body["selections"][0]["context"].update(basis="DURATION", start="2025-01-01"), "CONCEPT_PERIOD_MISMATCH"),
    (lambda body: body["selections"][0].update(unit="EUR"), "EXACT_FACT_CONTEXT_OR_UNIT_NOT_FOUND"),
])
def test_missing_conflicting_or_forbidden_evidence_abstains(mutation, reason):
    body = request()
    mutation(body)
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "UNAVAILABLE" and result["reason"] == reason


def test_duplicate_conflicting_facts_refuse_without_hash_tiebreak():
    body = request()
    replace_xml(body, "</x:xbrl>", fact("Assets", "101", identifier="conflict") + "</x:xbrl>")
    result = review_financial_statements(body, now=NOW)
    assert result["reason"] == "CONFLICTING_DUPLICATE_FACTS"
    assert result["refusal_details"]["fact_ids"] == ["assets", "conflict"]


def test_equal_duplicates_keep_both_locators_but_accuracy_disagreement_refuses():
    body = request()
    replace_xml(body, "</x:xbrl>", fact("Assets", "100.0", identifier="corroborating") + "</x:xbrl>")
    result = review_financial_statements(body, now=NOW)
    assert len(result["reported"]["assets"]["locators"]) == 2
    replace_xml(body, 'id="corroborating" decimals="INF"', 'id="corroborating" decimals="-6"')
    assert review_financial_statements(body, now=NOW)["reason"] == "CONFLICTING_DUPLICATE_FACTS"


def test_nil_is_not_zero_and_missing_dimension_is_not_consolidated():
    body = request()
    replace_xml(body, 'id="assets" decimals="INF" >100', 'id="assets" decimals="INF" xsi:nil="true">')
    assert review_financial_statements(body, now=NOW)["reason"] == "UNAVAILABLE_OR_UNSUPPORTED_SELECTED_FACT"
    body = request()
    body["selections"][0]["context"]["dimensions"] = {"{" + GAAP + "}Axis": "{" + GAAP + "}Member"}
    assert review_financial_statements(body, now=NOW)["reason"] == "EXACT_FACT_CONTEXT_OR_UNIT_NOT_FOUND"


def test_unit_kind_spoof_cannot_masquerade_as_money():
    body = request()
    replace_xml(body, 'iso:USD', 'x:shares')
    assert review_financial_statements(body, now=NOW)["reason"] == "CONCEPT_UNIT_MISMATCH"


def test_cash_off_by_one_day_and_scope_mismatch_refuse():
    body = request()
    replace_xml(body, "2024-12-31", "2025-01-01")
    body["selections"][5]["context"].update(start="2025-01-01", end="2025-01-01")
    with pytest.raises(ValueError, match="calendar boundaries"):
        review_financial_statements(body, now=NOW)
    body = request()
    replace_xml(body, CASH + " ", "CashAndCashEquivalentsAtCarryingValue ")
    replace_xml(body, "</g:" + CASH + ">", "</g:CashAndCashEquivalentsAtCarryingValue>")
    for row in body["selections"][5:7]:
        row["concept"] = "{" + GAAP + "}CashAndCashEquivalentsAtCarryingValue"
    with pytest.raises(ValueError, match="accounting concept"):
        review_financial_statements(body, now=NOW)


def test_owner_equity_needs_nci_and_total_equity_cannot_double_count_it():
    body = request()
    body["checks"][1]["bindings"]["noncontrolling_interest"] = None
    with pytest.raises(ValueError, match="explicit NCI"):
        review_financial_statements(body, now=NOW)
    body = request()
    replace_xml(body, "<g:StockholdersEquity ", "<g:" + TOTAL_EQUITY + " ")
    replace_xml(body, "</g:StockholdersEquity>", "</g:" + TOTAL_EQUITY + ">")
    body["selections"][2]["concept"] = "{" + GAAP + "}" + TOTAL_EQUITY
    with pytest.raises(ValueError, match="count NCI twice"):
        review_financial_statements(body, now=NOW)


def test_restated_document_needs_explicit_chain_and_never_claims_authentication():
    body = request()
    body["document"].update(revision=1)
    with pytest.raises(ValueError, match="predecessor"):
        review_financial_statements(body, now=NOW)
    body["document"]["supersedes_sha256"] = ["a" * 64]
    result = review_financial_statements(body, now=NOW)
    assert result["document_revision_status"] == "DECLARED_RESTATEMENT_UNVERIFIED"
    assert not result["source_authenticity_verified"]


def export_request(body):
    return {"source_id": "synthetic-statement", "subject": "issuer-1",
            "calendar_boundary_convention": "UTC_SURROGATE_DECLARED",
            "supersedes_by_label": {row["label"]: [] for row in body["selections"]}}


def test_evidence_candidates_validate_and_keep_original_reported_amounts():
    body = request()
    body["adjustments"] = [adjustment()]
    body["evidence_export"] = export_request(body)
    result = review_financial_statements(body, now=NOW)
    exported = result["evidence_export"]
    assert exported["status"] == "DRAFT_DECLARED" and not exported["ingested"]
    earnings = next(row for row in exported["observations"] if row["evidence"]["reporting_context"]["concept"] == "NetIncomeLoss")
    assert earnings["value"] == "12"
    assert earnings["evidence"]["measure"]["scale"] == 0
    assert len(exported["observations"]) == 10 and not exported["normalized_adjustments_exported"]
    assert not exported["historical_installation_knowledge_established"]
    assert any(key.startswith("xbrl_") for key in exported["concept_mapping"])


def test_evidence_export_needs_explicit_storage_rights_calendar_and_revision_links():
    body = request()
    body["evidence_export"] = export_request(body)
    body["document"]["rights"]["uses"].remove("STORE")
    assert review_financial_statements(body, now=NOW)["reason"] == "EVIDENCE_STORAGE_RIGHTS_UNAVAILABLE"
    body["document"]["rights"]["uses"].append("STORE")
    body["evidence_export"]["calendar_boundary_convention"] = "ACTUAL_UTC"
    with pytest.raises(ValueError, match="surrogate"):
        review_financial_statements(body, now=NOW)
    body["evidence_export"]["calendar_boundary_convention"] = "UTC_SURROGATE_DECLARED"
    body["document"].update(revision=1, supersedes_sha256=["a" * 64])
    with pytest.raises(ValueError, match="predecessors"):
        review_financial_statements(body, now=NOW)


def test_draft_observations_use_native_receipts_and_explicit_restatement_chain(tmp_path):
    body = request()
    body["evidence_export"] = export_request(body)
    first = review_financial_statements(body, now=NOW)["evidence_export"]["observations"]
    clock = {"at": NOW}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        ids = ledger.ingest_observations({"observations": first})["imported_ids"]
        earnings = first[8]
        reference = {key: earnings[key] for key in ("source_id", "series", "subject", "kind", "unit")}
        assert ledger.resolve_observation(reference, datetime.fromisoformat(body["as_of"]))["reason"] == "MISSING_EVIDENCE"
        assert ledger.resolve_observation(reference, NOW)["observation"]["value"] == "12"
        old_hash = body["document"]["sha256"]
        replace_xml(body, 'id="earnings" decimals="INF" >12', 'id="earnings" decimals="INF" >11')
        body["document"].update(revision=1, supersedes_sha256=[old_hash])
        body["evidence_export"]["supersedes_by_label"] = {
            row["label"]: [identifier] for row, identifier in zip(body["selections"], ids, strict=True)}
        clock["at"] += timedelta(minutes=1)
        revised = review_financial_statements(body, now=clock["at"])["evidence_export"]["observations"]
        ledger.ingest_observations({"observations": revised})
        assert ledger.resolve_observation(reference, NOW)["reason"] == "SUPERSEDED_AT_CONSUMPTION"
        assert ledger.resolve_observation(reference, clock["at"])["observation"]["value"] == "11"
        assert len(ledger.observation_history(reference, clock["at"])["rows"]) == 2
    assert first[8]["value"] == "12"


def test_currency_and_period_mixing_are_not_silently_reconciled():
    body = request()
    replace_xml(body, 'unitRef="usd" id="assets"', 'unitRef="eur" id="assets"')
    replace_xml(body, '</x:xbrl>', '<x:unit id="eur"><x:measure>iso:EUR</x:measure></x:unit></x:xbrl>')
    body["selections"][0]["unit"] = "EUR"
    with pytest.raises(ValueError, match="cannot mix"):
        review_financial_statements(body, now=NOW)
    body = request()
    replace_xml(body, 'contextRef="close" unitRef="usd" id="assets"', 'contextRef="open" unitRef="usd" id="assets"')
    body["selections"][0]["context"].update(start="2024-12-31", end="2024-12-31")
    with pytest.raises(ValueError, match="reporting periods"):
        review_financial_statements(body, now=NOW)


def test_full_equity_without_second_nci_leg_reconciles():
    body = request()
    replace_xml(body, '<g:StockholdersEquity ', '<g:' + TOTAL_EQUITY + ' ')
    replace_xml(body, '</g:StockholdersEquity>', '</g:' + TOTAL_EQUITY + '>')
    replace_xml(body, 'id="equity" decimals="INF" >35', 'id="equity" decimals="INF" >40')
    body["selections"][2]["concept"] = "{" + GAAP + "}" + TOTAL_EQUITY
    body["checks"][1]["bindings"]["noncontrolling_interest"] = None
    assert review_financial_statements(body, now=NOW)["all_reported_checks_exact"]


def test_no_requested_checks_does_not_claim_reconciliation():
    body = request()
    body["checks"] = []
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "EXTRACTED_REVIEW_REQUIRED"
    assert result["all_reported_checks_exact"] is None
    body["document"]["published_at"] = "2025-12-01T00:00:00Z"
    assert review_financial_statements(body, now=NOW)["reason"] == "REPORTING_PERIOD_AFTER_PUBLICATION"


@pytest.mark.parametrize("mutate", [
    lambda body: body.update(extra="unknown"),
    lambda body: body["document"].update(revision=True),
    lambda body: body.update(as_of=True),
    lambda body: body["checks"][0].update(kind=[]),
    lambda body: body["selections"].append({**body["selections"][0], "label": "alias"}),
])
def test_strict_contract_rejects_unknown_fields_coercions_and_duplicate_aliases(mutate):
    body = request()
    mutate(body)
    with pytest.raises(ValueError):
        review_financial_statements(body, now=NOW)


@pytest.mark.parametrize("mutate", [
    lambda body: body["selections"][0].update(label="../alias"),
    lambda body: body["entity"].update(scheme="urn:bad\x00entity"),
    lambda body: body["selections"][0]["context"].update(basis="FOREVER"),
    lambda body: body["selections"][0]["context"].update(start="2025-12-30"),
    lambda body: body["selections"][0]["context"].update(dimensions={"{urn:axis}A" + str(n): "{urn:member}M" for n in range(17)}),
    lambda body: body.update(checks=body["checks"] * 6),
    lambda body: body["checks"][0]["bindings"].update(assets="absent"),
    lambda body: body["checks"][0]["bindings"].update(assets="total"),
    lambda body: body["checks"][0]["bindings"].update(assets=None),
    lambda body: body["checks"][1]["bindings"].update(equity=None),
    lambda body: body["checks"][2]["bindings"].update(change=None),
    lambda body: body.update(adjustments=[adjustment()] * 65),
])
def test_bounded_context_and_reconciliation_arity_contracts(mutate):
    body = request()
    mutate(body)
    with pytest.raises(ValueError):
        review_financial_statements(body, now=NOW)


@pytest.mark.parametrize("changes", [{"selection": "missing"}, {"category": "AUTOMATIC_CASH_ADD_BACK"},
                                     {"evidence_fact_ids": ["sbc", "sbc"]}])
def test_adjustments_cannot_reference_unknown_roles_or_duplicate_support(changes):
    body, row = request(), adjustment()
    row.update(changes)
    body["adjustments"] = [row]
    with pytest.raises(ValueError):
        review_financial_statements(body, now=NOW)


def test_unexpanded_concept_cannot_implicitly_use_a_taxonomy():
    body = request()
    body["selections"][0]["concept"] = "Assets"
    assert review_financial_statements(body, now=NOW)["reason"] == "UNREVIEWED_CONCEPT"


def cash_components_request():
    body = request()
    components = (
        ("operating", "NetCashProvidedByUsedInOperatingActivities", "10"),
        ("investing", "NetCashProvidedByUsedInInvestingActivities", "-3"),
        ("financing", "NetCashProvidedByUsedInFinancingActivities", "-2"),
        ("fx", "EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsIncludingDisposalGroupAndDiscontinuedOperations", "-1"),
    )
    for label, concept, value in components:
        replace_xml(body, "</x:xbrl>", fact(concept, value, ctx="year", identifier=label) + "</x:xbrl>")
        body["selections"].append(selection(label, concept, start="2025-01-01", basis="DURATION"))
    body["checks"].append({"id": "components", "kind": "CASH_FLOW_COMPONENTS",
                           "bindings": {"change": "change", **{label: label for label, _, _ in components}}})
    return body


def test_cash_flow_component_bridge_requires_explicit_signed_flows_and_exchange_effect():
    body = cash_components_request()
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "RECONCILED_REVIEW_REQUIRED"
    check = result["reported_checks"][-1]
    assert check["exact"] and check["residual"] == "0"
    assert set(check["fact_ids"]) == {"change", "operating", "investing", "financing", "fx"}
    assert not check["accounting_semantics_verified"] and not result["funded_authority"]


def test_cash_flow_bridge_detects_omitted_or_inconsistent_exchange_effect():
    body = cash_components_request()
    replace_xml(body, 'id="fx" decimals="INF" >-1', 'id="fx" decimals="INF" >0')
    result = review_financial_statements(body, now=NOW)
    assert result["status"] == "UNRECONCILED"
    assert result["reported_checks"][-1]["residual"] == "-1"
    body["checks"][-1]["bindings"]["fx"] = None
    with pytest.raises(ValueError, match="all five"):
        review_financial_statements(body, now=NOW)


def test_cash_flow_bridge_does_not_mix_periods_or_concepts():
    body = cash_components_request()
    body["checks"][-1]["bindings"]["fx"] = "earnings"
    with pytest.raises(ValueError, match="wrong accounting concept"):
        review_financial_statements(body, now=NOW)
    body = cash_components_request()
    replace_xml(body, "</x:xbrl>", context("quarter", start="2025-10-01") + "</x:xbrl>")
    replace_xml(body, 'contextRef="year" unitRef="usd" id="fx"', 'contextRef="quarter" unitRef="usd" id="fx"')
    body["selections"][-1]["context"]["start"] = "2025-10-01"
    with pytest.raises(ValueError, match="reporting periods"):
        review_financial_statements(body, now=NOW)


@pytest.mark.parametrize("kind, definitions", [
    ("GROSS_PROFIT_BRIDGE", [("revenue", "Revenues", "100"), ("gross_profit", "GrossProfit", "-20"),
                             ("cost_of_revenue", "CostOfRevenue", "120")]),
    ("PROFIT_ATTRIBUTION", [("profit_loss", "ProfitLoss", "9"), ("owner_income", "NetIncomeLoss", "12"),
                            ("noncontrolling_income", "NetIncomeLossAttributableToNoncontrollingInterest", "-3")]),
])
def test_explicit_income_bridges_bind_exact_concepts_periods_and_signs(kind, definitions):
    body = request()
    for label, concept, value in definitions:
        if concept == "NetIncomeLoss":
            # Reuse existing selection; duplicate semantic roles are forbidden.
            continue
        replace_xml(body, "</x:xbrl>", fact(concept, value, ctx="year", identifier=label) + "</x:xbrl>")
        body["selections"].append(selection(label, concept, start="2025-01-01", basis="DURATION"))
    bindings = {label: "earnings" if concept == "NetIncomeLoss" else label for label, concept, _ in definitions}
    body["checks"].append({"id": "income", "kind": kind, "bindings": bindings})
    report = review_financial_statements(body, now=NOW)
    assert report["reported_checks"][-1]["exact"]
    assert not report["reported_checks"][-1]["accounting_semantics_verified"]
    total, _, value = definitions[0]
    replace_xml(body, f'id="{total}" decimals="INF" >{value}', f'id="{total}" decimals="INF" >0')
    report = review_financial_statements(body, now=NOW)
    assert report["status"] == "UNRECONCILED"
    assert not report["reported_checks"][-1]["exact"]
    body["checks"][-1]["bindings"][definitions[-1][0]] = None
    with pytest.raises(ValueError, match="all explicitly selected totals"):
        review_financial_statements(body, now=NOW)


def test_statement_review_exposes_exact_ratios_without_promoting_evidence():
    body = request()
    body["ratios"] = [{"id": "leverage", "kind": "LIABILITIES_TO_ASSETS", "bindings": {
        "numerator": "liabilities", "denominator": "assets"}}]
    result = review_financial_statements(body, now=NOW)
    ratio, = result["reported_ratios"]
    assert ratio["value"] == "3/5"
    assert ratio["fact_ids"] == ["liabilities", "assets"]
    assert result["reported_ratios"] == result["normalized_ratios"]
    assert not ratio["accounting_semantics_verified"] and not result["funded_authority"]


def cash_coverage_request(*, capex="20", decimals="INF"):
    body = request()
    definitions = [
        ("operating", "NetCashProvidedByUsedInOperatingActivities", "35", "year", "INF"),
        ("capex", "PaymentsToAcquirePropertyPlantAndEquipment", capex, "year", decimals),
        ("revenue", "Revenues", "100", "year", "INF"),
        ("cash", "CashAndCashEquivalentsAtCarryingValue", "14", "close", "INF"),
        ("total_equity", TOTAL_EQUITY, "40", "close", "INF"),
    ]
    for label, concept, value, ctx, accuracy in definitions:
        replace_xml(body, "</x:xbrl>", fact(concept, value, ctx=ctx, identifier=label, decimals=accuracy) + "</x:xbrl>")
        body["selections"].append(selection(label, concept, **(
            {"start": "2025-01-01", "basis": "DURATION"} if ctx == "year" else {})))
    return body


def test_capex_ratio_rejects_negative_payment_magnitude():
    body = cash_coverage_request(capex="-20")
    body["ratios"] = [{"id": "capital_intensity", "kind": "CAPEX_TO_REVENUE",
                       "bindings": {"numerator": "capex", "denominator": "revenue"}}]
    with pytest.raises(ValueError, match="capital expenditure"):
        review_financial_statements(body, now=NOW)


def test_capex_rounding_interval_does_not_imply_negative_payment():
    body = cash_coverage_request(capex="0", decimals="0")
    body["ratios"] = [{"id": "capital_intensity", "kind": "CAPEX_TO_REVENUE",
                       "bindings": {"numerator": "capex", "denominator": "revenue"}}]
    result = review_financial_statements(body, now=NOW)["reported_ratios"][0]
    assert result["value"] == result["rounding_lower"] == "0"
    assert result["rounding_upper"] == "1/200"


@pytest.mark.parametrize("kind, numerator, denominator, expected", [
    ("CASH_TO_LIABILITIES", "cash", "liabilities", "7/30"),
    ("LIABILITIES_TO_EQUITY", "liabilities", "total_equity", "3/2"),
    ("OPERATING_CASH_FLOW_TO_CAPEX", "operating", "capex", "7/4"),
])
def test_statement_coverage_ratios_bind_explicit_facts(kind, numerator, denominator, expected):
    body = cash_coverage_request()
    body["ratios"] = [{"id": "coverage", "kind": kind,
                       "bindings": {"numerator": numerator, "denominator": denominator}}]
    report = review_financial_statements(body, now=NOW)
    result, = report["reported_ratios"]
    assert result["value"] == result["rounding_lower"] == result["rounding_upper"] == expected
    assert result["fact_ids"] == [numerator, denominator]
    assert len(result["locators"]) == 2
    assert report["reported_ratios"] == report["normalized_ratios"]
    assert not result["accounting_semantics_verified"] and not report["funded_authority"]


def test_operating_cash_coverage_refuses_ambiguous_or_negative_capex():
    body = cash_coverage_request(capex="0", decimals="0")
    body["ratios"] = [{"id": "capex_coverage", "kind": "OPERATING_CASH_FLOW_TO_CAPEX",
                       "bindings": {"numerator": "operating", "denominator": "capex"}}]
    result = review_financial_statements(body, now=NOW)["reported_ratios"][0]
    assert result["status"] == "UNDEFINED_NONPOSITIVE_DENOMINATOR" and result["value"] is None
    replace_xml(body, 'id="capex" decimals="0" >0', 'id="capex" decimals="0" >-1')
    with pytest.raises(ValueError, match="capital expenditure"):
        review_financial_statements(body, now=NOW)


def test_liabilities_to_equity_does_not_substitute_parent_only_equity():
    body = cash_coverage_request()
    body["ratios"] = [{"id": "leverage", "kind": "LIABILITIES_TO_EQUITY",
                       "bindings": {"numerator": "liabilities", "denominator": "equity"}}]
    with pytest.raises(ValueError, match="wrong accounting concept"):
        review_financial_statements(body, now=NOW)


@pytest.mark.parametrize(("field", "day"), [("as_of", "2026-03-01"), ("published_at", "2026-02-01"),
                                            ("expires_at", "2026-12-10")])
@pytest.mark.parametrize("suffix", ["T00:00:00.0000001Z", "T01:00:00+00:60", "T00:00Z"])
def test_new_document_review_requires_exact_availability_clocks(field, day, suffix):
    body = request()
    target = body if field == "as_of" else body["document"] if field == "published_at" else body["document"]["rights"]
    target[field] = day + suffix
    with pytest.raises(ValueError, match="observation time"):
        review_financial_statements(body, now=NOW)


def test_equivalent_document_clock_offsets_preserve_review_identity():
    body = request()
    body["document"]["rights"]["expires_at"] = "2026-12-10T00:00:00Z"
    expected = review_financial_statements(body, now=NOW)
    body["as_of"] = "2026-03-01T03:30:00+03:30"
    body["document"]["published_at"] = "2026-02-01T15:30:00+03:30"
    body["document"]["rights"]["expires_at"] = "2026-12-10T03:30:00+03:30"
    assert review_financial_statements(body, now=NOW) == expected
    assert expected["status"] == "RECONCILED_REVIEW_REQUIRED"


def test_existing_observation_rights_keep_legacy_normalization():
    from gym.services.research_observations import validate_rights

    rights = request()["document"]["rights"]
    rights["expires_at"] = "2026-12-10T00:00:00.0000001Z"
    assert validate_rights(rights)["expires_at"] == "2026-12-10T00:00:00.000000Z"
