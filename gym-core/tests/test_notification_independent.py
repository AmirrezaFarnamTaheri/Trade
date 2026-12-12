"""Independent local adversarial outbox review; no external transport is used."""

import copy
import json
import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import timedelta
from threading import Barrier, Event

import pytest

from gym.adapters import notification_webhook as webhook
from gym.cli import main
from gym.domain.model import iso, parse_ts
from gym.domain.portfolio_notifications import endpoint_sha256
from gym.services import persistent_paper as accounts
from gym.services import portfolio_notifications as notifications
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_history_storage import migrate_paper_history
from gym.services.portfolio_evidence_review import assess_portfolio_evidence
from tests.test_persistent_paper import decision
from tests.test_portfolio_evidence_review import setup as review_setup
from tests.test_portfolio_notifications import (
    ENDPOINT,
    accepted,
    dispatch,
    resolve,
    setup,
)
from tests.test_workbench_cli import write


def _count(root):
    with sqlite3.connect((root / "experiments.sqlite3").as_uri() + "?mode=ro", uri=True) as conn:
        return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]


def _paged_review(tmp_path, monkeypatch):
    root, evidence, _, value, clock, _, _ = review_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(notifications, "now_utc", lambda: clock["at"])
    migrate_paper_history(root, {"schema": "tradinggym-paper-history-migration/1", "request_id": "paged-notification",
        "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
        "expected_account_revision": 1})
    current = decision()
    current.update(request_id="paged-review-state", as_of=iso(clock["at"]), proposals=[])
    for market in current["markets"]:
        market.update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]))
    saved = accounts.persistent_paper_decision(root, current, evidence_root=evidence)
    value.update(expected_account_revision=2)
    reviewed = assess_portfolio_evidence(root, value, evidence_root=evidence)
    request = {"schema": "tradinggym-portfolio-notification/1", "request_id": "queue-paged", "notification_id": "risk-1",
        "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
        "review_record_id": reviewed["record_id"], "report_sha256": reviewed["report_sha256"],
        "destination": {"destination_id": "operator", "endpoint_sha256": endpoint_sha256(ENDPOINT),
                        "transport": "HTTPS_WEBHOOK"},
        "as_of": iso(clock["at"]), "expires_at": reviewed["report"]["expires_at"], "max_attempts": 3, "retry_seconds": 5}
    notifications.enqueue_portfolio_notification(root, request)
    return root, saved, clock


@pytest.mark.parametrize("corrupt", [False, True])
def test_queued_paged_source_is_verified_again_before_any_dispatch(tmp_path, monkeypatch, corrupt):
    root, saved, clock = _paged_review(tmp_path, monkeypatch)
    assert saved["report"]["financial_journal"]["format"] == "SQLITE3_PAGESET_V1"
    journal = root / "experiments.sqlite3"
    if corrupt:
        with sqlite3.connect(journal) as conn:
            guard, = conn.execute("SELECT sql FROM sqlite_master WHERE name='frozen_event'").fetchone()
            key, encoded = conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.record_type')='SNAPSHOT_PAGE' ORDER BY seq LIMIT 1").fetchone()
            body = json.loads(encoded)
            body["base64"] = "A" + body["base64"][1:]
            conn.execute("DROP TRIGGER frozen_event")
            conn.execute("UPDATE events SET body=? WHERE id=?", (json.dumps(body), key))
            conn.execute(guard)
    before, calls = _count(root), []

    def send(*_args, **_kwargs):
        calls.append(True)
        return accepted()

    if corrupt:
        with pytest.raises(ValueError, match="digest|identity"):
            notifications.read_portfolio_notification(root, "risk-1")
        with pytest.raises(ValueError, match="digest|identity"):
            notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=send)
        assert _count(root) == before and calls == []
    else:
        status = notifications.read_portfolio_notification(root, "risk-1")
        assert status["payload"]["source_state_id"] == saved["state_id"] and status["payload"]["account_revision"] == 2
        assert notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=send)["status"] == "TRANSPORT_ACCEPTED"
        assert calls == [True] and accounts.read_paper_account(root, "case-1") == saved


