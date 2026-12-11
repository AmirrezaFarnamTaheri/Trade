"""Independent settlement, cutoff, execution-limit and modeled-price receipts."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from gym.domain import sim
from gym.domain.model import InstrumentId, iso
from gym.domain.sim import CashBook, CostModel, Spec, market_order
from tests.support import START, quote
from tests.test_impact_cost_models import hourly_profile

INST = InstrumentId.wallex("BTCUSDT")


def top(bid="99", ask="100", *, at=None, quantity="100"):
    return replace(quote(at or START+timedelta(seconds=1), bid, ask), bid_qty=D(quantity), ask_qty=D(quantity))


def execute(book, side="BUY", *, cost=None, spec=None, points=None, **options):
    return market_order(book, INST, side, D("0.5"), START, D("98"), points or [top()], 0,
                        cost or CostModel(fee_rate=D("0.01")), spec or Spec(qty_decimals=4), [], {}, "receipt", **options)


def test_exact_buy_and_sell_receipts_reconcile_costs_and_actual_asset_postings():
    book = CashBook({"USDT": D(1000), "BTC": D(2)})
    bought = execute(book)
    assert bought == {"ref": "receipt", "side": "BUY", "decision_time": iso(START), "status": "FILLED",
                      "fill_time": iso(START+timedelta(seconds=1)), "qty": "5.0000", "price": "100", "fee": "0.050000",
                      "fee_ccy": "BTC", "costs": {"spread": D("2.5"), "fees": D(5), "latency_drift": D(10)}}
    assert book.balances == {"USDT": D(500), "BTC": D("6.95")}
    assert [(p["ccy"],D(p["amount"]),p["kind"],p["ref"]) for p in book.postings] == [
        ("USDT",D(-500),"buy","receipt"),("BTC",D(5),"buy","receipt"),("BTC",D("-.05"),"fee","receipt")]
    sold = execute(book, "SELL", fixed_amount=D(1))
    assert sold["qty"] == "1.0000" and sold["fee_ccy"] == "USDT" and D(sold["fee"]) == D(".99")
    assert sold["costs"] == {"spread": D(".5"),"fees":D(".99"),"latency_drift":D(-1)}
    assert book.balances == {"USDT": D("598.01"), "BTC":D("5.95")}


def test_latency_and_deadline_are_inclusive_without_using_an_earlier_or_later_quote():
    cost = CostModel(fee_rate=D(0), latency=timedelta(seconds=1), max_wait=timedelta(seconds=2))
    book = CashBook({"USDT":D(1000)})
    early = top("49","50",at=START+timedelta(microseconds=999999))
    exact = top(at=START+timedelta(seconds=1))
    assert execute(book,cost=cost,points=[early,exact])["fill_time"] == iso(exact.ts_avail)
    last = top(at=START+timedelta(seconds=2))
    assert execute(CashBook({"USDT":D(1000)}),cost=cost,points=[last])["status"] == "FILLED"
    late = top(at=START+timedelta(seconds=2,microseconds=1))
    empty = CashBook({"USDT":D(1000)})
    assert execute(empty,cost=cost,points=[late]) == {"ref":"receipt","side":"BUY","decision_time":iso(START),
                                                     "status":"NONFILL","reason":"NO_QUALIFIED_QUOTE"}
    assert empty.balances == {"USDT":D(1000)} and empty.postings == []


def test_fixed_size_funding_and_venue_minimums_preserve_nonfill_atomicity():
    cost = CostModel(fee_rate=D(0))
    book = CashBook({"USDT":D(100),"BTC":D(1)})
    before = dict(book.balances)
    assert execute(book,fixed_amount=D("100.1"))["reason"] == "INSUFFICIENT_SETTLED_BALANCE"
    assert execute(book,"SELL",fixed_amount=D("1.1"))["reason"] == "INSUFFICIENT_SETTLED_BALANCE"
    assert book.balances == before and not book.postings
    for bad in (D(0),D(-1),D("NaN"),D("Infinity")):
        with pytest.raises(ValueError):
            execute(book,fixed_amount=bad)
    minimum=Spec(qty_decimals=2,min_qty=D(".5"),min_notional=D(50))
    assert execute(book,cost=cost,spec=minimum,fixed_amount=D(50))["status"] == "FILLED"
    below = CashBook({"USDT":D(100)})
    assert execute(below,cost=cost,spec=minimum,fixed_amount=D("49.99"))["reason"] == "BELOW_MIN_NOTIONAL"
    assert below.balances == {"USDT":D(100)} and not below.postings


def test_execution_limits_validate_exact_boundaries_and_refuse_unknown_capacity():
    for key, low, high in (("max_spread_bps",1,1000),("participation_bps",1,10000)):
        for valid in (low,high):
            values={"max_spread_bps":1000,"participation_bps":10000,key:valid}
            sim._check_execution_limits(values)
        for bad in (low-1,high+1,True,float(low)):
            with pytest.raises(ValueError):
                sim._check_execution_limits({"max_spread_bps":1000,"participation_bps":10000,key:bad})
    for invalid in ([],{}, {"max_spread_bps":1000,"participation_bps":10000,"extra":0}):
        with pytest.raises(ValueError):
            sim._check_execution_limits(invalid)
    sim._check_execution_limits(None)
    limits={"max_spread_bps":1000,"participation_bps":1000}
    cost=CostModel(fee_rate=D(0))
    book=CashBook({"USDT":D(1000)})
    assert execute(book,cost=cost,points=[top(quantity="50")],execution_limits=limits)["status"] == "FILLED"
    below=CashBook({"USDT":D(1000)})
    assert execute(below,cost=cost,points=[top(quantity="49.99")],execution_limits=limits)["reason"] == "DISPLAYED_CAPACITY_LIMIT"
    missing=replace(top(),ask_qty=None)
    assert execute(below,cost=cost,points=[missing],execution_limits=limits)["reason"] == "DISPLAYED_CAPACITY_UNAVAILABLE"
    assert below.balances == {"USDT":D(1000)} and not below.postings


def test_spread_limit_blocks_entries_and_net_exit_minimum_uses_received_asset_fee():
    # bid99.5/ask100.5 gives exactly100bp spread around midpoint100.
    spread=top("99.5","100.5")
    limits={"max_spread_bps":100,"participation_bps":10000}
    cost=CostModel(fee_rate=D(0))
    assert execute(CashBook({"USDT":D(1000)}),cost=cost,points=[spread],execution_limits=limits)["status"] == "FILLED"
    limits["max_spread_bps"]=99
    assert execute(CashBook({"USDT":D(1000)}),cost=cost,points=[spread],execution_limits=limits)["reason"] == "ENTRY_SPREAD_LIMIT"
    assert execute(CashBook({"BTC":D(1)}),"SELL",cost=cost,points=[spread],execution_limits=limits)["status"] == "FILLED"
    book=CashBook({"USDT":D(100)})
    assert execute(book,cost=CostModel(fee_rate=D(".01")),spec=Spec(qty_decimals=2,min_qty=D(".5")),
                   execution_limits={"max_spread_bps":1000,"participation_bps":10000})["reason"] == "NET_HOLDING_BELOW_EXIT_MINIMUM"
    assert book.balances == {"USDT":D(100)} and not book.postings


def test_depth_price_guard_and_remainder_caps_use_only_the_quantity_actually_taken():
    levels=[(D(100),D(1)),(D(102),D(1)),(D(103),D(10))]
    assert sim._walk(levels,D("1.5")) == D(151)
    assert sim._budget_qty(levels,D(151)) == D("1.5")
    assert sim._trips_price_guard(levels,D(2)) is False
    assert sim._trips_price_guard(levels,D("2.00001")) is True
    assert sim._trips_price_guard([(D(100),D(1)),(D(98),D(1))],D(2)) is False
    depth_top=replace(top(),depth=(((D(99),D(2)),),tuple(levels)),ask_qty=D(1))
    book=CashBook({"USDT":D(1000)})
    out=execute(book,cost=CostModel(fee_rate=D(0),walk_depth=True),points=[depth_top],max_qty=D("1.5"))
    assert out["status"] == "FILLED" and D(out["qty"]) == D("1.5")
    assert book.get("USDT") == D(849) and book.get("BTC") == D("1.5")
    unavailable=CashBook({"USDT":D(1000)})
    assert execute(unavailable,cost=CostModel(walk_depth=True))["reason"] == "DEPTH_UNAVAILABLE"
    assert unavailable.postings == []


def test_observed_capacity_resize_and_requested_remainder_are_explicit():
    cost=CostModel(fee_rate=D(0),max_participation=D(".1"))
    book=CashBook({"USDT":D(1000)})
    out=execute(book,cost=cost,points=[top(quantity="10")],max_qty=D(2))
    assert out["resized"] == "DisplayedCapacity" and out["requested_qty"] == "2"
    assert D(out["qty"]) == 1 and book.get("USDT") == 900
    for shown in (None,D(0),D("NaN"),D("Infinity")):
        book=CashBook({"USDT":D(1000)})
        out=execute(book,cost=cost,points=[replace(top(),ask_qty=shown)])
        assert out["reason"] == "DISPLAYED_CAPACITY_UNAVAILABLE" and not book.postings


def modeled_cost():
    return CostModel(fee_rate=D(".01"),hourly_costs={"BTCUSDT":hourly_profile()})


def test_modeled_sell_price_and_fee_are_an_independent_cashflow_oracle(monkeypatch):
    calls=[]
    def model(cost,symbol,at,quantity,bid,ask,*,maker):
        calls.append((symbol,at,quantity,bid,ask,maker))
        return {"fee_rate":D(".002"),"uplift_bps":D(100),"pricing":{"receipt":"frozen-assumption"}}
    monkeypatch.setattr(sim,"modeled_execution_cost",model)
    book=CashBook({"USDT":D(10),"BTC":D(2)})
    out=execute(book,"SELL",cost=modeled_cost())
    # 1BTC at99 minus0.995 modeled uplift; quote fee0.002*98.005.
    assert D(out["price"]) == D("98.005") and D(out["fee"]) == D(".19601")
    assert book.balances == {"USDT":D("107.80899"),"BTC":D(1)}
    assert out["pricing"] == {"receipt":"frozen-assumption"}
    assert calls == [(INST.symbol,START+timedelta(seconds=1),D(1),D(99),D(100),False)]


def test_modeled_buy_rounds_down_to_budget_and_preserves_a_limit_orders_price(monkeypatch):
    calls=[]
    def model(cost,symbol,at,quantity,bid,ask,*,maker):
        calls.append((quantity,maker))
        return {"fee_rate":D(".002"),"uplift_bps":D(100),"pricing":{"receipt":"frozen-assumption"}}
    monkeypatch.setattr(sim,"modeled_execution_cost",model)
    book=CashBook({"USDT":D(1000)})
    out=execute(book,cost=modeled_cost())
    # Budget500 / price100.995 rounded down to4 venue decimals=4.9507.
    assert out["resized"] == "ModeledImpactBudget" and D(out["qty"]) == D("4.9507")
    assert D(out["price"]) == D("100.995") and book.get("USDT") == D("500.0040535")
    assert book.get("BTC") == D("4.9407986") and calls == [(D(5),False),(D("4.9507"),False)]
    limited=CashBook({"USDT":D(1000)})
    out=execute(limited,cost=modeled_cost(),limit_price=D(95),max_qty=D(1))
    assert D(out["price"]) == 95 and D(out["qty"]) == 1 and calls[-1] == (D(1),True)
    assert limited.balances == {"USDT":D(905),"BTC":D(".998")}


@pytest.mark.parametrize("uplift,expected",[(D(200),"FILLED"),(D("200.001"),"NONFILL")])
def test_modeled_impact_guard_is_inclusive_at_two_percent(monkeypatch,uplift,expected):
    monkeypatch.setattr(sim,"modeled_execution_cost",lambda *args,**kwargs:{"fee_rate":D(0),"uplift_bps":uplift,"pricing":{}})
    book=CashBook({"USDT":D(1000),"BTC":D(2)})
    out=execute(book,"SELL",cost=modeled_cost())
    assert out["status"] == expected
    if expected == "NONFILL":
        assert out == {"ref": "receipt", "side": "SELL", "decision_time": iso(START),
                       "status": "NONFILL", "fill_time": iso(START+timedelta(seconds=1)),
                       "reason": "MODELED_IMPACT_PRICE_GUARD"}
        assert not book.postings


def test_missing_cost_model_keeps_the_observed_execution_and_zero_fee_flag_overrides_a_model(monkeypatch):
    monkeypatch.setattr(sim,"modeled_execution_cost",lambda *args,**kwargs:None)
    book=CashBook({"USDT":D(1000)})
    out=execute(book,cost=modeled_cost())
    assert D(out["price"]) == 100 and D(out["fee"]) == D(".05") and "pricing" not in out
    monkeypatch.setattr(sim,"modeled_execution_cost",lambda *args,**kwargs:{"fee_rate":D(".03"),"uplift_bps":D(0),"pricing":{}})
    free=execute(CashBook({"USDT":D(1000)}),cost=replace(modeled_cost(),zero_fee=True))
    assert D(free["fee"]) == 0


def test_optional_kernel_is_used_for_exact_results_and_value_errors_fall_back(monkeypatch):
    previous=sim._KERNEL
    calls=[]
    def walk(levels,quantity):
        calls.append((levels,quantity))
        return "12.5"
    fake=SimpleNamespace(walk=walk,sellable=lambda *args:".25",trips_price_guard=lambda *args:False)
    try:
        sim.use_kernel(fake)
        assert sim._KERNEL is fake
        assert sim._walk([(D("5.0"),D("3.0"))],D("2.50")) == D("12.5")
        assert calls == [([("5.0","3.0")],"2.50")]
        assert sim.sellable_quantity(D(".25"),D(5),Spec()) == D(".25")
        assert sim._trips_price_guard([(D(5),D(3))],D(2)) is False
        def refused(*args):
            raise ValueError("exact range exceeded")
        monkeypatch.setattr(fake,"walk",refused)
        monkeypatch.setattr(fake,"sellable",refused)
        monkeypatch.setattr(fake,"trips_price_guard",refused)
        assert sim._walk([(D(5),D(3))],D("2.5")) == D("12.5")
        assert sim.sellable_quantity(D(".25"),D(5),Spec(min_notional=D("1.25"))) == D(".25")
        assert sim._trips_price_guard([(D(5),D(3))],D(2)) is False
        assert sim._plain(None) is None and sim._plain(D("1E-8")) == "0.00000001"
    finally:
        sim.use_kernel(previous)


def test_frozen_execution_configuration_cannot_be_reassigned_after_registration():
    from dataclasses import FrozenInstanceError

    from gym.domain.sim import SharedMarketReceipt

    cost=CostModel(max_participation=D(1))
    spec=Spec()
    receipt=SharedMarketReceipt(CashBook({"USDT":D(100)}),INST,top(),cost,spec,[],{})
    for value,field,new in ((cost,"fee_rate",D(0)),(spec,"min_qty",D(100)),(receipt,"top",top("1","2"))):
        with pytest.raises(FrozenInstanceError):
            setattr(value,field,new)


def test_fixed_amount_may_use_exactly_all_settled_funds():
    book=CashBook({"USDT":D(100)})
    out=execute(book,cost=CostModel(fee_rate=D(0)),fixed_amount=D(100))
    assert out["status"] == "FILLED" and book.get("USDT") == 0
    out=execute(book,"SELL",cost=CostModel(fee_rate=D(0)),fixed_amount=D(1))
    assert out["status"] == "FILLED" and book.get("BTC") == 0


def test_rule_evaluation_receives_paper_authority_and_exact_day_reference_and_preserves_block_receipt(monkeypatch):
    calls=[]
    blocker={"rule_id":"guard","why":"registered rule"}
    def evaluator(*args,**kwargs):
        calls.append((args,kwargs))
        return SimpleNamespace(allowed=False,blockers=[blocker],quota_remaining=None)
    monkeypatch.setattr(sim,"evaluate",evaluator)
    book=CashBook({"USDT":D(1000)})
    out=execute(book,points=[top("102","104")],day_open=D(100))
    assert calls[0][1] == {"live":False,"used":D(0),"day_change_pct":D("3.00")}
    assert out == {"ref":"receipt","side":"BUY","decision_time":iso(START),"status":"NONFILL",
                   "fill_time":iso(START+timedelta(seconds=1)),"reason":"RULE:guard","rule":blocker}
    assert not book.postings


def test_zero_fee_and_subunit_walked_execution_use_the_observed_depth():
    book=CashBook({"USDT":D(100)})
    free=execute(book,cost=CostModel(zero_fee=True,fee_rate=D(".9")))
    assert free["status"] == "FILLED" and D(free["fee"]) == 0 and book.get("BTC") == D(".5")
    levels=((D(100),D(".1")),(D(101),D(".9")))
    q=replace(top(),ask_qty=D(".1"),depth=(((D(99),D(1)),),levels))
    book=CashBook({"USDT":D(100)})
    out=execute(book,cost=CostModel(walk_depth=True,fee_rate=D(0)),points=[q],fixed_amount=D("30.2"))
    assert out["status"] == "FILLED" and D(out["qty"]) == D(".3") and book.get("USDT") == D("69.8")
    assert D(out["price"])*D(out["qty"]) == pytest.approx(D("30.2"))
    q=replace(q,depth=(((D(99),D(1)),),((D(100),D(".1")),(D(103),D(".9")))))
    out=execute(CashBook({"USDT":D(100)}),cost=CostModel(walk_depth=True),points=[q],fixed_amount=D(30))
    assert out == {"ref":"receipt","side":"BUY","decision_time":iso(START),"status":"NONFILL",
                   "fill_time":iso(START+timedelta(seconds=1)),"reason":"VENUE_PRICE_GUARD"}


def test_zero_quantity_and_zero_limit_price_cannot_be_reported_as_fills():
    zero=CashBook({"BTC":D(0)})
    out=execute(zero,"SELL")
    assert out == {"ref":"receipt","side":"SELL","decision_time":iso(START),"status":"NONFILL",
                   "fill_time":iso(START+timedelta(seconds=1)),"reason":"BELOW_MIN_NOTIONAL"}
    out=execute(CashBook({"BTC":D(1)}),"SELL",limit_price=D(0))
    assert out["reason"] == "BELOW_MIN_NOTIONAL"
    out=execute(CashBook({"BTC":D(1)}),"SELL",points=[top(".99","1")])
    assert out["status"] == "FILLED" and D(out["price"]) == D(".99")
    depth=replace(top(),depth=(((D(99),D(1)),),((D(100),D(1)),)))
    out=execute(CashBook({"USDT":D(0)}),cost=CostModel(walk_depth=True),points=[depth])
    assert out["reason"] == "BELOW_MIN_NOTIONAL"


def test_every_observed_nonfill_retains_its_quote_clock_and_reason(monkeypatch):
    limits={"max_spread_bps":1,"participation_bps":10000}
    scenarios=[{"cost":CostModel(walk_depth=True)}, {"execution_limits":limits},
        {"cost":CostModel(max_participation=D(1)),"points":[replace(top(),ask_qty=None)]},
        {"execution_limits":{**limits,"max_spread_bps":1000},"points":[replace(top(),ask_qty=None)]},
        {"execution_limits":{**limits,"max_spread_bps":1000,"participation_bps":1}},
        {"spec":Spec(min_qty=D(5)),"execution_limits":{**limits,"max_spread_bps":1000}}]
    reasons=["DEPTH_UNAVAILABLE","ENTRY_SPREAD_LIMIT","DISPLAYED_CAPACITY_UNAVAILABLE",
             "DISPLAYED_CAPACITY_UNAVAILABLE","DISPLAYED_CAPACITY_LIMIT","NET_HOLDING_BELOW_EXIT_MINIMUM"]
    for options,reason in zip(scenarios,reasons):
        out=execute(CashBook({"USDT":D(1000)}),**options)
        assert out == {"ref":"receipt","side":"BUY","decision_time":iso(START),"status":"NONFILL",
                       "fill_time":iso(START+timedelta(seconds=1)),"reason":reason}
    # A model that changes with recomputed size must still leave cash intact
    # if its second quote becomes too costly. No provisional debit is posted.
    count=0
    def repriced(*args,**kwargs):
        nonlocal count
        count+=1
        return {"fee_rate":D(0),"uplift_bps":D(1 if count==1 else 200),"pricing":{}}
    monkeypatch.setattr(sim,"modeled_execution_cost",repriced)
    book=CashBook({"USDT":D(500)})
    # Use all cash so the second quote breaches the actual settled balance.
    out=market_order(book,INST,"BUY",D(1),START,D(100),[top()],0,modeled_cost(),Spec(qty_decimals=4),[],{},"receipt")
    assert out == {"ref":"receipt","side":"BUY","decision_time":iso(START),"status":"NONFILL",
                   "fill_time":iso(START+timedelta(seconds=1)),"reason":"MODELED_COST_EXCEEDS_CASH",
                   "resized":"ModeledImpactBudget","pricing":{}}
    assert not book.postings and book.balances == {"USDT":D(500)}


def test_exact_capacity_limits_do_not_claim_an_unnecessary_resize(monkeypatch):
    monkeypatch.setattr(sim,"evaluate",lambda *args,**kwargs:SimpleNamespace(allowed=True,quota_remaining=D(1)))
    out=execute(CashBook({"USDT":D(200)}),cost=CostModel(fee_rate=D(0)))
    assert "resized" not in out and "requested_qty" not in out
    monkeypatch.setattr(sim,"evaluate",lambda *args,**kwargs:SimpleNamespace(allowed=True,quota_remaining=None))
    q=replace(top(quantity="1"),depth=(((D(99),D(1)),),((D(100),D(1)),)))
    for cost in (CostModel(fee_rate=D(0),walk_depth=True), CostModel(fee_rate=D(0),max_participation=D(1))):
        out=execute(CashBook({"USDT":D(200)}),cost=cost,points=[q])
        assert "resized" not in out and "requested_qty" not in out
    out=execute(CashBook({"USDT":D(200)}),cost=CostModel(fee_rate=D(0)),max_qty=D(".5"))
    assert D(out["qty"]) == D(".5") and "requested_qty" not in out


def test_small_modeled_uplift_recomputed_fractional_size_and_dust_are_accounted(monkeypatch):
    monkeypatch.setattr(sim,"modeled_execution_cost",lambda *args,**kwargs:{"fee_rate":D(0),"uplift_bps":D(".5"),"pricing":{}})
    out=execute(CashBook({"BTC":D(2)}),"SELL",cost=modeled_cost())
    assert D(out["price"]) == D("98.995025")
    monkeypatch.setattr(sim,"modeled_execution_cost",lambda *args,**kwargs:{"fee_rate":D(0),"uplift_bps":D(100),"pricing":{}})
    book=CashBook({"USDT":D(100)})
    out=execute(book,cost=modeled_cost())
    assert D(out["qty"]) == D(".4950") and D(out["price"]) == D("100.995")
    assert book.get("USDT") == D("50.007475")
    dust=execute(CashBook({"USDT":D(200)}),cost=modeled_cost(),spec=Spec(qty_decimals=0))
    assert dust["reason"] == "BELOW_MIN_NOTIONAL" and dust["fill_time"] == iso(START+timedelta(seconds=1))


def test_net_base_rounding_refuses_a_debit_when_no_received_inventory_can_be_represented():
    book=CashBook({"USDT":D(200),"BTC":D("1e27")})
    before=dict(book.balances)
    out=execute(book,cost=CostModel(fee_rate=D(".9")))
    assert out == {"ref":"receipt","side":"BUY","decision_time":iso(START),"status":"NONFILL",
                   "fill_time":iso(START+timedelta(seconds=1)),"reason":"NET_BASE_ROUNDS_TO_ZERO"}
    assert book.balances == before and not book.postings


def test_optional_kernel_dispatch_preserves_settlement_side_and_result_slot(monkeypatch):
    calls=[]
    def settle(buy,quantity,notional,fee):
        calls.append((buy,quantity,notional,fee))
        return ("0.1","9.9","-100") if buy else ("1","-10","99")
    kernel=SimpleNamespace(settle=settle)
    monkeypatch.setattr(sim,"_KERNEL",kernel)
    book=CashBook({"USDT":D(1000),"BTC":D(100)})
    for side in ("BUY","SELL"):
        out=sim._settle(book,INST,side,{},START,"x",D(10),D(10),D(100),D(".01"),
                        mid=D(10),best=D(10),decision_quote=D(10),rules=[],quota_used={},day=None)
        assert D(out["fee"]) == (D(".1") if side=="BUY" else D(1))
    assert calls == [(True,"10","100","0.01"),(False,"10","100","0.01")]
    assert book.balances == {"USDT":D(999),"BTC":D("99.9")}
    used=[]
    kernel.sellable=lambda *args: used.append("sellable") or "0.25"
    kernel.trips_price_guard=lambda *args: used.append("guard") or False
    assert sim.sellable_quantity(D(".25"),D(5),Spec()) == D(".25")
    assert sim._trips_price_guard([(D(5),D(3))],D(2)) is False
    assert used == ["sellable","guard"]


def test_postfill_only_cost_profile_changes_the_actual_fill_and_cash_receipt():
    profile = {"schema": "postfill-adverse/1", "symbol": "BTCUSDT", "trained_until": iso(START),
               "penalty_bps": "12", "sample_count": 30, "source": "PAPER_MARKOUT_DIAGNOSTIC"}
    book = CashBook({"USDT": D(10), "BTC": D(2)})
    out = execute(book, "SELL", cost=CostModel(fee_rate=D(0), postfill_costs={"BTCUSDT": profile}))
    # One BTC sold at bid99 minus 12bp of midpoint99.5; no hourly/impact model exists.
    assert D(out["qty"]) == 1 and D(out["price"]) == D("98.8806")
    assert out["pricing"]["postfill_adverse_bps"] == "12"
    assert book.balances == {"USDT": D("108.8806"), "BTC": D(1)}


def test_zero_displayed_capacity_is_unavailable_without_changing_cash_or_holdings():
    book = CashBook({"USDT": D(1000)})
    out = execute(book, points=[top(quantity="0")],
                  execution_limits={"max_spread_bps": 1000, "participation_bps": 10000})
    assert out == {"ref": "receipt", "side": "BUY", "decision_time": iso(START), "status": "NONFILL",
                   "fill_time": iso(START+timedelta(seconds=1)), "reason": "DISPLAYED_CAPACITY_UNAVAILABLE"}
    assert book.balances == {"USDT": D(1000)} and not book.postings


def test_exact_modeled_budget_does_not_report_a_size_reduction(monkeypatch):
    monkeypatch.setattr(sim, "modeled_execution_cost", lambda *args, **kwargs:
                        {"fee_rate": D(0), "uplift_bps": D(200), "pricing": {}})
    book = CashBook({"USDT": D("203.98")})
    out = execute(book, cost=modeled_cost(), spec=Spec(qty_decimals=0))
    # The integer lot costs100 + 2% of midpoint99.5 =101.99, exactly half the cash.
    assert D(out["qty"]) == 1 and D(out["price"]) == D("101.99")
    assert "resized" not in out and "requested_qty" not in out
    assert book.balances == {"USDT": D("101.99"), "BTC": D(1)}


def test_fractional_budget_resize_reprices_using_the_quantity_actually_filled(monkeypatch):
    def per_quantity_cost(cost, symbol, at, quantity, bid, ask, *, maker):
        return {"fee_rate": D(0), "uplift_bps": quantity*100, "pricing": {}}

    monkeypatch.setattr(sim, "modeled_execution_cost", per_quantity_cost)
    book = CashBook({"USDT": D(100)})
    out = execute(book, cost=modeled_cost())
    # Initial size0.5 has50bp uplift; its budget-limited size rounds to0.4975.
    # That filled size has49.75bp uplift, so price =100 +99.5*49.75/10000.
    assert out["resized"] == "ModeledImpactBudget" and D(out["qty"]) == D("0.4975")
    assert D(out["price"]) == D("100.4950125")
    assert book.balances == {"USDT": D("50.00373128125"), "BTC": D("0.4975")}
