"""A reference journal belongs to one account, and a second arm may not share it.

The residual this file closes: `ReferenceV2Ledger` and `ReferenceAuditLedger` keyed their journal by a
module constant (`"reference-spot-v2"`, `"reference-spot-audit"`) instead of by the account that owns
the run, so two arms of one class could not have told their books apart. Separation was an accident of
every run happening to open its own journal file; nothing refused a second arm.

Why the identity is a *default a caller replaces* instead of being derived from the arm name: the
account id is digested into every decision frame (`_decision_frame` -> `ScopeKey` ->
`scope_component_ref` -> `DecisionFrame.frame_id`, `domain/forecasts/decision_frame.py:53-54,100`), so
deriving it from the arm would rewrite every recorded frame id and every transition digest. Recorded
numbers may not move, so the default stays byte-identical and an owner opts in with `journal_account`,
while `claim_journal` refuses a second ledger on one path.

(a) two ledgers of one class with different accounts get distinct journal identities;
(b) two ledgers on ONE journal path are refused with `ReferenceJournalClaimError`, never merged;
(c) one arm replaying as usual produces exactly the numbers the previous code produced.
"""

from __future__ import annotations

from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.store import MarketDB
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import InstrumentId
from gym.services.trading.promoted_portfolio import arm_account_id
from gym.services.trading.reference_audit import (
    DEFAULT_JOURNAL_ACCOUNT as AUDIT_DEFAULT_ACCOUNT,
)
from gym.services.trading.reference_audit import (
    FrozenReferenceTrace,
    ReferenceAuditLedger,
    ReferenceJournalClaimError,
    compare_reference_ledgers,
)
from gym.services.trading.reference_v2 import (
    DEFAULT_JOURNAL_ACCOUNT as V2_DEFAULT_ACCOUNT,
)
from gym.services.trading.reference_v2 import ReferenceV2Ledger, rules_history
from tests.support import START

SYMBOL = "BTCUSDT"
DAY = timedelta(days=1)
PRICE = Decimal("10")


def _history(tmp_path):
    """One ACTIVE instrument vintage so the venue-quanta replay can price, size and fill."""
    db = MarketDB(tmp_path / "market.db")
    active = InstrumentRealityBundle(
        "wallex:" + SYMBOL, "DEFAULT", "ACTIVE", "epoch-1",
        AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6), START, None, START, "initial-rules",
    )
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex(SYMBOL), {}, {
            "stepSize": 6, "tickSize": 2, "minQty": "0.000001", "minNotional": "1",
        }, "first-seen-test", START)
        record_instrument_reality(db.c, active)
        return rules_history(db.c, (SYMBOL,))


def _three_decisions(ledger):
    """The same three targets the venue-quanta reality fixture uses: two buys inside one day, then a third."""
    for at, weight in ((START, ".3"), (START + DAY - timedelta(seconds=1), ".4"), (START + DAY, ".6")):
        ledger.rebalance_to_targets(at, {SYMBOL: Decimal(weight)}, {SYMBOL: PRICE})
    return ledger


# --- (a) each account keys its own journal identity ---------------------------------------------


def test_two_audit_ledgers_of_one_class_get_distinct_journal_identities(tmp_path):
    """The identity is the account, not the module: the same class, two arms, two journals."""
    left = ReferenceAuditLedger(Decimal("100"), path=tmp_path / "left.db",
                                journal_account=arm_account_id("ARM_LEFT"))
    right = ReferenceAuditLedger(Decimal("100"), path=tmp_path / "right.db",
                                 journal_account=arm_account_id("ARM_RIGHT"))

    assert left.journal_account == "reference-arm:ARM_LEFT"
    assert right.journal_account == "reference-arm:ARM_RIGHT"
    assert left.scope != right.scope and left.scope.account_id == left.journal_account
    # Each opening transaction is filed under the arm's own account, so a shared journal could not
    # hand one arm's balances to the other.
    assert left.store.scope_sequence(left.scope) == 1 and left.store.scope_sequence(right.scope) == 0
    assert right.store.scope_sequence(right.scope) == 1 and right.store.scope_sequence(left.scope) == 0