def test_lost_outcome_transaction_after_external_acceptance_stays_uncertain(tmp_path, monkeypatch):
    root, initial, clock, _, _ = setup(tmp_path, monkeypatch)
    original, calls = notifications._save_outcome, []

    def uncommitted(registry, *args):
        original(registry, *args)
        raise OSError("interrupted before outcome transaction commit")

    def send(*_args, **_kwargs):
        calls.append(True)
        return accepted()

    with monkeypatch.context() as patch:
        patch.setattr(notifications, "_save_outcome", uncommitted)
        with pytest.raises(OSError, match="before outcome"):
            notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=send)
    retry = notifications.dispatch_portfolio_notification(root, dispatch(clock), transport=send)
    assert retry["status"] == "DELIVERY_OUTCOME_UNKNOWN" and retry["outcome_record_id"] is None and calls == [True]
    with pytest.raises(ValueError, match="reconciliation"):
        notifications.dispatch_portfolio_notification(root, dispatch(clock, "unsafe-resend"), endpoint=ENDPOINT, transport=send)
    notifications.reconcile_portfolio_notification(root, resolve(clock, retry))
    assert notifications.read_portfolio_notification(root, "risk-1")["status"] == "TRANSPORT_ACCEPTED"
    assert accounts.read_paper_account(root, "case-1") == initial and calls == [True]


def test_concurrent_different_dispatch_identities_do_not_duplicate_acceptance(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    barrier, calls = Barrier(2), []

    def send(*_args, **_kwargs):
        calls.append(True)
        return accepted()

    def attempt(index):
        barrier.wait(timeout=3)
        try:
            return notifications.dispatch_portfolio_notification(root, dispatch(clock, f"send-{index}"), endpoint=ENDPOINT, transport=send)
        except ValueError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert len(calls) == 1
    assert sum(isinstance(value, ValueError) for value in results) == 1
    assert len(notifications.read_portfolio_notification(root, "risk-1")["attempts"]) == 1


def test_conflicting_concurrent_reconciliations_have_one_immutable_winner(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    unknown = notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT,
        transport=lambda *_args, **_kwargs: {"status": "DELIVERY_OUTCOME_UNKNOWN", "http_status": None})
    before, barrier = _count(root), Barrier(2)

    def observe(outcome):
        request = resolve(clock, unknown, outcome)
        request["request_id"] = outcome.lower()
        barrier.wait(timeout=3)
        try:
            return notifications.reconcile_portfolio_notification(root, request)
        except ValueError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(observe, ("CONFIRMED_ACCEPTED", "CONFIRMED_NOT_ACCEPTED")))
    assert sum(isinstance(value, ValueError) for value in results) == 1 and _count(root) == before + 1
    winner = next(value for value in results if isinstance(value, dict))
    expected = "TRANSPORT_ACCEPTED" if winner["status"] == "CONFIRMED_ACCEPTED" else "RETRY_WAIT"
    assert notifications.read_portfolio_notification(root, "risk-1")["status"] == expected


def test_acceptance_observed_after_expiry_is_retained_without_resending(tmp_path, monkeypatch):
    root, _, clock, request, _ = setup(tmp_path, monkeypatch)
    original = dispatch(clock)

    def accept_late(*_args, **_kwargs):
        clock["at"] = parse_ts(request["expires_at"]) + timedelta(seconds=1)
        return accepted()

    observed = notifications.dispatch_portfolio_notification(root, original, endpoint=ENDPOINT, transport=accept_late)
    assert observed["status"] == "TRANSPORT_ACCEPTED"
    assert notifications.dispatch_portfolio_notification(root, original) == observed
    state = notifications.read_portfolio_notification(root, "risk-1")
    assert state["expired_at_read"] and state["status"] == "TRANSPORT_ACCEPTED"


