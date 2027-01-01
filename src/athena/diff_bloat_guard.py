"""Zero-LLM staged diff-bloat and scope-drift guard.

Addresses a top AI coding agent pain point reported by senior engineers:
unrequested multi-file refactors and oversized boilerplate diffs that create
review fatigue and hide subtle behavioral regressions.
"""

from __future__ import annotations

import fnmatch
import re
import subprocess  # nosec B404
from pathlib import Path
from typing import Any

_IGNORED_LOCKFILES: frozenset[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "Cargo.lock",
        "go.sum",
        "composer.lock",
        "Gemfile.lock",
    }
)


def _is_ignored_for_bloat(rel_path: str, ignore_paths: Any = ()) -> bool:
    normalized = rel_path.replace("\\", "/")
    name = Path(normalized).name
    return name in _IGNORED_LOCKFILES or any(
        fnmatch.fnmatch(normalized, pattern) or fnmatch.fnmatch(name, pattern)
        for pattern in ignore_paths
    )


def parse_numstat_output(output: str, ignore_paths: Any = ()) -> dict[str, Any]:
    """Parse ``git diff --cached --numstat`` output into file and line totals."""
    files: list[str] = []
    added = 0
    deleted = 0
    for raw in output.splitlines():
        parts = raw.split("\t")
        if len(parts) < 3:
            continue
        add_s, del_s, rel = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if not rel or _is_ignored_for_bloat(rel, ignore_paths):
            continue
        # Binary files report '-' for added/deleted.
        if add_s == "-" or del_s == "-":
            files.append(rel)
            continue
        try:
            a = int(add_s)
            d = int(del_s)
        except ValueError:
            continue
        files.append(rel)
        added += a
        deleted += d
    return {
        "files_changed": len(files),
        "lines_added": added,
        "lines_deleted": deleted,
        "total_churn": added + deleted,
        "files": files,
    }


def scan_staged_diff_bloat(
    repo_root: Path,
    *,
    max_files: int = 12,
    max_lines: int = 400,
    ignore_paths: Any = (),
) -> dict[str, Any]:
    """Check staged diff size against review-friendly thresholds."""
    try:
        out = subprocess.check_output(  # nosec B603
            ["git", "-C", str(repo_root), "diff", "--cached", "--numstat", "--diff-filter=ACMR"],
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.SubprocessError, OSError):
        return {
            "bloated": False,
            "files_changed": 0,
            "lines_added": 0,
            "lines_deleted": 0,
            "total_churn": 0,
            "files": [],
            "reasons": [],
        }

    stats = parse_numstat_output(out, ignore_paths)
    reasons: list[str] = []
    if stats["files_changed"] > max_files:
        reasons.append(
            f"Staged diff touches {stats['files_changed']} files (threshold: {max_files}). "
            "Check for unrequested scope drift or split into smaller commits."
        )
    if stats["total_churn"] > max_lines:
        reasons.append(
            f"Staged diff churn is {stats['total_churn']} lines "
            f"(+{stats['lines_added']}/-{stats['lines_deleted']}, threshold: {max_lines}). "
            "Check for over-engineering or boilerplate bloat."
        )
    return {
        "bloated": bool(reasons),
        **stats,
        "reasons": reasons,
    }



def _fallback_guard_table(text: str) -> dict[str, Any]:
    match = re.search(r"(?ms)^\[tool\.athena\.guard\]\s*$(.*?)(?=^\[|\Z)", text)
    if not match:
        return {}
    table: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        item = re.match(r"\s*(max_files|max_lines|strict_bloat|ignore_paths)\s*=\s*(.+?)\s*(?:#.*)?$", line)
        if not item:
            continue
        key, raw = item.groups()
        try:
            if key in {"max_files", "max_lines"}:
                table[key] = int(raw)
            elif key == "strict_bloat":
                table[key] = {"true": True, "false": False}[raw.lower()]
            elif key == "ignore_paths":
                stripped = raw.strip()
                if stripped.startswith("[") and stripped.endswith("]"):
                    table[key] = re.findall(r"['\"]([^'\"]+)['\"]", stripped)
        except (ValueError, KeyError):
            continue
    return table


def load_guard_config(repo_root: Path) -> dict[str, Any]:
    """Load [tool.athena.guard] defaults; invalid/missing config uses defaults."""
    config: dict[str, Any] = {"max_files": 12, "max_lines": 400, "strict_bloat": False, "ignore_paths": []}
    path = Path(repo_root) / "pyproject.toml"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return config
    table: dict[str, Any] = {}
    try:
        import tomllib
    except ModuleNotFoundError:
        table = _fallback_guard_table(text)
    else:
        try:
            data = tomllib.loads(text)
            candidate = data.get("tool", {}).get("athena", {}).get("guard", {})
            if isinstance(candidate, dict):
                table = candidate
        except Exception:
            return config
    for key in ("max_files", "max_lines"):
        value = table.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
    if isinstance(table.get("strict_bloat"), bool):
        config["strict_bloat"] = table["strict_bloat"]
    patterns = table.get("ignore_paths")
    if isinstance(patterns, list):
        config["ignore_paths"] = [p for p in patterns if isinstance(p, str)]
    return config