def test_the_venue_quanta_ledger_identity_is_per_account(tmp_path):
    history = _history(tmp_path)
    left = ReferenceV2Ledger(Decimal("100"), path=tmp_path / "left.db", history=history,
                             journal_account=arm_account_id("ARM_LEFT"))
    right = ReferenceV2Ledger(Decimal("100"), path=tmp_path / "right.db", history=history,
                              journal_account=arm_account_id("ARM_RIGHT"))

    assert (left.scope.account_id, right.scope.account_id) == ("reference-arm:ARM_LEFT",
                                                               "reference-arm:ARM_RIGHT")
    assert left.oms.scope == left.scope and right.oms.scope == right.scope

    _three_decisions(left)
    _three_decisions(right)
    assert left.cash == right.cash and left.units == right.units, \
        "the same tape on two accounts: an identity must not move the economics"
    assert left.store.scope_sequence(right.scope) == 0, \
        "the right arm's account wrote nothing into the left arm's journal"


def test_the_default_identities_are_the_recorded_ones(tmp_path):
    """The defaults are unchanged, because they are digested into every recorded decision frame."""
    assert (V2_DEFAULT_ACCOUNT, AUDIT_DEFAULT_ACCOUNT) == ("reference-spot-v2", "reference-spot-audit")

    venue = ReferenceV2Ledger(Decimal("100"), path=tmp_path / "venue.db", history=_history(tmp_path))
    assert (venue.journal_account, venue.scope.account_id) == ("reference-spot-v2", "reference-spot-v2")
    assert venue.oms.scope == venue.scope, "orders and capital leases read the ledger's own scope"

    audit = ReferenceAuditLedger(Decimal("100"), path=tmp_path / "audit.db")
    assert (audit.journal_account, audit.scope.account_id) == ("reference-spot-audit", "reference-spot-audit")

    for rejected in ("", " "):
        with pytest.raises(ValueError, match="scope required"):
            ReferenceAuditLedger(Decimal("100"), path=tmp_path / "rejected.db", journal_account=rejected)


# --- (b) one journal path is one account; a second arm is refused, not merged ---------------------


def test_two_arms_cannot_share_one_journal_path(tmp_path):
    history = _history(tmp_path)
    shared = tmp_path / "shared.db"
    first = ReferenceV2Ledger(Decimal("100"), path=shared, history=history,
                              journal_account=arm_account_id("ARM_A"))
    _three_decisions(first)
    assert first.fills and first.journal_account == "reference-arm:ARM_A"

    with pytest.raises(ReferenceJournalClaimError) as refused:
        ReferenceV2Ledger(Decimal("100"), path=shared, history=history,
                          journal_account=arm_account_id("ARM_B"))
    assert "reference-arm:ARM_B" in str(refused.value)
    assert "must open its own journal" in str(refused.value)

    # The refusal left the first arm's book exactly as it was: nothing was merged into it.
    assert first.head.seq == 25 and len(first.fills) == 3
    assert first.cash == Decimal("39.953170") and first.units == {SYMBOL: Decimal("5.99687690")}

    # The same arm may not re-open the path either: reusing a journal would fund one account twice.
    with pytest.raises(ReferenceJournalClaimError):
        ReferenceV2Ledger(Decimal("100"), path=shared, history=history,
                          journal_account=arm_account_id("ARM_A"))

    # Another path is still free, so the refusal is about sharing, not about running twice.
    second = ReferenceV2Ledger(Decimal("100"), path=tmp_path / "own.db", history=history,
                               journal_account=arm_account_id("ARM_B"))
    assert second.journal_account == "reference-arm:ARM_B" and second.head is None


def test_the_audit_ledger_refuses_a_journal_another_ledger_opened(tmp_path):
    shared = tmp_path / "financial.db"
    audit = ReferenceAuditLedger(Decimal("100"), path=shared)
    assert audit.journal_account == "reference-spot-audit"

    with pytest.raises(ReferenceJournalClaimError):
        ReferenceAuditLedger(Decimal("100"), path=shared, journal_account=arm_account_id("ARM_B"))
    with pytest.raises(ReferenceJournalClaimError):
        ReferenceV2Ledger(Decimal("100"), path=shared, history=_history(tmp_path),
                          journal_account=arm_account_id("ARM_B"))
    assert isinstance(ReferenceJournalClaimError("kept a ValueError for callers"), ValueError)


