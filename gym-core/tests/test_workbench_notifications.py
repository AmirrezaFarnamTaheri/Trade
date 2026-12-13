"""Public outbox commands preserve recovery and keep invocation secrets off disk."""

import json
from datetime import timedelta

import pytest

from gym.cli import main
from gym.services import portfolio_notifications as notifications
from gym.services.persistent_paper import read_paper_account
from tests.test_portfolio_notifications import (
    ENDPOINT,
    ack,
    dispatch,
    resolve,
    rows,
    setup,
)
from tests.test_workbench_cli import write


def invoke(tmp_path, root, capsys, action, value, *options):
    arguments = ["workbench", "portfolio-notification-" + action, str(root)]
    if action == "read":
        arguments.append(value)
    else:
        arguments.append(write(tmp_path / (action + ".json"), value))
    assert main(arguments + list(options)) == 0
    return json.loads(capsys.readouterr().out)


def test_cli_queued_preview_uncertain_send_reconciliation_and_human_report(tmp_path, monkeypatch, capsys):
    root, initial, clock, request, queued = setup(tmp_path, monkeypatch)
    before = rows(root)
    assert invoke(tmp_path, root, capsys, "queue", request) == queued
    preview = invoke(tmp_path, root, capsys, "read", "risk-1")
    assert preview["payload_sha256"] == queued["payload_sha256"]
    assert preview["status"] == "QUEUED" and preview["read_only"]
    assert rows(root) == before
    calls = []

    def uncertain(endpoint, payload, key, **kwargs):
        calls.append((endpoint, payload, key, kwargs))
        raise TimeoutError("opaque-private-endpoint-and-token")

    monkeypatch.setattr(notifications, "send_webhook", uncertain)
    monkeypatch.setenv("TRADINGGYM_TEST_NOTIFICATION_URL", ENDPOINT)
    monkeypatch.setenv("TRADINGGYM_TEST_NOTIFICATION_TOKEN", "private-test-bearer")
    value = dispatch(clock)
    sent = invoke(tmp_path, root, capsys, "dispatch", value,
                  "--endpoint-env", "TRADINGGYM_TEST_NOTIFICATION_URL",
                  "--bearer-env", "TRADINGGYM_TEST_NOTIFICATION_TOKEN")
    assert sent["status"] == "DELIVERY_OUTCOME_UNKNOWN" and len(calls) == 1
    assert calls[0][0] == ENDPOINT and calls[0][3]["bearer_token"] == "private-test-bearer"
    # Recovery needs only its immutable request. No endpoint or credential is
    # required and no second network effect occurs after an uncertain attempt.
    assert invoke(tmp_path, root, capsys, "dispatch", value) == sent
    assert len(calls) == 1
    clock["at"] += timedelta(seconds=1)
    observed = invoke(tmp_path, root, capsys, "reconcile", resolve(clock, sent))
    assert observed["status"] == "CONFIRMED_ACCEPTED"
    confirmed = invoke(tmp_path, root, capsys, "acknowledge", ack(clock, queued))
    assert confirmed["status"] == "HUMAN_ACKNOWLEDGEMENT_REPORTED"
    final = invoke(tmp_path, root, capsys, "read", "risk-1")
    assert final["human_acknowledgement_reported"] and not final["human_identity_verified"]
    serialized = json.dumps(rows(root)) + json.dumps(final)
    assert ENDPOINT not in serialized and "private-test-bearer" not in serialized
    assert "opaque-private-endpoint-and-token" not in serialized
    assert read_paper_account(root, "case-1") == initial


@pytest.mark.parametrize("name", ["TRADINGGYM_TEST_MISSING", "invalid-name", "https://private.invalid/secret"])
def test_cli_refuses_missing_or_invalid_environment_names_before_attempt(tmp_path, monkeypatch, capsys, name):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    before = rows(root)
    monkeypatch.delenv("TRADINGGYM_TEST_MISSING", raising=False)
    value = write(tmp_path / "dispatch.json", dispatch(clock))
    assert main(["workbench", "portfolio-notification-dispatch", str(root), value, "--endpoint-env", name]) == 2
    output = capsys.readouterr()
    assert "environment variable" in output.err and "private.invalid" not in output.err
    assert rows(root) == before
