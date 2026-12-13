"""One bounded HTTPS attempt with a pinned public address and no redirects.

The endpoint and optional bearer credential are invocation-only values. Neither
is returned or persisted. HTTP acceptance does not prove human delivery.
"""

import http.client
import ipaddress
import socket
import ssl

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import instant
from ..domain.model import now_utc
from ..domain.portfolio_notifications import endpoint_parts, validate_bearer_token

_TRANSLATION_RANGES = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))


def _public_address(host):
    values = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    addresses = sorted({row[4][0] for row in values})
    if not 1 <= len(addresses) <= 32:
        raise ValueError("notification destination resolution is empty or unbounded")
    for address in addresses:
        parsed = ipaddress.ip_address(address)
        effective = getattr(parsed, "ipv4_mapped", None) or parsed
        if not effective.is_global or parsed.is_multicast or parsed.is_unspecified or "%" in address:
            raise ValueError("notification destination must resolve only to public unicast addresses")
        if (parsed.version == 6 and (parsed.sixtofour is not None or parsed.teredo is not None
                or any(parsed in network for network in _TRANSLATION_RANGES))):
            raise ValueError("notification destination must not use translated or tunneled addresses")
    return addresses[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, 443, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def send_webhook(endpoint, payload, idempotency_key, *, bearer_token=None, expires_at=None, timeout_seconds=5):
    """Send once. Ambiguous writes and every non-2xx response need reconciliation."""
    host, path = endpoint_parts(endpoint)
    if type(payload) is not bytes or not 1 <= len(payload) <= 65536:
        raise ValueError("bounded encoded notification payload required")
    digest_ref(idempotency_key, "notification idempotency key")
    deadline = instant(expires_at) if expires_at is not None else None
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 15:
        raise ValueError("bounded notification transport timeout required")
    headers = {"Content-Type": "application/json", "Idempotency-Key": idempotency_key}
    validate_bearer_token(bearer_token)
    if bearer_token is not None:
        headers["Authorization"] = "Bearer " + bearer_token
    connection, sending = None, False
    try:
        connection = _PinnedHTTPSConnection(host, _public_address(host), timeout_seconds)
        connection.connect()
        if deadline is not None and now_utc() >= deadline:
            return {"status": "DEFINITELY_NOT_SENT", "http_status": None}
        sending = True
        connection.request("POST", path, body=payload, headers=headers)
        response = connection.getresponse()
        status = response.status
        return {"status": "TRANSPORT_ACCEPTED" if 200 <= status < 300 else "DELIVERY_OUTCOME_UNKNOWN",
                "http_status": status}
    except (OSError, ValueError, http.client.HTTPException):
        return {"status": "DELIVERY_OUTCOME_UNKNOWN" if sending else "DEFINITELY_NOT_SENT", "http_status": None}
    finally:
        if connection is not None:
            connection.close()