# --- (c) one arm's replay is unchanged: the numbers below were measured on the previous code ------


def test_the_single_venue_quanta_arm_is_unchanged(tmp_path):
    ledger = _three_decisions(ReferenceV2Ledger(Decimal("100"), path=tmp_path / "venue.db",
                                                history=_history(tmp_path)))

    assert ledger.journal_account == "reference-spot-v2"
    assert ledger.cash == Decimal("39.953170")
    assert ledger.units == {SYMBOL: Decimal("5.99687690")}
    assert [(fill.side, str(fill.price), str(fill.gross_qty), str(fill.fee_amount), fill.fee_asset)
            for fill in ledger.fills] == [
        ("BUY", "10.00", "3.00390500", "0.00390508", "BASE"),
        ("BUY", "10.00", "0.99973700", "0.00129966", "BASE"),
        ("BUY", "10.00", "2.00104100", "0.00260136", "BASE"),
    ]
    assert ledger.total_fees_quote_equiv == Decimal("0.0780610000")
    assert ledger.cumulative_turnover_quote == Decimal("60.046830")
    assert ledger.head.seq == 25
    assert ledger.head.tx_sha256 == "6c1434b77f2bda9fc0e6d624a2a6679d272dad0b9293a0c1cb2c0f31556494ab"
    # Frame ids are the digest of the scoped state, which is why the default identity must not move.
    assert [row["frame_id"] for row in ledger.transitions] == [
        "eb56607fd86eb8e3d396fd53c889b5230f3f3ca228250ab7340cb0f69eb6ad98",
        "4ebb49b28ee4f1211f6d5ea812b53f57958e349d09fac2b97a970841a91890fc",
        "4cc06492c4fd43df6ce616c65481f6d6568430e7c1b27e10c869b3eca146de27",
    ]
    assert [row["pnl_waterfall"]["net_pnl"] for row in ledger.transitions] == [
        "-0.0390508", "-0.0129966", "-0.0260136",
    ]


def test_the_single_audit_arm_is_unchanged(tmp_path):
    cash = Decimal("100")
    control = FrozenReferenceTrace(cash)
    audited = ReferenceAuditLedger(cash, path=tmp_path / "financial.db")
    assert audited.journal_account == "reference-spot-audit"

    for offset, price, weight in ((0, "10.03", ".6"), (1, "9.75", ".8"), (2, "12.05", ".2"),
                                  (3, "12.01", "0")):
        for ledger in (control, audited):
            ledger.rebalance_to_targets(START + timedelta(days=offset), {SYMBOL: Decimal(weight)},
                                        {SYMBOL: Decimal(price)})

    parity = compare_reference_ledgers(control, audited)
    assert (parity["status"], parity["matched"], parity["transition_count"],
            parity["ledger_head"]["seq"]) == ("MATCH", 4, 4, 5)
    assert audited.cash == Decimal("116.557795395218717111675844000000000000000000000000")
    assert audited.units == {SYMBOL: Decimal("7.0010000000000E-19")}
    assert [(fill.side, str(fill.price), str(fill.gross_qty)) for fill in audited.fills] == [
        ("BUY", "10.03", "5.989840631305243177"),
        ("BUY", "9.75", "2.081938703839284746"),
        ("SELL", "12.05", "6.123335936186733694"),
        ("SELL", "12.01", "1.937950085822106342"),
    ]
    # Postings parity is digest parity: no journal transition moved.
    assert [row["differences"] for row in parity["transitions"]] == [[], [], [], []]
    assert [row["v1_sha256"] for row in parity["transitions"]] == [
        "b2a4df79c95eeb41ef4721130d99ac48262f6be797564f1171fc96058a6c116e",
        "280adeaf15592fc6326a8feb02647c932b005a57ae0f73378356e4c76a574056",
        "d72005eb5a11ded9e1229c176c2e1fcc6a9563bfb390c5b0629e394407a1abbc",
        "6c3107d6bddeb491dd4773105db9fc0ffeeb18b428c7dd48426e67a709b5adaa",
    ]
    assert [row["audit_sha256"] for row in parity["transitions"]] == \
        [row["v1_sha256"] for row in parity["transitions"]]
