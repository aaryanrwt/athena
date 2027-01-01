"""Zero-LLM staged diff-bloat and scope-drift guard.

Addresses a top AI coding agent pain point reported by senior engineers:
unrequested multi-file refactors and oversized boilerplate diffs that create
review fatigue and hide subtle behavioral regressions.
"""

from __future__ import annotations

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


def _is_ignored_for_bloat(rel_path: str) -> bool:
    name = Path(rel_path.replace("\\", "/")).name
    return name in _IGNORED_LOCKFILES


def parse_numstat_output(output: str) -> dict[str, Any]:
    """Parse ``git diff --cached --numstat`` output into file and line totals."""
    files: list[str] = []
    added = 0
    deleted = 0
    for raw in output.splitlines():
        parts = raw.split("\t")
        if len(parts) < 3:
            continue
        add_s, del_s, rel = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if not rel or _is_ignored_for_bloat(rel):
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

    stats = parse_numstat_output(out)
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
