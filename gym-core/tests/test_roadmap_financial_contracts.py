"""Adversarial W02/W06 witnesses against the active accounting interfaces."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
    IdempotencyConflictError,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingInvariantError
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.accounting.templates import TradeFillTerms, spot_fill_postings
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS, _spot_fill_postings
from tests.test_workflow_oms import BTC, HELD, SCOPE, START, USDT, admitted, step


@pytest.mark.parametrize("bad", ["false", "true", 0, 1, None, [], {}])
def test_settlement_flag_never_coerces_untrusted_values(bad):
    with pytest.raises(ValueError, match="boolean"):
        SpotFill("fill", 100, 1000, USDT, unsettled=bad)
    with pytest.raises(ValueError, match="boolean"):
        TradeFillTerms("order", "fill", "BUY", BTC, USDT, 100, 1000, USDT, unsettled=bad)


@pytest.mark.parametrize("field", ["base_quanta", "quote_quanta", "fee_quanta"])
@pytest.mark.parametrize("bad", [True, 1.5, Decimal("NaN"), Decimal("Infinity"), "1"])
def test_fill_intake_requires_integer_quanta_without_coercion(field, bad):
    fill = SpotFill("fill", 100, 1000, USDT)
    with pytest.raises(ValueError):
        replace(fill, **{field: bad})


def test_canonical_fill_template_preserves_independent_commodity_oracle():
    """The oracle states economic legs directly, independently of both builders."""
    bnb = AssetScaleSpec("BNB", 2)
    for side, unsettled, fee_asset, fee, gated in [
        ("BUY", False, USDT, 3, False),
        ("BUY", True, BTC, 2, False),
        ("BUY", False, bnb, 7, False),
        ("SELL", False, USDT, 3, True),
        ("SELL", True, BTC, 2, False),
        ("SELL", False, bnb, -7, True),
    ]:
        terms = SpotOrderTerms(BTC, USDT, side, proceeds_on_settlement=gated)
        fill = SpotFill("fill", 100, 1000, fee_asset, fee, unsettled)
        postings = _spot_fill_postings("order", terms, fill)
        got = [(p.account.scale, p.account.account_class, p.account.sub_key, p.delta_quanta) for p in postings]
        sent, received, debit, credit = (USDT, BTC, 1000, 100) if side == "BUY" else (BTC, USDT, 100, 1000)
        target = C.CLEARING_UNSETTLED if gated or unsettled else C.ASSET_AVAILABLE
        key = "sale-proceeds:order" if gated else "fill" if unsettled else ""
        expected = [(sent, C.RESERVATION_HOLD, "order", -debit),
                    (sent, C.CLEARING_EXCHANGE_SWAP, "fill", debit),
                    (received, C.CLEARING_EXCHANGE_SWAP, "fill", -credit),
                    (received, target, key, credit)]
        if fee > 0:
            source, source_key = (target, key) if fee_asset == received else (C.RESERVATION_HOLD, "order")
            expected += [(fee_asset, source, source_key, -fee), (fee_asset, C.EXPENSE_FEE, "", fee)]
        else:
            expected += [(fee_asset, C.INCOME_REBATE, "", fee),
                         (fee_asset, C.CLEARING_UNSETTLED, "rebate:fill", -fee)]
        assert got == expected
        for scale in {row[0] for row in expected}:
            assert sum(delta for asset, _, _, delta in got if asset == scale) == 0


@pytest.mark.parametrize("changed", [
    {"base": "BTC"}, {"fee_asset": "USDT"}, {"fill_id": []},
    {"proceeds_key": " "}, {"proceeds_key": "sale-proceeds:other"},
])
def test_template_rejects_untyped_or_incompatible_terms(changed):
    terms = TradeFillTerms("order", "fill", "BUY", BTC, USDT, 100, 1000, USDT)
    with pytest.raises(ValueError):
        spot_fill_postings(replace(terms, **changed))


@pytest.mark.parametrize("case", ["fee_exceeds_fill", "fee_scale_mismatch", "unknown_order"])
def test_untranslatable_fill_is_durable_idempotent_evidence_and_freezes_new_risk(tmp_path, case):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    before = oms.store.verify()
    fill = SpotFill("unsupported", 100, 1000, BTC, 101)
    order_id = "order-1"
    if case == "fee_scale_mismatch":
        fill = replace(fill, fee_asset=AssetScaleSpec("BTC", 4), fee_quanta=1)
    elif case == "unknown_order":
        fill = replace(fill, fee_asset=USDT, fee_quanta=1)
        order_id = "unknown"
    for _ in range(2):
        with pytest.raises(ValueError):
            oms.fill(order_id, fill, at=START)
        oms = WorkflowOMS(FinancialStore(path), SCOPE)
        assert oms.store.verify() == before
        assert oms.store.balance(SCOPE, HELD) == 9968
        assert FinancialStore.scope_snapshot(path, SCOPE).reconciliation_breaks == 1
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("SELECT payload FROM observed_venue_events WHERE obs_event_id='fill:unsupported'").fetchall()
        assert len(rows) == 1
        body = json.loads(rows[0][0])
        assert body["effect"]["fee_quanta"] == fill.fee_quanta and body["order_id"] == order_id
        assert db.execute("SELECT reason_code FROM reconciliation_breaks").fetchall() == [
            ("OBSERVATION_TRANSLATION_FAILED",),
        ]
    with pytest.raises(AdmissionsFrozenError, match="cannot transmit"):
        step(oms, OrderEventKind.BEGIN_SEND)


def test_conflicting_untranslated_observation_preserves_both_raw_facts(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    first = SpotFill("conflict", 100, 1000, BTC, 101)
    with pytest.raises(ValueError, match="fee exceeds"):
        oms.fill("order-1", first, at=START)
    with pytest.raises(IdempotencyConflictError, match="different evidence"):
        oms.fill("order-1", replace(first, fee_quanta=102), at=START)
    with closing(sqlite3.connect(path)) as db:
        original, = db.execute("SELECT payload FROM observed_venue_events").fetchone()
        assert json.loads(original)["effect"]["fee_quanta"] == 101
        conflict, = db.execute("SELECT evidence FROM reconciliation_breaks WHERE reason_code='OBSERVATION_ID_CONFLICT'").fetchone()
        assert json.loads(conflict)["effect"]["fee_quanta"] == 102
    assert oms.store.balance(SCOPE, HELD) == 9968
    oms.store.verify()


def test_cancel_ack_then_overfill_does_not_discard_observation_or_release_hold(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    for kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.DELIVERY_UNKNOWN,
                 OrderEventKind.BEGIN_CANCEL, OrderEventKind.CANCEL_ACK):
        step(oms, kind)
    before = oms.store.verify()
    requested = oms.store.attempt(SCOPE, "order-1").requested_quanta
    with pytest.raises(AccountingInvariantError, match="fill exceeds"):
        oms.fill("order-1", SpotFill("overfill", requested + 1, 1000, USDT), at=START)
    restarted = FinancialStore(path)
    assert restarted.verify() == before
    assert restarted.balance(SCOPE, HELD) == 9968
    assert restarted.attempt(SCOPE, "order-1").filled_quanta == 0
    assert FinancialStore.scope_snapshot(path, SCOPE).reconciliation_breaks == 1
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM observed_venue_events WHERE obs_event_id='fill:overfill'").fetchone() == (1,)


def test_malformed_quarantine_command_cannot_write_evidence(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    with pytest.raises(ValueError, match="typed observed fact"):
        store.quarantine_observation(OrderEvent("order", OrderEventKind.BEGIN_SEND))
    assert store.verify().seq == 0
