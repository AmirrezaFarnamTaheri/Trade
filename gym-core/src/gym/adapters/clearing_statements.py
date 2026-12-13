"""Bounded read-only transport for a separately configured signed clearing feed."""

from urllib.parse import urlsplit

import aiohttp

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import fields
from .wallex_account_read import ReadUncertain, parse_account_json

MAX_STATEMENT_BYTES = 128 * 1024


async def fetch_clearing_statement(session: aiohttp.ClientSession, endpoint: str, clearing_sha256: str):
    """Fetch only the signed evidence envelope; never execute or infer settlement."""
    digest_ref(clearing_sha256, "clearing origin")
    if type(endpoint) is not str or len(endpoint) > 2048 or any(ord(char) < 33 for char in endpoint):
        raise ValueError("a separately configured HTTPS statement endpoint is required")
    url = urlsplit(endpoint)
    if (url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None
            or "?" in endpoint or "#" in endpoint or "\\" in endpoint or session.trust_env):
        raise ValueError("a separately configured HTTPS endpoint without embedded credentials, query, fragment or ambient proxy is required")
    try:
        async with session.get(endpoint, params={"clearing_sha256": clearing_sha256},
                               timeout=aiohttp.ClientTimeout(total=12), allow_redirects=False, ssl=True) as response:
            if response.status != 200:
                raise ReadUncertain("clearing statement feed did not return HTTP 200")
            raw = bytearray()
            async for chunk in response.content.iter_chunked(16_384):
                if len(raw) + len(chunk) > MAX_STATEMENT_BYTES:
                    raise ReadUncertain("clearing statement exceeded response size limit")
                raw.extend(chunk)
    except (TimeoutError, aiohttp.ClientError):
        raise ReadUncertain("clearing statement feed could not be read") from None
    result = parse_account_json(raw)
    fields(result, "statement signature")
    return result
