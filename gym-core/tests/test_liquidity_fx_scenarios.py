"""Independent exact-denomination witnesses for explicit, non-executing FX scenarios."""
import json
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta

import pytest

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_contracts import (
    DatedFXConversion,
    DatedLiability,
    DatedTransfer,
    LiquidityAccount,
)
from gym.services.treasury.liquidity_io import (
    LIQUIDITY_FX_SCHEMA,
    LIQUIDITY_SCHEMA,
    evaluate_liquidity_body,
)
from gym.services.treasury.liquidity_ladder import evaluate_liquidity_ladder
from gym.services.treasury.treasury_service import VenueOperationalStatus as Access

NOW = datetime(2026, 12, 10, tzinfo=UTC)
USDT = AssetScaleSpec('USDT', 6)
TMN = AssetScaleSpec('TMN', 0)
SCOPE = LedgerScope(FinancialEnvironment.PAPER, 'paper', 'treasury')


def at(hours):
    return NOW + timedelta(hours=hours)


def nodes():
    return (LiquidityAccount('usdt', SCOPE, 'owner', USDT, 1_500_001, 'source', minimum_buffer_quanta=100_000),
            LiquidityAccount('tmn', SCOPE, 'owner', TMN, 0, 'target'))


def exchange(**changes):
    return replace(DatedFXConversion('fx', 'usdt', 'tmn', 'owner', USDT, TMN,
        1_000_001, 10_000, 120_001, 1, 100, 1_100_000,
        at(-1), at(-.5), at(1), at(0), at(2), at(1), 'quote', 'rights'), **changes)


def bill(amount=119_901, due=2):
    return DatedLiability('bill', 'tmn', 'owner', TMN, amount, at(due), 'obligation')


def assess(conversions=None, accounts=None, liabilities=None, transfers=()):
    return evaluate_liquidity_ladder(as_of=NOW, accounts=nodes() if accounts is None else accounts,
        liabilities=(bill(),) if liabilities is None else liabilities,
        transfers=transfers, conversions=(exchange(),) if conversions is None else conversions,
        evidence_kind='SYNTHETIC')


def test_exact_direction_fee_and_floor_and_no_credit_before_settlement():
    report = assess()
    assert report.baseline.liabilities[0].missed_at_due_quanta == 119_901
    assert report.baseline.conversions[0].status == 'NOT_APPLIED_BASELINE'
    result = report.latest_settlement
    assert result.feasible_on_declared_deadlines
    row, = result.conversions
    assert (row.source_debit_quanta, row.destination_credit_quanta) == (1_010_001, 119_901)
    assert (row.source_fee_quanta, row.destination_fee_quanta) == (10_000, 100)
    assert row.status == 'SETTLED_IN_SCENARIO'
    assert {r.node_id: r.available_quanta for r in result.balances} == {'usdt': 490_000, 'tmn': 0}
    assert not report.funded_authority
    late = assess(liabilities=(bill(due=1),)).latest_settlement.liabilities[0]
    assert (late.paid_on_time_quanta, late.paid_late_quanta, late.missed_at_due_quanta) == (0, 119_901, 119_901)


@pytest.mark.parametrize('changes, status', [
    ({'quote_expires_at': at(0)}, 'QUOTE_EXPIRED'),
    ({'rights_expires_at': at(0)}, 'RIGHTS_EXPIRED'),
    ({'max_source_quanta': 1_000_000}, 'QUOTE_CAPACITY_EXCEEDED'),
    ({'source_fee_quanta': 500_000}, 'INSUFFICIENT_ACCESSIBLE_CASH'),
])
def test_rejected_quote_or_cash_never_debits_or_credits(changes, status):
    result = assess(conversions=(exchange(**changes),)).earliest_settlement
    row, = result.conversions
    assert row.status == status
    assert row.source_debit_quanta == row.destination_credit_quanta == 0
    assert {r.node_id: r.available_quanta for r in result.balances} == {'usdt': 1_500_001, 'tmn': 0}
    assert not result.feasible_on_declared_deadlines


