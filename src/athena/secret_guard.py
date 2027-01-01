"""Zero-LLM staged secret, .env, local-settings leak & destructive command guard.

Catches three high-impact AI coding agent failure modes locally:
1. Staged sensitive files (``.env``, ``*.pem``, ``*.key``, ``.claude/settings.local.json``)
2. Secret tokens in added diff lines (API keys, cloud tokens, private key headers)
3. Destructive shell commands (``rm -rf``, ``git reset --hard``, ``git push --force``, ``curl | sh``)
"""

from __future__ import annotations

import re
import subprocess  # nosec B404
from pathlib import Path
from typing import Any

_SENSITIVE_FILE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:^|/)\.env(?:\.[^/]+)?$", re.IGNORECASE),
    re.compile(r"(?:^|/)\.claude/settings\.local\.json$", re.IGNORECASE),
    re.compile(r"\.(?:pem|key|p12|pfx|keystore)$", re.IGNORECASE),
    re.compile(r"(?:^|/)id_(?:rsa|ed25519|ecdsa|dsa)$", re.IGNORECASE),
    re.compile(r"(?:^|/)\.npmrc$", re.IGNORECASE),
    re.compile(r"(?:^|/)\.pypirc$", re.IGNORECASE),
)

_SAFE_ENV_EXAMPLES: frozenset[str] = frozenset(
    {".env.example", ".env.sample", ".env.template", ".env.dist"}
)

_SECRET_LINE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("nvidia_key", re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
    ("pypi_token", re.compile(r"\bpypi-[A-Za-z0-9_\-]{20,}\b")),
)

_DESTRUCTIVE_CMD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("rm_rf_root_or_home", re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(?:/|~|\$HOME|\*|\.\.)(?:\s|$)")),
    ("git_reset_hard", re.compile(r"\bgit\s+reset\s+--hard\b")),
    ("git_push_force", re.compile(r"\bgit\s+push\b[^\n]*(?:--force(?:-with-lease)?|\s-f)(?:\s|$)")),
    ("git_clean_fd", re.compile(r"\bgit\s+clean\s+-[a-zA-Z]*f[a-zA-Z]*d\b")),
    ("curl_pipe_sh", re.compile(r"\b(?:curl|wget)\b[^\n]*\|\s*(?:ba|z)?sh\b")),
    ("sql_drop", re.compile(r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b", re.IGNORECASE)),
)


def is_sensitive_staged_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    name = Path(norm).name.lower()
    if name in _SAFE_ENV_EXAMPLES:
        return False
    return any(pat.search(norm) for pat in _SENSITIVE_FILE_PATTERNS)


def scan_command_for_destructive_ops(command: str) -> list[dict[str, str]]:
    """Return list of destructive-command hits (empty if safe)."""
    hits: list[dict[str, str]] = []
    cmd = str(command or "")
    for rule, pat in _DESTRUCTIVE_CMD_PATTERNS:
        if pat.search(cmd):
            hits.append({"rule": rule, "reason": f"Blocked destructive command matching rule `{rule}`."})
    return hits


def scan_staged_secrets(repo_root: Path) -> list[dict[str, str]]:
    """Scan staged files and added diff lines for sensitive files and secret tokens."""
    findings: list[dict[str, str]] = []
    try:
        names_out = subprocess.check_output(  # nosec B603
            ["git", "-C", str(repo_root), "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.SubprocessError, OSError):
        return findings

    for raw in names_out.splitlines():
        rel = raw.strip().replace("\\", "/")
        if rel and is_sensitive_staged_path(rel):
            findings.append({
                "file": rel,
                "kind": "sensitive_file",
                "reason": f"Sensitive file `{rel}` is staged for commit (unstage or add to .gitignore).",
            })

    try:
        diff_out = subprocess.check_output(  # nosec B603
            ["git", "-C", str(repo_root), "diff", "--cached", "-U0"],
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.SubprocessError, OSError):
        return findings

    cur_file = ""
    for ln in diff_out.splitlines():
        if ln.startswith("diff --git "):
            parts = ln.split()
            cur_file = parts[3][2:] if len(parts) >= 4 and parts[3].startswith("b/") else ""
            continue
        if ln.startswith("+++") or not ln.startswith("+"):
            continue
        added = ln[1:]
        for kind, pat in _SECRET_LINE_PATTERNS:
            if pat.search(added):
                findings.append({
                    "file": cur_file or "<unknown>",
                    "kind": kind,
                    "reason": f"Potential secret (`{kind}`) detected in staged diff for `{cur_file or '<unknown>'}`.",
                })
                break
    return findings
