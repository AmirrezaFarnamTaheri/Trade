"""Webhook transport tests never open a real socket or send an external message."""

import socket

import pytest

from gym.adapters import notification_webhook as webhook
from gym.domain.portfolio_notifications import endpoint_sha256


@pytest.mark.parametrize("endpoint", ["http://example.com/x", "https://user:secret@example.com/x",
    "https://example.com:8443/x", "https://example.com/x#fragment", "https://example.com/\r\nheader",
    "https://example.com:broken/x"])
def test_endpoint_contract_rejects_unsafe_or_ambiguous_forms(endpoint):
    with pytest.raises(ValueError):
        endpoint_sha256(endpoint)


@pytest.mark.parametrize("addresses", [["127.0.0.1"], ["10.0.0.1"], ["169.254.169.254"], ["::1"],
    ["::ffff:127.0.0.1"], ["64:ff9b::7f00:1"], ["2002:7f00:1::1"], ["224.0.0.1"],
    ["8.8.8.8", "192.168.1.1"], []])
def test_destination_resolution_rejects_private_mixed_and_non_unicast_addresses(monkeypatch, addresses):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs:
        [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses])
    with pytest.raises(ValueError):
        webhook._public_address("example.invalid")


@pytest.mark.parametrize("outcome,expected", [(202, "TRANSPORT_ACCEPTED"), (302, "DELIVERY_OUTCOME_UNKNOWN"),
    (429, "DELIVERY_OUTCOME_UNKNOWN"), (503, "DELIVERY_OUTCOME_UNKNOWN"), ("connect-failure", "DEFINITELY_NOT_SENT"),
    ("request-timeout", "DELIVERY_OUTCOME_UNKNOWN"), ("response-timeout", "DELIVERY_OUTCOME_UNKNOWN")])
def test_one_pinned_attempt_classifies_uncertainty_without_redirects_or_response_body(monkeypatch, outcome, expected):
    calls = []

    class Connection:
        def __init__(self, host, address, timeout):
            calls.append((host, address, timeout))

        def connect(self):
            if outcome == "connect-failure":
                raise OSError("credential-bearing connection error")

        def request(self, method, path, **kwargs):
            calls.append((method, path, kwargs))
            if outcome == "request-timeout":
                raise TimeoutError("credential-bearing request error")

        def getresponse(self):
            if outcome == "response-timeout":
                raise TimeoutError("credential-bearing response error")
            return type("Response", (), {"status": outcome})()

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(webhook, "_public_address", lambda _host: "8.8.8.8")
    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", Connection)
    result = webhook.send_webhook("https://example.invalid/secret", b'{}', "a" * 64, bearer_token="secret")
    assert result["status"] == expected and calls[-1] == "closed"
    assert calls[0] == ("example.invalid", "8.8.8.8", 5)
    assert "secret" not in str(result)
    assert sum(isinstance(row, tuple) and row[0] == "POST" for row in calls) <= 1


def test_tls_connection_pins_the_validated_address_and_verifies_original_hostname(monkeypatch):
    calls = []
    raw = object()

    class Context:
        def wrap_socket(self, handle, *, server_hostname):
            calls.append((handle, server_hostname))
            return "tls-socket"

    monkeypatch.setattr(socket, "create_connection", lambda address, timeout: calls.append((address, timeout)) or raw)
    connection = webhook._PinnedHTTPSConnection("example.invalid", "8.8.8.8", 5)
    connection._context = Context()
    connection.connect()
    assert calls == [(("8.8.8.8", 443), 5), (raw, "example.invalid")]
    assert connection.sock == "tls-socket"


def test_expiry_after_connection_prevents_sending_the_notification(monkeypatch):
    from datetime import timedelta

    from gym.domain.model import iso
    from tests.support import START

    class Connection:
        def __init__(self, *_args):
            pass

        def connect(self):
            pass

        def request(self, *_args, **_kwargs):
            pytest.fail("expired notification bytes were sent")

        def close(self):
            pass

    monkeypatch.setattr(webhook, "_public_address", lambda _host: "8.8.8.8")
    monkeypatch.setattr(webhook, "_PinnedHTTPSConnection", Connection)
    monkeypatch.setattr(webhook, "now_utc", lambda: START + timedelta(seconds=2))
    result = webhook.send_webhook("https://example.invalid/secret", b'{}', "a" * 64,
                                 expires_at=iso(START + timedelta(seconds=1)))
    assert result == {"status": "DEFINITELY_NOT_SENT", "http_status": None}
