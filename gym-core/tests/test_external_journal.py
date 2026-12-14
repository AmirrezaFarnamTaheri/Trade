"""External journal: durable, monotone, never authoritative money fills."""
import sqlite3

import pytest

from gym.domain.account_observations import project_account
from gym.services.external_journal import ExternalJournal


def observation(at, status="open", filled="0"):
    orders = [] if status is None else [{"client_id": "manual-1", "symbol": "BTCUSDT",
                                         "status": status, "filled": filled}]
    return project_account("main", at, orders=orders)


def test_manual_observation_is_append_only_and_survives_restart(tmp_path):
    path = tmp_path / "external_journal.db"
    first = observation("2026-10-31T15:00:00Z")
    with ExternalJournal(path) as j:
        assert j.record(first) == 1
        assert j.record(first) == 0
        assert len(j.events()) == 1
    with ExternalJournal(path) as j:
        assert len(j.events()) == 1
        assert j.record(observation("2026-10-31T15:01:00Z", "canceled", "0.25")) == 1
        rows = j.events()
        assert rows[-1]["raw_status"] == "canceled"
        assert rows[-1]["filled_observed"] == "0.25"
        assert rows[-1]["settlement"] == "UNKNOWN"
        assert rows[-1]["economic_effect"] == "UNVERIFIED"
        assert rows[-1]["authority"] == "READ_ONLY"


def test_missing_venue_list_row_cannot_erase_an_external_order(tmp_path):
    with ExternalJournal(tmp_path / "external.db") as j:
        j.record(observation("2026-10-31T15:00:00Z", "open"))
        assert j.record(observation("2026-10-31T15:01:00Z", None)) == 0
        assert len(j.events()) == 1


def test_stale_snapshot_or_decreasing_cumulative_fill_fails_closed(tmp_path):
    with ExternalJournal(tmp_path / "external.db") as j:
        j.record(observation("2026-10-31T15:02:00Z", "partial", "0.25"))
        with pytest.raises(ValueError, match="stale"):
            j.record(observation("2026-10-31T15:01:00Z", "open", "0"))
        with pytest.raises(ValueError, match="regressed"):
            j.record(observation("2026-10-31T15:03:00Z", "canceled", "0.20"))
        assert len(j.events()) == 1


def test_different_accounts_are_separate_and_forged_authority_is_rejected(tmp_path):
    main = observation("2026-10-31T15:00:00Z")
    credit = project_account("subaccount:credit-1", "2026-10-31T15:00:00Z",
              orders=[{"client_id": "manual-1", "status": "open", "filled": "0"}])
    with ExternalJournal(tmp_path / "external.db") as j:
        assert j.record(main) == 1
        assert j.record(credit) == 1
        forged = dict(main, authority="FUNDED")
        with pytest.raises(ValueError, match="read-only"):
            j.record(forged)
        assert len(j.events()) == 2
        assert {r["account_id"] for r in j.events()} == {"main", "subaccount:credit-1"}


def test_sqlite_event_rows_are_immutable(tmp_path):
    path = tmp_path / "external.db"
    with ExternalJournal(path) as j:
        j.record(observation("2026-10-31T15:00:00Z"))
    db = sqlite3.connect(path)
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE external_order_events SET raw_status='fake'")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("DELETE FROM external_order_events")
    db.close()


@pytest.mark.parametrize("changed", ["side", "quantity", "fee"])
def test_conflicting_order_detail_and_page_cannot_enter_journal(tmp_path, changed):
    from gym.adapters.wallex_order_evidence import (
        parse_manual_order_evidence,
        parse_order_page,
    )

    row = {"clientOrderId": "manual-1", "status": "partial", "symbol": "BTCUSDT",
           "side": "BUY", "origQty": "1", "executedQty": "0.25",
           "fills": [{"quantity": "0.25", "price": "100", "fee": "0.01",
                      "feeAsset": "USDT", "timestamp": 1770000000}]}
    evidence = parse_manual_order_evidence({"success": True, "result": row}, "manual-1")
    other = {**row}
    if changed == "side":
        other["side"] = "SELL"
    elif changed == "quantity":
        other["origQty"] = "2"
    else:
        other["fills"] = [{**row["fills"][0], "fee": "0.02"}]
    page = parse_order_page({"success": True, "result": {"BTCUSDT": [other]}},
                            kind="OPEN", page=1, per_page=10)
    snapshot = observation("2026-10-31T15:00:00Z", "partial", "0.25")
    snapshot.update(order_evidence=[evidence], order_pages=[page])
    with ExternalJournal(tmp_path / "external.db") as journal:
        with pytest.raises(ValueError, match="order changed across separate observations"):
            journal.record(snapshot)
        assert journal.events() == []
        assert journal.latest_snapshot() is None


