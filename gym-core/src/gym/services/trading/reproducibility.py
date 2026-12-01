"""Reproducibility manifests for unprivileged portfolio calculations."""

import ast
import json
import sys
from collections.abc import Mapping
from hashlib import file_digest, sha256
from importlib.util import find_spec, resolve_name
from pathlib import Path


def _file_hash(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _installed_kernel_binary() -> Path | None:
    spec = find_spec("exec_kernel")
    if spec is None or not spec.origin:
        return None
    origin = Path(spec.origin)
    if origin.suffix in {".pyd", ".so"}:
        return origin
    modules = [path for path in origin.parent.glob("exec_kernel*") if path.suffix in {".pyd", ".so"}]
    return modules[0] if len(modules) == 1 else None


def _imports(source: bytes, package: str):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and (node.level or node.module):
            module = resolve_name("." * node.level + (node.module or ""), package)
            yield module
            yield from (f"{module}.{alias.name}" for alias in node.names if alias.name != "*")


def _source_closure(package_root: Path, entries: tuple[str, ...]) -> dict[str, str]:
    files: dict[str, str] = {}
    pending = list(entries)
    visited: set[str] = set()
    while pending:
        module = pending.pop()
        if module in visited or module.split(".")[0] != package_root.name:
            continue
        visited.add(module)
        parent, _, _ = module.rpartition(".")
        if parent:
            pending.append(parent)
        relative = Path(*module.split(".")[1:])
        module_path = package_root / relative
        package_file = module_path / "__init__.py"
        source_file = package_file if package_file.is_file() else module_path.with_suffix(".py")
        if not source_file.is_file():
            if module in entries:
                raise ValueError(f"reproducibility entry is not a local module: {module}")
            continue
        source = source_file.read_bytes().replace(b"\r\n", b"\n")
        files[source_file.relative_to(package_root).as_posix()] = sha256(source).hexdigest()
        pending.extend(_imports(source, module if source_file == package_file else parent))
    return dict(sorted(files.items()))


def compute_reproducibility_manifest(
    package_root: Path,
    entries: tuple[str, ...],
    *,
    lockfile: Path | None = None,
    python_binary: Path | None = None,
    kernel_binary: Path | None = None,
    artifact_receipts: Mapping[str, str] | None = None,
) -> dict:
    """Bind static transitive source and supplied evidence to a canonical manifest."""
    if not entries:
        raise ValueError("at least one reproducibility entry is required")
    body = {
        "schema": "portfolio-reproducibility/1",
        "entry_modules": sorted(set(entries)),
        "source_sha256": _source_closure(package_root, entries),
        "uv_lock_sha256": _file_hash(lockfile),
        "python_binary_sha256": _file_hash(python_binary or Path(getattr(sys, "_base_executable", sys.executable))),
        "python_version": sys.version.split()[0],
        "kernel_binary_sha256": _file_hash(kernel_binary if kernel_binary is not None else _installed_kernel_binary()),
        "artifact_receipts": dict(artifact_receipts or {}),
    }
    raw = json.dumps(body, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {**body, "manifest_sha256": sha256(raw).hexdigest()}