@pytest.mark.parametrize("secret_field", ["endpoint", "bearer"])
def test_cli_invalid_secret_value_is_not_retained_or_echoed(tmp_path, monkeypatch, capsys, secret_field):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    before = _count(root)
    sentinel = "private-secret-with-control\r\nvalue"
    monkeypatch.setenv("NOTICE_URL", sentinel if secret_field == "endpoint" else ENDPOINT)
    monkeypatch.setenv("NOTICE_TOKEN", sentinel if secret_field == "bearer" else "safe-token")
    monkeypatch.setattr(notifications, "send_webhook", lambda *_args, **_kwargs: pytest.fail("invalid credentials sent"))
    value = write(tmp_path / "request.json", dispatch(clock))
    assert main(["workbench", "portfolio-notification-dispatch", str(root), value,
                 "--endpoint-env", "NOTICE_URL", "--bearer-env", "NOTICE_TOKEN"]) == 2
    output = capsys.readouterr()
    assert "private-secret" not in output.out + output.err and ENDPOINT not in output.out + output.err
    assert _count(root) == before


def test_slow_dns_serializes_outbox_writes_but_expiry_still_prevents_payload(tmp_path, monkeypatch):
    root, _, clock, request, _ = setup(tmp_path, monkeypatch)
    entered, release, second_started = Event(), Event(), Event()
    calls = []

    def dns(*_args, **_kwargs):
        entered.set()
        assert release.wait(timeout=3)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]

    class Connection:
        def __init__(self, *_args):
            pass

        def connect(self):
            pass

        def request(self, *_args, **_kwargs):
            calls.append(True)
            pytest.fail("expired notification payload sent")

        def close(self):
            pass

    monkeypatch.setattr(socket, "getaddrinfo", dns)
    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", Connection)
    monkeypatch.setattr(webhook, "now_utc", lambda: clock["at"])
    second = copy.deepcopy(request)
    second.update(notification_id="risk-2", request_id="queue-2")

    def queue_second():
        second_started.set()
        return notifications.enqueue_portfolio_notification(root, second)

    with ThreadPoolExecutor(max_workers=2) as pool:
        sending = pool.submit(notifications.dispatch_portfolio_notification, root, dispatch(clock), endpoint=ENDPOINT)
        assert entered.wait(timeout=2)
        waiting = pool.submit(queue_second)
        try:
            assert second_started.wait(timeout=2)
            with pytest.raises(TimeoutError):
                waiting.result(timeout=0.05)
            status = notifications.read_portfolio_notification(root, "risk-1")
            assert status["status"] == "DELIVERY_OUTCOME_UNKNOWN"
            clock["at"] = parse_ts(request["expires_at"]) + timedelta(seconds=1)
        finally:
            release.set()
        assert sending.result(timeout=3)["status"] == "DEFINITELY_NOT_SENT"
        with pytest.raises(ValueError, match="expired"):
            waiting.result(timeout=3)
    assert calls == []


def test_public_read_preserves_delete_mode_and_observes_committed_live_wal(tmp_path, monkeypatch, capsys):
    root, _, _, request, _ = setup(tmp_path, monkeypatch)
    journal = root / "experiments.sqlite3"
    with sqlite3.connect(journal) as conn:
        assert conn.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
    before = journal.read_bytes()
    assert main(["workbench", "portfolio-notification-read", str(root), "risk-1"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "QUEUED"
    assert journal.read_bytes() == before
    second = copy.deepcopy(request)
    second.update(notification_id="risk-2", request_id="queue-2")
    with ExperimentRegistry(root, store="demo"):
        queued = notifications.enqueue_portfolio_notification(root, second)
        assert (root / "experiments.sqlite3-wal").stat().st_size > 0
        assert main(["workbench", "portfolio-notification-read", str(root), "risk-2"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["queue_id"] == queued["record_id"] and result["read_only"]