def test_agreeing_order_detail_and_page_remain_observational(tmp_path):
    from gym.adapters.wallex_order_evidence import (
        parse_manual_order_evidence,
        parse_order_page,
    )

    row = {"clientOrderId": "manual-1", "status": "partial", "symbol": "BTCUSDT",
           "side": "BUY", "origQty": "1", "executedQty": "0.25"}
    evidence = parse_manual_order_evidence({"success": True, "result": row}, "manual-1")
    page = parse_order_page({"success": True, "result": {"BTCUSDT": [row]}},
                            kind="OPEN", page=1, per_page=10)
    snapshot = observation("2026-10-31T15:00:00Z", "partial", "0.25")
    snapshot.update(order_evidence=[evidence], order_pages=[page])
    with ExternalJournal(tmp_path / "external.db") as journal:
        assert journal.record(snapshot) == 1
        saved = journal.latest_snapshot()
        assert saved["order_evidence"] == [evidence]
        assert saved["order_pages"] == [page]
        assert not saved["funded_authority"] and not page["absence_proven"]


def detailed_observation(at, *, side="BUY", requested="1", filled="0.25", fills=None,
                         account="main", symbol="BTCUSDT", via_page=False, balances=None):
    from gym.adapters.wallex_order_evidence import (
        parse_manual_order_evidence,
        parse_order_page,
    )

    order = {"clientOrderId": "manual-1", "status": "partial", "symbol": symbol,
             "side": side, "origQty": requested, "executedQty": filled}
    if fills is not None:
        order["fills"] = fills
    snapshot = project_account(account, at, balances=balances, orders=[{"client_id": "manual-1", "symbol": symbol,
                                                      "status": "partial", "filled": filled}])
    if via_page:
        snapshot["order_pages"] = [parse_order_page({"success": True, "result": {symbol: [order]}},
                                                  kind="HISTORY", page=1, per_page=10)]
    else:
        snapshot["order_evidence"] = [parse_manual_order_evidence({"success": True, "result": order}, "manual-1")]
    return snapshot


def venue_fill(quantity="0.25", fee="0.01", timestamp=1770000000):
    return {"quantity": quantity, "price": "100", "fee": fee, "feeAsset": "USDT", "timestamp": timestamp}


@pytest.mark.parametrize("changes", [
    {"side": "SELL"}, {"requested": "2"}, {"symbol": "ETHUSDT"},
    {"fills": [venue_fill(fee="0.02")]}, {"fills": [venue_fill(timestamp=1770000001)]},
    {"filled": "0.5", "fills": [venue_fill(quantity="0.5")]},
])
def test_external_order_history_cannot_replace_immutable_terms_or_observed_fills(tmp_path, changes):
    path = tmp_path / "external.db"
    first = detailed_observation("2026-10-31T15:00:00Z", fills=[venue_fill()], via_page=True)
    with ExternalJournal(path) as journal:
        journal.record(first)
        # Missing or sparse later observations do not erase earlier evidence.
        journal.record(observation("2026-10-31T15:01:00Z", None))
        journal.record(detailed_observation("2026-10-31T15:02:00Z"))
    with ExternalJournal(path) as journal:
        prior_events = journal.events()
        prior_snapshot = journal.latest_snapshot()
        params = {"fills": [venue_fill()], **changes}
        candidate = detailed_observation("2026-10-31T15:03:00Z", **params)
        with pytest.raises(ValueError, match="historical order|historical fill"):
            journal.record(candidate)
        assert journal.events() == prior_events
        assert journal.latest_snapshot() == prior_snapshot


def test_external_fill_history_allows_cumulative_extension_and_reordered_rows(tmp_path):
    first, second = venue_fill(), venue_fill(timestamp=1770000001)
    with ExternalJournal(tmp_path / "external.db") as journal:
        journal.record(detailed_observation("2026-10-31T15:00:00Z", fills=[first]))
        journal.record(detailed_observation("2026-10-31T15:01:00Z", filled="0.5", fills=[second, first], via_page=True))
        saved = journal.latest_snapshot()["order_pages"][0]["orders"][0]
        assert saved["executed_qty"] == "0.5" and saved["settlement"] == "UNKNOWN"
        assert saved["money_authority"] is False


def test_external_order_identity_is_scoped_to_account(tmp_path):
    with ExternalJournal(tmp_path / "external.db") as journal:
        journal.record(detailed_observation("2026-10-31T15:00:00Z", fills=[venue_fill()]))
        journal.record(detailed_observation("2026-10-31T15:01:00Z", side="SELL", account="subaccount:credit"))
        assert journal.latest_snapshot("subaccount:credit")["order_evidence"][0]["side"] == "SELL"