def test_frozen_destination_and_foreign_owner_fail_closed():
    src, dst = nodes()
    result = assess(accounts=(src, replace(dst, access_expires_at=at(2)))).latest_settlement
    assert result.conversions[0].status == 'DESTINATION_ACCESS_UNAVAILABLE'
    with pytest.raises(ValueError, match='owner|scope'):
        assess(accounts=(src, replace(dst, owner_id='foreign')))
    with pytest.raises(ValueError, match='scope'):
        assess(accounts=(src, replace(dst, scope=replace(SCOPE, venue_id='other'))))
    with pytest.raises(ValueError, match='denomination'):
        assess(conversions=(exchange(destination_scale=USDT),))
    assert assess(accounts=(replace(src, status=Access.FROZEN), dst)).latest_settlement.conversions[0].status == 'SOURCE_ACCESS_UNAVAILABLE'


def test_no_overcommit_between_two_conversions_or_same_currency_transfer():
    src, dst = nodes()
    extra = LiquidityAccount('other', replace(SCOPE, account_id='other'), 'owner', USDT, 0, 'other')
    other = DatedTransfer('a-transfer', 'usdt', 'other', 'owner', USDT, 600_000, 0, at(0), at(1), at(1), 'rights')
    result = assess(conversions=(exchange(), exchange(conversion_id='z', quote_evidence_ref='quote-z')), accounts=(src, dst, extra), transfers=(other,)).latest_settlement
    assert [row.status for row in result.conversions] == ['INSUFFICIENT_ACCESSIBLE_CASH'] * 2
    assert result.transfers[0].status == 'SETTLED_IN_SCENARIO'
    result = assess(conversions=(exchange(), exchange(conversion_id='z', quote_evidence_ref='quote-z'))).latest_settlement
    assert [row.status for row in result.conversions] == ['SETTLED_IN_SCENARIO', 'INSUFFICIENT_ACCESSIBLE_CASH']
    with pytest.raises(ValueError, match='duplicate'):
        assess(conversions=(exchange(), exchange()))
    with pytest.raises(ValueError, match='duplicate FX quote'):
        assess(conversions=(exchange(), exchange(conversion_id='other')))
    with pytest.raises(ValueError, match='duplicate'):
        assess(conversions=(exchange(conversion_id='a-transfer'),), accounts=(src,dst,extra), transfers=(other,))


def test_quote_not_yet_known_and_bad_quote_numbers_rejected():
    with pytest.raises(ValueError, match='cutoff'):
        assess(conversions=(exchange(quote_known_at=at(.5), send_at=at(.5)),))
    for key, value in [('rate_numerator', True), ('rate_denominator', 0), ('source_quanta', -1), ('destination_fee_quanta', 120_001)]:
        with pytest.raises(ValueError):
            exchange(**{key: value})


def test_due_source_obligation_paid_before_fx_at_same_timestamp():
    due = DatedLiability('source-bill','usdt','owner',USDT,500_000,at(0),'obligation')
    result = assess(liabilities=(bill(), due)).latest_settlement
    assert result.conversions[0].status == 'INSUFFICIENT_ACCESSIBLE_CASH'
    assert next(row for row in result.liabilities if row.liability_id == 'source-bill').paid_on_time_quanta == 500_000


def test_json_v1_report_unchanged_and_v2_explicitly_source_bound():
    def body(value):
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, dict):
            return {k: body(v) for k,v in value.items()}
        return value

    accounts = [json.loads(json.dumps(asdict(row), default=body)) for row in nodes()]
    liabilities = [json.loads(json.dumps(asdict(bill()), default=body))]
    raw = {'schema': LIQUIDITY_SCHEMA, 'as_of': NOW.isoformat(), 'accounts': accounts, 'liabilities': liabilities, 'evidence_kind':'SYNTHETIC'}
    assert 'conversions' not in evaluate_liquidity_body(raw)['baseline']
    fx = json.loads(json.dumps(asdict(exchange()), default=body))
    with pytest.raises(ValueError, match='schema'):
        evaluate_liquidity_body({**raw, 'conversions':[fx]})
    raw.update(schema=LIQUIDITY_FX_SCHEMA, conversions=[fx])
    report = evaluate_liquidity_body(raw)
    assert report['latest_settlement']['conversions'][0]['destination_credit_quanta'] == 119_901
    assert report['schema'] == LIQUIDITY_FX_SCHEMA
    raw['conversions'][0]['rate_numerator'] += 1
    assert evaluate_liquidity_body(raw)['input_sha256'] != report['input_sha256']



