"""Zero-LLM dependency addition & slopsquatting detector for staged diffs and PRs.

Flags newly added packages across ``pyproject.toml``, ``requirements*.txt``,
``package.json``, ``Cargo.toml`` and ``go.mod``, highlighting unpinned versions
so teams can verify AI-introduced dependencies before merge.
"""

from __future__ import annotations

import re
import subprocess  # nosec B404
from pathlib import Path
from typing import Any

_MANIFEST_BASENAMES: frozenset[str] = frozenset(
    {"pyproject.toml", "package.json", "cargo.toml", "go.mod"}
)

_REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]+\])?\s*(==|>=|<=|~=|!=|>|<)?\s*([^\s;#]+)?")
_JSON_DEP_RE = re.compile(r'^\s*"([@A-Za-z0-9][@A-Za-z0-9._/\-]*)"\s*:\s*"([^"]+)"')
_GOMOD_DEP_RE = re.compile(r"^\s*([a-z0-9][a-z0-9.\-/_]*\.[a-z]{2,}/[^\s]+)\s+(v[0-9][^\s]*)", re.IGNORECASE)
_TOML_DEP_RE = re.compile(r'^\s*"?([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]+\])?\s*([=><!~^]+)?\s*([^",\s]*)"?')
_IGNORE_JSON_KEYS: frozenset[str] = frozenset(
    {"name", "version", "description", "main", "module", "types", "license", "author", "type", "private", "packageManager", "scripts"}
)


def is_dependency_manifest(rel_path: str) -> bool:
    name = Path(rel_path.replace("\\", "/")).name.lower()
    if name in _MANIFEST_BASENAMES:
        return True
    return name.startswith("requirements") and name.endswith(".txt")


def _extract_added_deps_from_diff(file_path: str, diff_text: str) -> list[dict[str, Any]]:
    name = Path(file_path.replace("\\", "/")).name.lower()
    findings: list[dict[str, Any]] = []
    seen: set[str] = set()
    in_pkg_deps = False

    for raw_ln in diff_text.splitlines():
        if raw_ln.startswith(("+++", "---", "@@")):
            continue
        if name == "package.json":
            stripped = raw_ln[1:].strip() if raw_ln.startswith(("+", "-", " ")) else raw_ln.strip()
            if re.match(r'^"(?:dependencies|devDependencies|peerDependencies|optionalDependencies)"\s*:', stripped):
                in_pkg_deps = True
                continue
            if in_pkg_deps and stripped.startswith("}"):
                in_pkg_deps = False
                continue
        if not raw_ln.startswith("+"):
            continue
        line = raw_ln[1:]
        s = line.strip()
        if not s or s.startswith(("#", "//", "/*")):
            continue

        pkg = ""
        spec = ""
        pinned = True

        if name.startswith("requirements") and name.endswith(".txt"):
            if s.startswith("-"):
                continue
            m = _REQ_NAME_RE.match(s)
            if m:
                pkg = m.group(1)
                op = m.group(2) or ""
                ver = m.group(3) or ""
                spec = f"{op}{ver}"
                pinned = op == "==" and bool(ver)
        elif name == "package.json" and in_pkg_deps:
            m = _JSON_DEP_RE.match(s)
            if m and m.group(1) not in _IGNORE_JSON_KEYS:
                pkg = m.group(1)
                spec = m.group(2)
                pinned = not spec.startswith(("^", "~", "*", "latest", ">", "<"))
        elif name == "go.mod":
            m = _GOMOD_DEP_RE.match(s)
            if m:
                pkg = m.group(1)
                spec = m.group(2)
                pinned = True
        elif name == "cargo.toml":
            m = re.match(r'^([A-Za-z0-9_\-]+)\s*=\s*(?:"([^"]+)"|\{[^}]*version\s*=\s*"([^"]+)")', s)
            if m and m.group(1) not in {"name", "version", "edition", "license", "description", "authors", "repository"}:
                pkg = m.group(1)
                spec = m.group(2) or m.group(3) or ""
                pinned = bool(re.match(r"^=?\d+\.\d+\.\d+", spec))
        elif name == "pyproject.toml":
            if s.startswith(('"', "'")):
                m = _TOML_DEP_RE.match(s)
                if m and "." not in m.group(1)[:1] and len(m.group(1)) >= 2:
                    pkg = m.group(1)
                    spec = f"{m.group(2) or ''}{m.group(3) or ''}"
                    pinned = "==" in spec

        if pkg and pkg.lower() not in seen:
            seen.add(pkg.lower())
            findings.append({
                "file": file_path.replace("\\", "/"),
                "package": pkg,
                "spec": spec or "unpinned",
                "pinned": pinned,
                "reason": (
                    f"New dependency `{pkg}` ({spec or 'unpinned'}) added in `{file_path}`; "
                    "verify package authenticity before merge (slopsquatting guard)."
                ),
            })
    return findings


def scan_diff_for_new_dependencies(
    repo_root: Path,
    *,
    staged: bool = True,
    base_ref: str = "HEAD~1",
    target_ref: str = "HEAD",
) -> list[dict[str, Any]]:
    """Scan a Git diff (staged or ref range) for newly added dependencies."""
    cmd = ["git", "-C", str(repo_root), "diff", "-U3"]
    if staged:
        cmd.append("--cached")
    else:
        cmd.extend([base_ref, target_ref])
    try:
        diff_text = subprocess.check_output(cmd, text=True, encoding="utf-8", errors="replace")  # nosec B603
    except (subprocess.SubprocessError, OSError):
        return []

    findings: list[dict[str, Any]] = []
    cur_file = ""
    buf: list[str] = []

    def _flush() -> None:
        if cur_file and buf and is_dependency_manifest(cur_file):
            findings.extend(_extract_added_deps_from_diff(cur_file, "\n".join(buf)))

    for ln in diff_text.splitlines():
        if ln.startswith("diff --git "):
            _flush()
            buf = []
            parts = ln.split()
            cur_file = parts[3][2:] if len(parts) >= 4 and parts[3].startswith("b/") else ""
        else:
            buf.append(ln)
    _flush()
    return findings