def test_page_import_preserves_sanitized_detail_for_future_reconciliation(tmp_path):
    from gym.services.operator_actions import operator_action

    payload = {"success": True, "result": {"BTCUSDT": [{"clientOrderId": "manual-1", "status": "partial",
               "symbol": "BTCUSDT", "side": "BUY", "origQty": "1", "executedQty": "0.25",
               "fills": [venue_fill()], "extra_secret": "not-stored"}]}}
    value = {"account_id": "main", "observed_at": "2026-10-31T15:00:00Z", "kind": "HISTORY",
             "page": 1, "per_page": 10, "payload": payload}
    result = operator_action(tmp_path, "order-page-import", value)
    with ExternalJournal(tmp_path / "external_journal.db") as journal:
        saved = journal.latest_snapshot()
        assert saved["order_pages"][0]["orders"] == result["orders"]
        assert "not-stored" not in repr(saved)
        assert saved["funded_authority"] is False
        with pytest.raises(ValueError, match="historical fill"):
            journal.record(detailed_observation("2026-10-31T15:01:00Z", fills=[venue_fill(fee="0.02")]))


@pytest.mark.parametrize("side,basis,after", [
    ("BUY", "VALUE_IS_TOTAL", {"BTC": "1.25", "USDT": "74.99"}),
    ("SELL", "VALUE_IS_TOTAL", {"BTC": "0.75", "USDT": "124.99"}),
    ("BUY", "VALUE_PLUS_LOCKED", {"BTC": "1.25", "USDT": "74.99"}),
])
def test_reported_fill_balance_check_is_exact_and_non_authoritative(tmp_path, side, basis, after):
    from gym.services.operator_actions import operator_action

    def balances(totals, lock):
        from decimal import Decimal
        return {asset: {"value": str(Decimal(value) - lock) if basis == "VALUE_PLUS_LOCKED" else value,
                        "locked": str(lock)} for asset, value in totals.items()}

    path = tmp_path / "external_journal.db"
    with ExternalJournal(path) as journal:
        journal.record(detailed_observation("2026-10-31T15:00:00Z", side=side, filled="0", fills=[],
                                            balances=balances({"BTC": "1", "USDT": "100"}, 0)))
        journal.record(detailed_observation("2026-10-31T15:01:00Z", side=side, fills=[venue_fill()],
                                            balances=balances(after, 0 if basis == "VALUE_IS_TOTAL" else 1)))
    before_bytes = path.read_bytes()
    request = {"account_id": "main", "client_id": "manual-1", "before_at": "2026-10-31T15:00:00Z",
               "after_at": "2026-10-31T15:01:00Z", "base_asset": "BTC", "quote_asset": "USDT",
               "balance_basis": basis}
    report = operator_action(tmp_path, "external-order-balance-check", request)
    assert report["status"] == "MATCHES_DECLARED_FILL_DELTAS"
    assert report["newly_reported_fills"] == 1
    assert all(row["residual"] == "0" for row in report["assets"])
    assert all(len(report[key]) == 64 for key in ("before_sha256", "after_sha256"))
    assert report["settlement"] == "UNKNOWN" and report["economic_effect"] == "UNVERIFIED"
    assert report["funded_authority"] is False and report["snapshot_atomic"] is False
    assert path.read_bytes() == before_bytes


@pytest.mark.parametrize("mode,expected", [
    ("missing", "INCOMPLETE_BALANCE_EVIDENCE"),
    ("other-movement", "UNEXPLAINED_BALANCE_CHANGE"),
    ("missing-fills", "INSUFFICIENT_ORDER_EVIDENCE"),
    ("third-asset-fee", "MATCHES_DECLARED_FILL_DELTAS"),
])
def test_external_balance_check_never_infers_missing_balance_or_unreported_fill(tmp_path, mode, expected):
    from gym.services.operator_actions import operator_action

    def balances(**values):
        return {asset: {"value": value, "locked": "0"} for asset, value in values.items()}

    first = balances(BTC="1", USDT="100", WAL="2")
    second = balances(BTC="1.25", USDT="74.99", WAL="2")
    fills = [venue_fill()]
    if mode == "missing":
        del second["USDT"]
    elif mode == "other-movement":
        second["WAL"]["value"] = "3"
    elif mode == "missing-fills":
        fills = None
    else:
        fills = [{**venue_fill(), "feeAsset": "WAL"}]
        second["USDT"]["value"] = "75"
        second["WAL"]["value"] = "1.99"
    with ExternalJournal(tmp_path / "external_journal.db") as journal:
        journal.record(detailed_observation("2026-10-31T15:00:00Z", filled="0", fills=[], balances=first))
        journal.record(detailed_observation("2026-10-31T15:01:00Z", fills=fills, balances=second))
    report = operator_action(tmp_path, "external-order-balance-check", {
        "account_id": "main", "client_id": "manual-1", "before_at": "2026-10-31T15:00:00Z",
        "after_at": "2026-10-31T15:01:00Z", "base_asset": "BTC", "quote_asset": "USDT",
        "balance_basis": "VALUE_IS_TOTAL"})
    assert report["status"] == expected
    assert report["economic_effect"] == "UNVERIFIED"


