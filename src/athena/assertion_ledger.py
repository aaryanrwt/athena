"""Split-commit AST assertion ledger for catching gradual test weakening across commits.

Records per-test assertion counts and ``ast.Compare`` / ``unittest`` / ``raises``
signatures into a compact JSON ledger (default ``.athena/assertion_ledger.json``).
Checking HEAD against that ledger catches assertions weakened across multiple
separate commits or hidden behind subsequent refactors.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_LEDGER_REL = ".athena/assertion_ledger.json"

_IGNORED_DIRS: frozenset[str] = frozenset(
    {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build", ".athena"}
)


def _extract_file_test_stats(source: str) -> dict[str, dict[str, int]]:
    """Return ``{test_func_name: {asserts, comparisons, unittest_asserts, raises, skips, trivial_asserts}}``."""
    tree = ast.parse(source)
    out: dict[str, dict[str, int]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test"):
            continue
        stats = {
            "asserts": 0,
            "comparisons": 0,
            "unittest_asserts": 0,
            "raises": 0,
            "skips": 0,
            "trivial_asserts": 0,
        }
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assert):
                stats["asserts"] += 1
                if isinstance(sub.test, ast.Constant) and sub.test.value in (True, False):
                    stats["trivial_asserts"] += 1
                if any(isinstance(part, ast.Compare) for part in ast.walk(sub.test)):
                    stats["comparisons"] += 1
            elif isinstance(sub, ast.Call):
                fn = sub.func
                attr = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
                if attr in ("raises", "assertRaises", "assertRaisesRegex", "assertWarns"):
                    stats["raises"] += 1
                elif attr.startswith("assert") and len(attr) > 6 and attr[6].isupper():
                    stats["unittest_asserts"] += 1
                elif attr in ("skip", "skipIf", "skipUnless", "xfail"):
                    stats["skips"] += 1
        out[node.name] = stats
    return dict(sorted(out.items()))


def _discover_python_test_files(repo_root: Path) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if d not in _IGNORED_DIRS]
        for fname in filenames:
            low = fname.lower()
            if not low.endswith(".py") or low == "conftest.py":
                continue
            if low.startswith("test_") or low.endswith("_test.py"):
                full = Path(dirpath) / fname
                found.append(full.relative_to(repo_root).as_posix())
    return sorted(found)


def snapshot_test_assertions(repo_root: Path, test_paths: list[str] | None = None) -> dict[str, Any]:
    """Build a deterministic per-test assertion ledger snapshot for ``repo_root``."""
    rel_files = sorted(test_paths) if test_paths is not None else _discover_python_test_files(repo_root)
    files_map: dict[str, dict[str, dict[str, int]]] = {}
    for rel in rel_files:
        target = repo_root / rel
        if not target.is_file():
            continue
        try:
            src = target.read_text(encoding="utf-8", errors="replace")
            files_map[rel.replace("\\", "/")] = _extract_file_test_stats(src)
        except (OSError, SyntaxError):
            continue
    return {"schema_version": 1, "files": files_map}


def write_assertion_ledger(
    repo_root: Path,
    ledger_path: Path | None = None,
    test_paths: list[str] | None = None,
) -> Path:
    """Snapshot test assertions and persist the ledger JSON file."""
    target = ledger_path if ledger_path is not None else (repo_root / DEFAULT_LEDGER_REL)
    target.parent.mkdir(parents=True, exist_ok=True)
    snap = snapshot_test_assertions(repo_root, test_paths=test_paths)
    target.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def verify_against_assertion_ledger(
    repo_root: Path,
    ledger_path: Path | None = None,
) -> dict[str, Any]:
    """Compare current repo test assertions against a stored ledger (catches multi-commit weakening)."""
    target = ledger_path if ledger_path is not None else (repo_root / DEFAULT_LEDGER_REL)
    if not target.is_file():
        return {"status": "error", "ok": False, "violations": [f"Assertion ledger not found: {target}"]}
    baseline = json.loads(target.read_text(encoding="utf-8"))
    base_files: dict[str, dict[str, dict[str, int]]] = baseline.get("files") or {}
    current = snapshot_test_assertions(repo_root, test_paths=list(base_files.keys()))
    curr_files: dict[str, dict[str, dict[str, int]]] = current.get("files") or {}

    violations: list[dict[str, str]] = []
    for rel, base_tests in sorted(base_files.items()):
        if rel not in curr_files:
            violations.append({"file": rel, "test": "*", "reason": "test file deleted or unparseable since ledger baseline"})
            continue
        curr_tests = curr_files[rel]
        for tname, bstats in sorted(base_tests.items()):
            if tname not in curr_tests:
                violations.append({"file": rel, "test": tname, "reason": "test function removed since ledger baseline"})
                continue
            cstats = curr_tests[tname]
            for drop_key in ("asserts", "comparisons", "unittest_asserts", "raises"):
                if cstats[drop_key] < bstats[drop_key]:
                    violations.append({
                        "file": rel,
                        "test": tname,
                        "reason": f"{drop_key} dropped from {bstats[drop_key]} to {cstats[drop_key]}",
                    })
            for inc_key in ("skips", "trivial_asserts"):
                if cstats[inc_key] > bstats[inc_key]:
                    violations.append({
                        "file": rel,
                        "test": tname,
                        "reason": f"{inc_key} increased from {bstats[inc_key]} to {cstats[inc_key]}",
                    })
    return {
        "status": "ok",
        "ok": len(violations) == 0,
        "ledger_path": str(target),
        "files_checked": len(base_files),
        "violations_count": len(violations),
        "violations": violations,
    }