def reciprocal_packet(amount=120_000):
    src = nodes()[0]
    dst = replace(src, node_id="other", scope=replace(SCOPE, venue_id="other"), available_quanta=1_000_000)
    a = DatedTransfer("out", src.node_id, dst.node_id, src.owner_id, USDT, 400_000, 9,
                      at(0), at(2), at(3), "right-a")
    b = DatedTransfer("in", dst.node_id, src.node_id, src.owner_id, USDT, amount, 7,
                      at(0), at(2), at(3), "right-b")
    def encode(row):
        return json.loads(json.dumps(asdict(row), default=lambda item: item.isoformat()))
    return {"schema": LIQUIDITY_FX_SCHEMA, "as_of": NOW.isoformat(), "evidence_kind": "SYNTHETIC",
            "accounts": [encode(src), encode(dst)], "liabilities": [], "transfers": [encode(a), encode(b)],
            "netting_sets": [{"netting_id": "pair", "transfer_ids": ["out", "in"],
                              "agreement_evidence_ref": "declared-agreement", "agreement_expires_at": at(3).isoformat()}]}


@pytest.mark.parametrize("amount,net,source,target", [
    (120_000, 280_000, "usdt", "other"), (400_000, 0, None, None), (500_000, 100_000, "other", "usdt"),
])
def test_explicit_netting_comparison_preserves_gross_cash_and_fees(amount, net, source, target):
    packet = reciprocal_packet(amount)
    report = evaluate_liquidity_body(packet)
    comparison = report["netting_comparison"]
    row, = comparison["sets"]
    assert row["gross_principal_quanta"] == 400_000 + amount
    assert row["net_principal_quanta"] == net
    assert (row["net_source_node"], row["net_destination_node"]) == (source, target)
    assert row["gross_fees_by_source"] == {"usdt": 9, "other": 7}
    assert not comparison["agreement_verified"] and not comparison["settlement_executed"]
    assert not comparison["cash_feasibility_changed"] and not comparison["funded_authority"]
    gross = evaluate_liquidity_body({k: v for k, v in packet.items() if k != "netting_sets"})
    for key in ("baseline", "earliest_settlement", "latest_settlement"):
        assert gross[key] == report[key]
    assert evaluate_liquidity_body(packet) == report


@pytest.mark.parametrize("mutation,error", [
    ("duplicate", "unused"), ("unknown", "known transfers"), ("window", "settlement window"),
    ("expired", "entire settlement window"), ("frozen", "active access"), ("v1", "schema"),
])
def test_netting_comparison_rejects_ambiguous_or_unavailable_sets(mutation, error):
    packet = reciprocal_packet()
    if mutation == "duplicate":
        packet["netting_sets"].append({**packet["netting_sets"][0], "netting_id": "second"})
    elif mutation == "unknown":
        packet["netting_sets"][0]["transfer_ids"] = ["out", "missing"]
    elif mutation == "window":
        packet["transfers"][0]["arrive_at"] = at(1).isoformat()
    elif mutation == "expired":
        packet["netting_sets"][0]["agreement_expires_at"] = at(2).isoformat()
    elif mutation == "frozen":
        packet["accounts"][0]["status"] = "FROZEN"
    else:
        packet["schema"] = LIQUIDITY_SCHEMA
    with pytest.raises(ValueError, match=error):
        evaluate_liquidity_body(packet)