def test_external_balance_check_rejects_missing_or_ambiguous_exact_cutoffs(tmp_path):
    from gym.services.operator_actions import operator_action

    request = {"account_id": "main", "client_id": "manual-1", "before_at": "2026-10-31T15:00:00Z",
               "after_at": "2026-10-31T15:01:00Z", "base_asset": "BTC", "quote_asset": "USDT",
               "balance_basis": "VALUE_IS_TOTAL"}
    path = tmp_path / "external_journal.db"
    with pytest.raises(ValueError, match="journal.*unavailable"):
        operator_action(tmp_path, "external-order-balance-check", request)
    assert not path.exists()
    with ExternalJournal(path) as journal:
        first = detailed_observation(request["before_at"], filled="0", fills=[])
        journal.record(first)
        journal.record(first)
        with pytest.raises(ValueError, match="exact.*unavailable"):
            operator_action(tmp_path, "external-order-balance-check", request)
        journal.record(detailed_observation(request["after_at"], fills=[venue_fill()]))
        journal.record(detailed_observation(request["after_at"], fills=[venue_fill()],
                                            balances={"BTC": {"value": "1", "locked": "0"}}))
    with pytest.raises(ValueError, match="ambiguous"):
        operator_action(tmp_path, "external-order-balance-check", request)


