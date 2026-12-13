"""Read-only signed evidence transport must not confer admission or mutate journals."""

import asyncio
import json
from contextlib import asynccontextmanager

import pytest

from gym.adapters.clearing_statements import fetch_clearing_statement
from gym.adapters.wallex_account_read import ReadUncertain
from gym.services.paper_clearing import read_reconciliation_candidate
from tests.test_persistent_paper_clearing import apply, closure, read
from tests.test_persistent_paper_clearing import group as _clearing_group
from tests.test_wallex_account_read import Response

# Register the shared parametrized fixture without shadowing an imported name.
group = _clearing_group

ENDPOINT = "https://clearing.example/statements"


class Session:
    trust_env = False

    def __init__(self, data, status=200):
        self.data, self.status, self.paths = data, status, []

    @asynccontextmanager
    async def get(self, url, **kwargs):
        self.paths.append((url, kwargs))
        yield Response(self.status, self.data)


def test_fetch_uses_only_configured_https_get_and_bounded_json():
    body = {"statement": {}, "signature": "signature"}
    session = Session(json.dumps(body).encode())
    assert asyncio.run(fetch_clearing_statement(session, ENDPOINT, "a" * 64)) == body
    url, options = session.paths[0]
    assert url == ENDPOINT and options["params"] == {"clearing_sha256": "a" * 64}
    assert options["allow_redirects"] is False and options["ssl"] is True
    assert options["timeout"].total == 12


@pytest.mark.parametrize("url", ["http://example.test/statement", "https://user:pass@example.test/x",
                                 "https://example.test/x?token=secret", "https://example.test/x#fragment"])
def test_transport_rejects_untrusted_endpoint_shapes_without_request(url):
    session = Session(b"{}")
    with pytest.raises(ValueError, match="HTTPS"):
        asyncio.run(fetch_clearing_statement(session, url, "a" * 64))
    assert session.paths == []


@pytest.mark.parametrize("status,raw", [(302, b"{}"), (404, b"{}"), (200, b"x" * (128 * 1024 + 1)),
                                        (200, b'{"statement":{},"statement":{},"signature":"x"}'),
                                        (200, b'{"statement":{},"signature":"x","secret":"x"}')])
def test_transport_rejects_redirects_errors_oversize_and_ambiguous_evidence(status, raw):
    with pytest.raises((ReadUncertain, ValueError)):
        asyncio.run(fetch_clearing_statement(Session(raw, status), ENDPOINT, "a" * 64))


def test_read_candidate_verifies_signature_and_preserves_receipt_head(group):
    pending = apply(group)
    close = closure(group, pending, "SETTLED")
    request = {"schema": pending["schema"], "operation": "READ", "owner_id": "owner", "mandate_id": "mandate", "clearing_id": "cycle"}
    roots = group[0]
    raw = json.dumps({name: close[name] for name in ("statement", "signature")}).encode()
    result = asyncio.run(read_reconciliation_candidate(roots[0], request, session=Session(raw), endpoint=ENDPOINT,
                                                       peer_roots=roots[1:]))
    assert result["read_only"] and not result["funded_authority"] and not result["external_settlement_verified"]
    assert result["reconciliation"]["statement_matches"]
    assert result["expected_group_head"] == pending["receipt_sha256"] and read(group) == pending
    bad = json.dumps({"statement": close["statement"], "signature": "0" * 128}).encode()
    with pytest.raises(ValueError, match="signature"):
        asyncio.run(read_reconciliation_candidate(roots[0], request, session=Session(bad), endpoint=ENDPOINT,
                                                  peer_roots=roots[1:]))
    assert read(group) == pending
    final = apply(group, result["packet"])
    assert final["status"] == "SETTLED"
    with pytest.raises(ValueError, match="external.*head"):
        asyncio.run(read_reconciliation_candidate(roots[0], request, session=Session(raw), endpoint=ENDPOINT,
                                                  peer_roots=roots[1:], expected_group_head=result["expected_group_head"]))
