"""Inventory direct Python SQLite seams without opening any application data."""

import ast
import hashlib
import json
from pathlib import Path


def inventory(root):
    rows = []
    for path in sorted((root / "gym-core/src/gym").rglob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)
        connects = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and node.func.attr == "connect"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "sqlite3"]
        if not connects:
            continue
        shared = sorted({alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                         and node.module and node.module.endswith("sqlite_migrations") for alias in node.names})
        rows.append({"path": str(path.relative_to(root)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                     "direct_connect_lines": connects, "shared_migration_primitives": shared,
                     "contains_readonly_uri": "mode=ro" in source, "mentions_user_version": "user_version" in source,
                     "contains_executescript_call": ".executescript(" in source})
    return {"schema": "python-sqlite-seams/1", "module_count": len(rows),
            "direct_connection_sites": sum(len(row["direct_connect_lines"]) for row in rows),
            "scope": "Static direct sqlite3.connect sites; role/authority requires semantic review", "modules": rows}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[5]
    output = Path(__file__).with_name("sqlite-inventory.json")
    output.write_text(json.dumps(inventory(root), indent=2) + "\n")