def test_balance_check_cli_uses_exact_read_only_receipts_and_ignores_ambient_decimal_context(tmp_path, capsys):
    import json
    from decimal import Inexact, localcontext

    from gym.cli import main

    live = tmp_path / "live"
    live.mkdir()
    path = live / "external_journal.db"
    before_at, after_at = "2026-10-31T15:00:00Z", "2026-10-31T15:01:00Z"
    def balances(btc, usdt):
        return {"BTC": {"value": btc, "locked": "0"}, "USDT": {"value": usdt, "locked": "0"}}

    fill = {**venue_fill(quantity="0.12345678"), "price": "12345.6789", "fee": "0.000123"}
    with ExternalJournal(path) as journal:
        journal.record(detailed_observation(before_at, filled="0", fills=[], balances=balances("1", "10000")))
        journal.record(detailed_observation(after_at, filled="0.12345678", fills=[fill],
                                            balances=balances("1.12345678", "8475.842113092058")))
    # The exact quote debit is 1524.157763907942 plus 0.000123 USDT fee.
    request = tmp_path / "check.json"
    request.write_text(json.dumps({"account_id": "main", "client_id": "manual-1", "before_at": before_at,
               "after_at": after_at, "base_asset": "BTC", "quote_asset": "USDT", "balance_basis": "VALUE_IS_TOTAL"}))
    with localcontext() as ambient:
        ambient.prec = 3
        ambient.traps[Inexact] = True
        assert main(["--data", str(tmp_path), "research", "external-order-balance-check", str(request)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "MATCHES_DECLARED_FILL_DELTAS"
    with ExternalJournal(path, readonly=True) as journal:
        with pytest.raises(ValueError, match="read-only"):
            journal.record(observation(after_at))


def test_read_only_external_inspection_does_not_migrate_legacy_schema(tmp_path):
    from gym.services.external_journal import SCHEMA

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
    original = path.read_bytes()
    with pytest.raises(ValueError, match="current schema"):
        ExternalJournal(path, readonly=True)
    assert path.read_bytes() == original


@pytest.mark.parametrize("missing, expected", [(False, "MATCHES_DECLARED_FILL_DELTAS"),
                                               (True, "INSUFFICIENT_ORDER_EVIDENCE")])
def test_batch_fill_balance_comparison_nets_only_explicit_orders(tmp_path, missing, expected):
    from gym.services.operator_actions import operator_action

    before_at, after_at = "2026-10-31T15:00:00Z", "2026-10-31T15:01:00Z"
    def snapshot(at, quantity, balances, *, omit=False):
        body = detailed_observation(at, filled=quantity, fills=[venue_fill()] if quantity != "0" else [],
                                    balances={asset: {"value": value, "locked": "0"}
                                              for asset, value in balances.items()})
        second = detailed_observation(at, side="SELL", filled=quantity,
                                      fills=[venue_fill(fee="0.02")] if quantity != "0" else [])
        body["orders"].append({**second["orders"][0], "client_id": "manual-2"})
        if not omit:
            body["order_evidence"].append({**second["order_evidence"][0], "client_id": "manual-2"})
        return body

    path = tmp_path / "external_journal.db"
    with ExternalJournal(path) as journal:
        journal.record(snapshot(before_at, "0", {"BTC": "1", "USDT": "100"}))
        journal.record(snapshot(after_at, "0.25", {"BTC": "1", "USDT": "99.97"}, omit=missing))
    order = {"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}
    request = {"account_id": "main", "before_at": before_at, "after_at": after_at,
               "balance_basis": "VALUE_IS_TOTAL", "orders": [order, {**order, "client_id": "manual-2"}]}
    original = path.read_bytes()
    report = operator_action(tmp_path, "external-order-balance-check", request)
    assert report["status"] == expected
    assert not report["collection_complete"] and not report["funded_authority"]
    assert report["economic_effect"] == "UNVERIFIED" and report["settlement"] == "UNKNOWN"
    if missing:
        assert report["assets"] == [] and report["newly_reported_fills"] is None
    else:
        assert report["newly_reported_fills"] == 2
        assert {row["asset"]: row["residual"] for row in report["assets"]} == {"BTC": "0", "USDT": "0"}
        assert report["assets"][1]["expected_delta"] == "-0.03"
        single = dict(request)
        del single["orders"]
        assert operator_action(tmp_path, "external-order-balance-check", {**single, **order})["status"] == "UNEXPLAINED_BALANCE_CHANGE"
    with pytest.raises(ValueError, match="distinct"):
        operator_action(tmp_path, "external-order-balance-check", {**request, "orders": [order, order]})
    assert path.read_bytes() == original


@pytest.mark.parametrize("middle,expected", [
    ("99", "UNEXPLAINED_INTERVAL_CHANGE"),
    ("100", "NO_NEW_REPORTED_FILLS"),
    (None, "INCOMPLETE_INTERVAL_EVIDENCE"),
])
def test_balance_history_does_not_hide_intermediate_residuals_or_missing_order_evidence(tmp_path, middle, expected):
    from gym.services.operator_actions import operator_action

    checkpoints = [f"2026-10-31T15:0{i}:00Z" for i in range(3)]
    path = tmp_path / "external_journal.db"
    with ExternalJournal(path) as journal:
        for at, quote in zip(checkpoints, ("100", middle, "100")):
            value = detailed_observation(at, filled="0", fills=[], balances={
                "BTC": {"value": "1", "locked": "0"}, "USDT": {"value": quote or "100", "locked": "0"}})
            if quote is None:
                value.pop("order_evidence")
            journal.record(value)
    order = {"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}
    request = {"account_id": "main", "balance_basis": "VALUE_IS_TOTAL", "orders": [order]}
    end_to_end = operator_action(tmp_path, "external-order-balance-check", {
        **request, "before_at": checkpoints[0], "after_at": checkpoints[-1]})
    assert end_to_end["status"] == "NO_NEW_REPORTED_FILLS"
    original = path.read_bytes()
    report = operator_action(tmp_path, "external-order-balance-check", {**request, "checkpoints": checkpoints})
    assert report["status"] == expected
    assert report["end_to_end"]["status"] == "NO_NEW_REPORTED_FILLS"
    assert len(report["intervals"]) == 2
    assert report["intervals"][0]["after_sha256"] == report["intervals"][1]["before_sha256"]
    assert report["unexplained_interval_count"] == (2 if middle == "99" else 0)
    assert report["incomplete_interval_count"] == (2 if middle is None else 0)
    if middle == "99":
        assert [row["assets"][1]["residual"] for row in report["intervals"]] == ["-1", "1"]
    assert report["settlement"] == "UNKNOWN" and report["economic_effect"] == "UNVERIFIED"
    assert report["funded_authority"] is False and report["collection_complete"] is False
    assert path.read_bytes() == original


@pytest.mark.parametrize("checkpoints", [[], ["2026-10-31T15:00:00Z"],
    ["2026-10-31T15:00:00Z", "2026-10-31T16:00:00+01:00"],
    ["2026-10-31T15:01:00Z", "2026-10-31T15:00:00Z"], ["2026-10-31T15:00:00Z"] * 34])
def test_balance_history_requires_bounded_strictly_increasing_checkpoints(tmp_path, checkpoints):
    from gym.services.operator_actions import operator_action

    with ExternalJournal(tmp_path / "external_journal.db"):
        pass
    with pytest.raises(ValueError, match="checkpoint"):
        operator_action(tmp_path, "external-order-balance-check", {
            "account_id": "main", "balance_basis": "VALUE_IS_TOTAL", "checkpoints": checkpoints,
            "orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}]})


def test_balance_history_preserves_incremental_fills_and_fee_arithmetic(tmp_path):
    from gym.services.operator_actions import operator_action

    checkpoints = [f"2026-10-31T15:0{i}:00Z" for i in range(3)]
    first, second = venue_fill(), venue_fill(timestamp=1770000001, fee="0.02")
    with ExternalJournal(tmp_path / "external_journal.db") as journal:
        for at, quantity, fills, btc, usdt in zip(checkpoints, ("0", "0.25", "0.5"),
                ([], [first], [second, first]), ("1", "1.25", "1.5"), ("100", "74.99", "49.97")):
            journal.record(detailed_observation(at, filled=quantity, fills=fills, balances={
                "BTC": {"value": btc, "locked": "0"}, "USDT": {"value": usdt, "locked": "0"}}))
    report = operator_action(tmp_path, "external-order-balance-check", {"account_id": "main",
        "checkpoints": checkpoints, "balance_basis": "VALUE_IS_TOTAL",
        "orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}]})
    assert report["status"] == "MATCHES_DECLARED_FILL_DELTAS"
    assert [row["newly_reported_fills"] for row in report["intervals"]] == [1, 1]
    assert report["end_to_end"]["newly_reported_fills"] == 2
    assert all(asset["residual"] == "0" for row in report["intervals"] for asset in row["assets"])
    assert report["end_to_end"]["assets"][1]["expected_delta"] == "-50.03"
    assert report["unexplained_interval_count"] == report["incomplete_interval_count"] == 0


@pytest.mark.parametrize("mode,match", [("missing", "unavailable"), ("ambiguous", "ambiguous")])
def test_balance_history_rejects_missing_or_ambiguous_intermediate_checkpoint(tmp_path, mode, match):
    from gym.services.operator_actions import operator_action

    checkpoints = [f"2026-10-31T15:0{i}:00Z" for i in range(3)]
    with ExternalJournal(tmp_path / "external_journal.db") as journal:
        for at in checkpoints:
            if mode == "missing" and at == checkpoints[1]:
                continue
            journal.record(detailed_observation(at, filled="0", fills=[], balances={
                "BTC": {"value": "1", "locked": "0"}, "USDT": {"value": "100", "locked": "0"}}))
            if mode == "ambiguous" and at == checkpoints[1]:
                journal.record(detailed_observation(at, filled="0", fills=[], balances={
                    "BTC": {"value": "1", "locked": "0"}, "USDT": {"value": "99", "locked": "0"}}))
    with pytest.raises(ValueError, match=match):
        operator_action(tmp_path, "external-order-balance-check", {"account_id": "main",
            "checkpoints": checkpoints, "balance_basis": "VALUE_IS_TOTAL",
            "orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}]})


@pytest.mark.parametrize("selection, match", [
    ({"orders": []}, "one through 64"),
    ({"orders": [{}]}, "explicit order identity"),
    ({"orders": [{"client_id": "", "base_asset": "BTC", "quote_asset": "USDT"}]}, "bounded distinct"),
    ({"orders": [{"client_id": "manual-1", "base_asset": "btc", "quote_asset": "USDT"}]}, "denominations"),
    ({"orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "BTC"}]}, "denominations"),
    ({"orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}] * 65}, "one through 64"),
    ({"orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}],
      "client_id": "manual-1"}, "either one order"),
    ({"client_id": "manual-1", "base_asset": "BTC", "quote_asset": None}, "denominations"),
])
def test_balance_comparison_rejects_malformed_order_selection_before_readback(tmp_path, selection, match):
    path = tmp_path / "external_journal.db"
    with ExternalJournal(path):
        pass
    original = path.read_bytes()
    with ExternalJournal(path, readonly=True) as journal:
        with pytest.raises(ValueError, match=match):
            journal.compare_reported_fills(account_id="main", before_at="2026-10-31T15:00:00Z",
                after_at="2026-10-31T15:01:00Z", balance_basis="VALUE_IS_TOTAL", **selection)
    assert path.read_bytes() == original


def _movement_request(root, *, include_order=True, missing_order=False, missing_asset=False):
    checkpoints = [f"2026-10-31T15:0{i}:00Z" for i in range(3)]
    with ExternalJournal(root / "external_journal.db") as journal:
        for index, (at, usdt) in enumerate(zip(checkpoints, ("100", "84.99", "81.99"))):
            filled = include_order and index > 0
            balances = {"BTC": {"value": "1.25" if filled else "1", "locked": "0"},
                        "USDT": {"value": usdt if include_order else ("100", "110", "107")[index], "locked": "0"}}
            if missing_asset and index == 1:
                del balances["USDT"]
            if include_order:
                snapshot = detailed_observation(at, filled="0.25" if filled else "0",
                                                fills=[venue_fill()] if filled else [], balances=balances)
                if missing_order and index == 1:
                    del snapshot["order_evidence"]
            else:
                snapshot = project_account("main", at, balances=balances)
            journal.record(snapshot)
    return {"account_id": "main", "balance_basis": "VALUE_IS_TOTAL", "checkpoints": checkpoints,
            "orders": [{"client_id": "manual-1", "base_asset": "BTC", "quote_asset": "USDT"}] if include_order else [],
            "declared_movements": [
                {"movement_id": "deposit-1", "asset": "USDT", "kind": "DEPOSIT", "amount": "10",
                 "effective_at": "2026-10-31T16:01:00+01:00", "evidence_ref": "deposit-receipt-1"},
                {"movement_id": "withdrawal-1", "asset": "USDT", "kind": "WITHDRAWAL", "amount": "3",
                 "effective_at": checkpoints[2], "evidence_ref": "withdrawal-receipt-1"},
            ]}


@pytest.mark.parametrize("include_order", [True, False])
def test_cash_movement_scenario_keeps_fill_only_residuals_and_causal_interval_attribution(tmp_path, include_order):
    from gym.services.operator_actions import operator_action

    request = _movement_request(tmp_path, include_order=include_order)
    original = (tmp_path / "external_journal.db").read_bytes()
    report = operator_action(tmp_path, "external-order-balance-check", request)
    assert report["status"] == "UNEXPLAINED_INTERVAL_CHANGE"
    assert [row["assets"][-1]["residual"] for row in report["intervals"]] == (
        ["10.00", "-3.00"] if include_order else ["10", "-3"])
    scenario = report["movement_scenario"]
    assert scenario["status"] == "MATCHES_DECLARED_ORDER_AND_MOVEMENT_DELTAS"
    assert scenario["unexplained_interval_count"] == scenario["incomplete_interval_count"] == 0
    assert scenario["movement_evidence_verified"] is False
    assert scenario["funded_authority"] is False and scenario["settlement"] == "UNKNOWN"
    assert scenario["economic_effect"] == "UNVERIFIED" and scenario["collection_complete"] is False
    assert [row["movement_ids"] for row in scenario["intervals"]] == [["deposit-1"], ["withdrawal-1"]]
    assert [row["assets"][-1]["declared_movement_delta"] for row in scenario["intervals"]] == ["10", "-3"]
    assert all(asset["residual"] == "0" for row in scenario["intervals"] for asset in row["assets"])
    assert scenario["end_to_end"]["assets"][-1]["declared_movement_delta"] == "7"
    assert scenario["declared_movements"][0]["effective_at"] == report["checkpoints"][1]
    assert report["funded_authority"] is False and report["origin_authenticated"] is False
    assert (tmp_path / "external_journal.db").read_bytes() == original


@pytest.mark.parametrize("missing_order,missing_asset", [(True, False), (False, True)])
def test_declared_cash_movements_never_repair_missing_native_evidence(tmp_path, missing_order, missing_asset):
    from gym.services.operator_actions import operator_action

    request = _movement_request(tmp_path, missing_order=missing_order, missing_asset=missing_asset)
    report = operator_action(tmp_path, "external-order-balance-check", request)
    scenario = report["movement_scenario"]
    assert report["status"] == scenario["status"] == "INCOMPLETE_INTERVAL_EVIDENCE"
    assert scenario["incomplete_interval_count"] == 2
    assert scenario["end_to_end"]["status"] == "MATCHES_DECLARED_ORDER_AND_MOVEMENT_DELTAS"
    if missing_order:
        assert scenario["intervals"][0]["assets"] == []
    else:
        assert scenario["intervals"][0]["assets"][-1]["residual"] is None


@pytest.mark.parametrize("change,match", [
    ({"amount": 10.0}, "decimal"), ({"amount": "0"}, "positive"),
    ({"amount": "1e1000"}, "decimal"), ({"kind": "BUY"}, "movement kind"),
    ({"asset": "usdt"}, "asset"), ({"evidence_ref": ""}, "evidence"),
    ({"effective_at": "2026-10-31T15:00:00Z"}, "interval"),
    ({"effective_at": "2026-10-31T15:01:00.0000001Z"}, "time"),
    ({"effective_at": "0001-01-01T00:00:00+01:00"}, "time"),
    ({"effective_at": "2026-10-31T15:03:00Z"}, "interval"),
    ({"movement_id": "withdrawal-1"}, "distinct"), ({"extra": "unsafe"}, "fields"),
])
def test_declared_movement_scenario_rejects_ambiguous_or_unbounded_input(tmp_path, change, match):
    from gym.services.operator_actions import operator_action

    request = _movement_request(tmp_path)
    request["declared_movements"][0].update(change)
    with pytest.raises(ValueError, match=match):
        operator_action(tmp_path, "external-order-balance-check", request)


def test_declared_cash_movements_do_not_treat_missing_assets_as_zero(tmp_path):
    from gym.services.operator_actions import operator_action

    request = _movement_request(tmp_path)
    request["declared_movements"][0]["asset"] = "USD"
    report = operator_action(tmp_path, "external-order-balance-check", request)
    scenario = report["movement_scenario"]
    assert scenario["status"] == "INCOMPLETE_INTERVAL_EVIDENCE"
    row = next(asset for asset in scenario["intervals"][0]["assets"] if asset["asset"] == "USD")
    assert row["observed_delta"] is None and row["residual"] is None


def test_cash_movement_scenario_cannot_hide_opposing_interval_errors(tmp_path):
    from gym.services.operator_actions import operator_action

    request = _movement_request(tmp_path)
    deposit, withdrawal = request["declared_movements"]
    deposit["effective_at"], withdrawal["effective_at"] = withdrawal["effective_at"], deposit["effective_at"]
    scenario = operator_action(tmp_path, "external-order-balance-check", request)["movement_scenario"]
    assert scenario["end_to_end"]["status"] == "MATCHES_DECLARED_ORDER_AND_MOVEMENT_DELTAS"
    assert scenario["status"] == "UNEXPLAINED_INTERVAL_CHANGE"
    assert scenario["unexplained_interval_count"] == 2


def test_cash_movement_scenario_cli_is_exact_under_ambient_decimal_context(tmp_path, capsys):
    import json
    from decimal import Inexact, localcontext

    from gym.cli import main

    root = tmp_path / "live"
    root.mkdir()
    request = _movement_request(root)
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        assert main(["--data", str(tmp_path), "research", "external-order-balance-check", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["movement_scenario"]["status"] == "MATCHES_DECLARED_ORDER_AND_MOVEMENT_DELTAS"


@pytest.mark.parametrize("stamp", ["2026-10-31T15:00:00.0000001Z", "2026-10-31T16:00:00+00:60"])
def test_external_journal_refuses_unrepresentable_observation_before_publication(tmp_path, stamp):
    with ExternalJournal(tmp_path / "external.db") as journal:
        first = observation("2026-10-31T15:00:00Z")
        journal.record(first)
        forged = {**observation("2026-10-31T16:00:00Z", "partial", "0.25"), "observed_at": stamp}
        with pytest.raises(ValueError, match="observation time"):
            journal.record(forged)
        assert len(journal.events()) == 1
        assert journal.latest_snapshot()["observed_at"] == first["observed_at"]
        assert journal.conn.execute("SELECT count(*) FROM external_account_snapshots").fetchone() == (1,)


@pytest.mark.parametrize("cutoff", ["2026-10-31T15:00:00.0000001Z", "2026-10-31T16:00:00+00:60",
                                    "2026-10-31 15:00:00Z"])
def test_external_reconciliation_refuses_invalid_exact_cutoff(tmp_path, cutoff):
    path = tmp_path / "external.db"
    with ExternalJournal(path) as journal:
        journal.record(observation("2026-10-31T15:00:00Z"))
        journal.record(observation("2026-10-31T15:01:00Z"))
    with ExternalJournal(path, readonly=True) as journal:
        with pytest.raises(ValueError, match="observation time"):
            journal.compare_reported_fills(account_id="main", before_at=cutoff,
                after_at="2026-10-31T15:01:00Z", balance_basis="VALUE_IS_TOTAL",
                client_id="manual-1", base_asset="BTC", quote_asset="USDT")


def test_external_reconciliation_preserves_exact_offset_equivalence(tmp_path):
    path = tmp_path / "external.db"
    before, after = "2026-10-31T18:30:00.123456+03:30", "2026-10-31T15:01:00.123456Z"
    with ExternalJournal(path) as journal:
        journal.record(observation(before))
        journal.record(observation(after))
    with ExternalJournal(path, readonly=True) as journal:
        report = journal.compare_reported_fills(account_id="main", before_at="2026-10-31T15:00:00.123456Z",
            after_at="2026-10-31T18:31:00.123456+03:30", balance_basis="VALUE_IS_TOTAL",
            client_id="manual-1", base_asset="BTC", quote_asset="USDT")
        assert report["before_at"] == "2026-10-31T15:00:00.123456+00:00"
        assert report["after_at"] == "2026-10-31T15:01:00.123456+00:00"
        assert report["status"] == "INSUFFICIENT_ORDER_EVIDENCE"
        assert report["settlement"] == "UNKNOWN" and not report["funded_authority"]
