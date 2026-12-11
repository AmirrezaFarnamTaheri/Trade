"""Content-addressed SQLite pages in the existing atomic evidence journal.

Pages and manifests are ordinary immutable events. A state and every newly
referenced page share one SQLite transaction; no second database or file copy
can get ahead of authoritative account publication.
"""

import base64
import hashlib
from collections import OrderedDict
from collections.abc import Sequence

from ..domain.decision_contracts import digest_ref
from ..domain.strategy import digest

FAMILY = "PERSISTENT_PAPER_SNAPSHOT_PAGES_V1"
FORMAT = "SQLITE3_PAGESET_V1"
PAGE_BYTES = 4096
MAX_BYTES = 128 * 1024 * 1024


class BoundSnapshot(dict):
    """A stored reference plus its caller-owned, in-memory read transaction."""

    def __init__(self, artifact, registry):
        super().__init__(artifact)
        self.registry = registry


def bind_snapshot(registry, artifact):
    return BoundSnapshot(artifact, registry) if artifact.get("format") == FORMAT else artifact


def bind_state(registry, record):
    if record is not None and "financial_journal_snapshot" in record:
        record = {**record, "financial_journal_snapshot": bind_snapshot(registry, record["financial_journal_snapshot"])}
    return record


class JournalRecordSequence(Sequence):
    """Retain identifiers, loading at most four full reports/snapshots at once.

    Slices remain lazy. Strict lineage verification still visits every revision;
    it does not introduce a trusted mutable cache or skip prior transitions.
    """

    def __init__(self, registry, identities, *, cache=None):
        self.registry, self.identities = registry, identities
        self.cache = OrderedDict() if cache is None else cache

    def __len__(self):
        return len(self.identities)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return JournalRecordSequence(self.registry, self.identities[index], cache=self.cache)
        key = self.identities[index]
        if key not in self.cache:
            row = self.registry.event_query("SELECT id,body FROM {events} WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("canonical account revision disappeared during inspection")
            self.cache[key] = bind_state(self.registry, self.registry.read_record(*row))
            if len(self.cache) > 4:
                self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]


def _find(registry, kind, identity):
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.sha256')=? LIMIT 2", (FAMILY, kind, registry.store, identity)).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate content-addressed paper snapshot identity")
    return registry.read_record(*rows[0]) if rows else None


def _read(registry, key, kind):
    digest_ref(key, "paper snapshot record ID")
    row = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("referenced paper snapshot content is missing")
    record = registry.read_record(*row)
    if record.get("family") != FAMILY or record.get("record_type") != kind:
        raise ValueError("paper snapshot reference has the wrong family or record type")
    return record


def _page_bytes(page):
    if type(page.get("bytes")) is not int or not 1 <= page["bytes"] <= PAGE_BYTES:
        raise ValueError("invalid paper snapshot page size")
    encoded = page.get("base64")
    if type(encoded) is not str or len(encoded) > (PAGE_BYTES + 2) // 3 * 4:
        raise ValueError("invalid paper snapshot page encoding size")
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != page["bytes"] or hashlib.sha256(raw).hexdigest() != page.get("sha256"):
        raise ValueError("paper snapshot page identity mismatch")
    return raw


def _store_page(registry, raw):
    identity = hashlib.sha256(raw).hexdigest()
    record = _find(registry, "SNAPSHOT_PAGE", identity)
    if record is None:
        record = registry.append("RESEARCH_NOTES", None, {"family": FAMILY, "record_type": "SNAPSHOT_PAGE",
            "sha256": identity, "bytes": len(raw), "base64": base64.b64encode(raw).decode("ascii")})
    elif _page_bytes(record) != raw:
        raise ValueError("paper snapshot content identity collision")
    return {"id": record["id"], "sha256": identity, "bytes": len(raw)}


def store_snapshot(registry, artifact):
    if not registry.conn.in_transaction:
        raise ValueError("snapshot pages require the account publication transaction")
    if artifact["format"] == FORMAT:
        return bind_snapshot(registry, artifact)
    raw = base64.b64decode(artifact["base64"], validate=True)
    if (not 1 <= len(raw) <= MAX_BYTES or len(raw) != artifact["bytes"]
            or hashlib.sha256(raw).hexdigest() != artifact["sha256"]):
        raise ValueError("paper snapshot identity or size mismatch")
    record = _find(registry, "SNAPSHOT_MANIFEST", artifact["sha256"])
    if record is None:
        pages = [_store_page(registry, raw[offset:offset + PAGE_BYTES]) for offset in range(0, len(raw), PAGE_BYTES)]
        record = registry.append("RESEARCH_NOTES", None, {"family": FAMILY, "record_type": "SNAPSHOT_MANIFEST",
            "sha256": artifact["sha256"], "bytes": len(raw), "page_bytes": PAGE_BYTES,
            "pages": pages, "pages_sha256": digest(pages)})
    result = {key: value for key, value in artifact.items() if key not in ("base64", "format")}
    result.update(format=FORMAT, sqlite_format=artifact["format"], manifest_id=record["id"])
    result = bind_snapshot(registry, result)
    if snapshot_bytes(result) != raw:
        raise ValueError("stored paper snapshot differs from its exact captured bytes")
    return result


def snapshot_bytes(artifact):
    if not isinstance(artifact, BoundSnapshot):
        raise ValueError("paged paper snapshot requires its explicit source registry")
    registry = artifact.registry
    manifest = _read(registry, artifact["manifest_id"], "SNAPSHOT_MANIFEST")
    pages, size = manifest.get("pages"), manifest.get("bytes")
    if (type(size) is not int or not 1 <= size <= MAX_BYTES or size != artifact["bytes"]
            or manifest["sha256"] != artifact["sha256"] or manifest.get("page_bytes") != PAGE_BYTES
            or type(pages) is not list or len(pages) != (size + PAGE_BYTES - 1) // PAGE_BYTES
            or digest(pages) != manifest.get("pages_sha256")):
        raise ValueError("paper snapshot manifest identity or size mismatch")
    result = bytearray()
    for index, reference in enumerate(pages):
        if type(reference) is not dict or set(reference) != {"id", "sha256", "bytes"}:
            raise ValueError("invalid paper snapshot page reference")
        page = _read(registry, reference["id"], "SNAPSHOT_PAGE")
        expected_size = min(PAGE_BYTES, size - index * PAGE_BYTES)
        if page["sha256"] != reference["sha256"] or page["bytes"] != reference["bytes"] or page["bytes"] != expected_size:
            raise ValueError("paper snapshot page reference mismatch")
        result.extend(_page_bytes(page))
    if len(result) != size or hashlib.sha256(result).hexdigest() != artifact["sha256"]:
        raise ValueError("paper snapshot assembled identity mismatch")
    return bytes(result)
