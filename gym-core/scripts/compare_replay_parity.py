"""Ordered field diff between repeated replays of the same pinned scenario.

A2 of the consolidation plan requires that a pinned reference case can be rerun and
compared without conflating wall-clock metadata with decision and accounting values.
This compares two or more saved replay payloads (for example three runs of
``gymctl astra-paper --lookback-days 120 --paper-cash 1000``) and reports the first
non-runtime differences in output order.

Usage:
    python -m scripts.compare_replay_parity run1.json run2.json [run3.json ...]
    python -m scripts.compare_replay_parity a.json b.json --ignore generated_at_utc

Payloads are labelled by file name in the report, so each argument needs a distinct
basename; a repeated or colliding name is refused as bad input rather than merged.

Exit codes: 0 identical apart from runtime metadata, 1 differences found, 2 bad input.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

# Wall-clock metadata that legitimately differs between invocations.
DEFAULT_RUNTIME_KEYS = ("generated_at_utc",)


def load_payload(path: Path) -> dict:
    """Read a replay payload, tolerating the UTF-16 Windows redirection writes and a UTF-8 BOM."""
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    body = json.loads(text)
    if not isinstance(body, dict):
        raise ValueError(f"{path} is not a JSON object")
    return body


def flatten(node, prefix=""):
    """Ordered leaf walk: dict insertion order is kept, list order is indexed."""
    rows = []
    if isinstance(node, dict):
        for key, value in node.items():
            rows.extend(flatten(value, f"{prefix}.{key}" if prefix else key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            rows.extend(flatten(value, f"{prefix}[{index}]"))
    else:
        rows.append((prefix, node))
    return rows


def compare(payloads, runtime_keys):
    """Compare every payload against the first, in output order, ignoring runtime keys."""
    names = list(payloads)
    leaves = {name: dict(flatten(payloads[name])) for name in names}
    reference = leaves[names[0]]
    differences = []
    for name in names[1:]:
        for field, value in reference.items():
            if any(_is_runtime(field, key) for key in runtime_keys):
                continue
            if leaves[name].get(field) != value:
                differences.append({"field": field, names[0]: value, name: leaves[name].get(field)})
        for field in leaves[name]:
            if field not in reference and not any(_is_runtime(field, key) for key in runtime_keys):
                differences.append({"field": field, names[0]: "<absent>", name: leaves[name][field]})
    return {"leaf_fields": len(reference), "differences": differences}


def _is_runtime(field: str, key: str) -> bool:
    """True when this leaf or any of its parent fields is declared runtime metadata."""
    return field == key or field.endswith(f".{key}")


def economic_digest(payload: dict, runtime_keys) -> str:
    """Digest of the payload with runtime metadata removed, to prove parity independently."""
    body = {key: value for key, value in payload.items() if key not in runtime_keys}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def colliding_payload_names(paths):
    """Map each basename to every argument that claims it, keeping only the collisions.

    Payloads are labelled by file name in the report, so two arguments that share a
    basename cannot be told apart. That has to fail before any comparison happens.
    """
    claimed = {}
    for path in paths:
        claimed.setdefault(path.name, []).append(path)
    return {name: holders for name, holders in claimed.items() if len(holders) > 1}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("payloads", nargs="+", type=Path, help="saved replay JSON files, in run order")
    parser.add_argument("--ignore", action="append", default=list(DEFAULT_RUNTIME_KEYS),
                        help="runtime-only key to exclude (repeatable)")
    args = parser.parse_args(argv)

    if len(args.payloads) < 2:
        print(json.dumps({"error": "at least two payloads are required"}), file=sys.stderr)
        return 2
    collisions = colliding_payload_names(args.payloads)
    if collisions:
        detail = "; ".join(f"{name!r} is claimed by {len(holders)} payloads: "
                           + ", ".join(str(path) for path in holders)
                           for name, holders in collisions.items())
        print(json.dumps({"error": "payload file names must be distinguishable between runs, but " + detail}),
              file=sys.stderr)
        return 2
    try:
        payloads = {path.name: load_payload(path) for path in args.payloads}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    runtime_keys = tuple(args.ignore)
    result = compare(payloads, runtime_keys)
    report = {
        "payload_sha256": {name: hashlib.sha256(args_path.read_bytes()).hexdigest()
                           for name, args_path in zip(payloads, args.payloads, strict=True)},
        "economic_sha256": {name: economic_digest(body, runtime_keys) for name, body in payloads.items()},
        "ignored_runtime_keys": list(runtime_keys),
        **result,
    }
    report["economic_identical"] = len(set(report["economic_sha256"].values())) == 1
    report["differences"] = report["differences"][:40]
    print(json.dumps(report, indent=2))
    return 0 if report["economic_identical"] and not result["differences"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
