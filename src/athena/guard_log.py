"""Decision-time audit logging for Athena guardrail triggers.

Writes compact append-only JSONL records to ``.athena/guard_decisions.jsonl``
(opt-out with ``ATHENA_DISABLE_GUARD_LOG=1``) so engineering teams can inspect
every block, review_required warning, and advisory during incident reviews.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from athena.security import redact_secrets

DEFAULT_GUARD_LOG_REL = ".athena/guard_decisions.jsonl"


def _is_disabled() -> bool:
    return os.environ.get("ATHENA_DISABLE_GUARD_LOG", "").strip().lower() in ("1", "true", "yes", "on")


def record_guard_decision(
    repo_root: Path,
    *,
    trigger: str,
    outcome: str,
    files: list[str] | None = None,
    reason: str = "",
    metadata: dict[str, Any] | None = None,
    log_path: Path | None = None,
) -> Path | None:
    """Append one redacted JSONL decision event; never raises on I/O failure."""
    if _is_disabled():
        return None
    target = log_path if log_path is not None else (repo_root / DEFAULT_GUARD_LOG_REL)
    entry: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trigger": str(trigger),
        "outcome": str(outcome),
        "files": sorted({str(f).replace("\\", "/") for f in (files or ()) if f})[:30],
        "reason": redact_secrets(str(reason))[:400],
    }
    if metadata:
        entry["metadata"] = metadata
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return target
    except OSError:
        return None


def read_guard_decisions(
    repo_root: Path,
    *,
    limit: int = 50,
    log_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Read the most recent ``limit`` guard decision entries from JSONL."""
    target = log_path if log_path is not None else (repo_root / DEFAULT_GUARD_LOG_REL)
    if not target.is_file():
        return []
    entries: list[dict[str, Any]] = []
    try:
        for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    entries.append(obj)
            except ValueError:
                continue
    except OSError:
        return []
    return entries[-max(1, limit):]
