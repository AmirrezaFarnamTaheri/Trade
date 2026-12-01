"""Read a content-pinned forecast and market archive for Reference V2."""

from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from re import fullmatch

from ...domain.forecasts.decision_frame import _check_sha256
from ...domain.model import parse_ts, strict_loads
from ...domain.target_portfolio import NormalizedTargetProblem, TargetAsset
from .reference_target_inputs import (
    ReferenceGrossForecast,
    ReferenceMarketReturn,
    ReferenceTargetInputs,
)


def _read_pinned(path, pin, maximum):
    _check_sha256(pin)
    if path.is_symlink() or not path.is_file():
        raise ValueError("target archive input must be an unsymlinked regular file")
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if not 1 <= len(raw) <= maximum:
        raise ValueError("target archive input exceeds its byte limit or is empty")
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f"target archive SHA-256 mismatch for {path.name}")
    return strict_loads(raw.decode("utf-8"), "target archive JSON")


def _object(value, required):
    if type(value) is not dict or set(value) != required:
        raise ValueError("invalid target archive object fields")
    return value


def _archive_rows(root, reference, schema):
    ref = _object(reference, {"file", "sha256"})
    name = ref["file"]
    if type(name) is not str or fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,126}\.json", name) is None:
        raise ValueError("target archive reference requires a local JSON basename")
    path = root / name
    if path.resolve().parent != root:
        raise ValueError("target archive reference escapes its manifest directory")
    archive = _object(_read_pinned(path, ref["sha256"], 32 * 1024 * 1024), {"schema", "rows"})
    if archive["schema"] != schema or type(archive["rows"]) is not list:
        raise ValueError("invalid target archive schema or rows")
    return archive["rows"]


def _timed_row(kind, row, *clock_fields):
    fields = set(kind.__dataclass_fields__)
    if kind is ReferenceGrossForecast and type(row) is dict and "valid_until" not in row:
        fields.remove("valid_until")
    row = _object(row, fields).copy()
    for name in clock_fields:
        row[name] = parse_ts(row[name])
    if row.get("valid_until") is not None:
        row["valid_until"] = parse_ts(row["valid_until"])
    return kind(**row)


def load_reference_target_inputs(manifest_path, manifest_sha256):
    """Verify exact bytes against the out-of-band pin before constructing replay inputs."""
    manifest_path = Path(manifest_path)
    root = manifest_path.parent.resolve()
    manifest = _object(_read_pinned(manifest_path, manifest_sha256, 64 * 1024),
                       {"schema", "policy", "history", "research", "market"})
    if manifest["schema"] != "REFERENCE_TARGET_MANIFEST_V1":
        raise ValueError("unsupported target manifest schema")
    research = _archive_rows(root, manifest["research"], "REFERENCE_TARGET_RESEARCH_V1")
    market = _archive_rows(root, manifest["market"], "REFERENCE_TARGET_MARKET_V1")
    try:
        policy = _object(manifest["policy"], NormalizedTargetProblem.__dataclass_fields__.keys()).copy()
        policy["assets"] = tuple(TargetAsset(**asset) for asset in policy["assets"])
        history = _object(manifest["history"], {"period_seconds", "horizon_periods", "history_periods", "scenario_count",
                                                "mean_block_length", "seed", "eigen_floor_ratio"}).copy()
        period_seconds = history.pop("period_seconds")
        if type(period_seconds) is not int or period_seconds <= 0:
            raise ValueError("target period must be a positive number of seconds")
        inputs = ReferenceTargetInputs(
            NormalizedTargetProblem(**policy),
            tuple(_timed_row(ReferenceGrossForecast, row, "effective_at", "available_at") for row in research),
            tuple(_timed_row(ReferenceMarketReturn, row, "period_end", "available_at") for row in market),
            timedelta(seconds=period_seconds), **history,
        )
    except (TypeError, OverflowError) as error:
        raise ValueError("invalid target archive field types or numeric bounds") from error
    return inputs, {"manifest_sha256": manifest_sha256, "research_sha256": manifest["research"]["sha256"],
                    "market_sha256": manifest["market"]["sha256"]}
