"""Tests for the Claude Code PreToolUse hook recipe and `init-mcp claude-code --with-hook`."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from athena.cli import main
from athena.mcp_config import (
    CLAUDE_CODE_PRETOOLUSE_HOOK_COMMAND,
    build_claude_code_config,
    build_claude_code_hook_config,
    render_claude_code_setup,
)

BASE_SRC = """def compute(x: int, y: int) -> int:
    return x + y
"""

BREAKING_SRC = """def compute(x: int, y: int, z: int) -> int:
    return x + y + z
"""

CLEAN_SRC = """def compute(x: int, y: int, z: int = 0) -> int:
    return x + y + z
"""


def _git(repo: Path, *args: str) -> None:
    res = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr


def _make_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init")
    _git(path, "config", "user.name", "Athena Test")
    _git(path, "config", "user.email", "test@example.com")
    (path / "lib.py").write_text(BASE_SRC, encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "initial")
    return path


def _run_pretooluse_hook(command: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Execute the exact PreToolUse hook script with the current Python interpreter and PATH."""
    parts = shlex.split(CLAUDE_CODE_PRETOOLUSE_HOOK_COMMAND)
    assert parts[0] == "python3" and parts[1] == "-c"
    payload = {
        "session_id": "test-session",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    if cwd is not None:
        payload["cwd"] = str(cwd)

    env = os.environ.copy()
    bin_dir = str(Path(sys.executable).parent)
    env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")

    return subprocess.run(
        [sys.executable, "-c", parts[2]],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_hook_config_structure_and_docs_snippet_stay_in_sync():
    cfg = build_claude_code_hook_config()
    entries = cfg["hooks"]["PreToolUse"]
    assert len(entries) == 1
    assert entries[0]["matcher"] == "Bash"
    assert entries[0]["hooks"][0]["type"] == "command"
    assert entries[0]["hooks"][0]["command"] == CLAUDE_CODE_PRETOOLUSE_HOOK_COMMAND

    docs_text = Path(__file__).resolve().parents[1] / "docs" / "integrations.md"
    content = docs_text.read_text(encoding="utf-8")
    match = re.search(
        r"## Claude Code `PreToolUse` hook.*?```json\s*(\{.*?\})\s*```",
        content,
        flags=re.DOTALL,
    )
    assert match is not None, "PreToolUse JSON snippet missing from docs/integrations.md"
    assert json.loads(match.group(1)) == cfg


def test_init_mcp_claude_code_with_hook_prints_mcp_and_hook_json(tmp_path, capsys):
    root = tmp_path / "workspace"
    assert main(["init-mcp", "claude-code", "--allowed-root", str(root), "--with-hook"]) == 0
    out = capsys.readouterr().out
    assert out == render_claude_code_setup(root, with_hook=True)
    assert ".claude/settings.json" in out
    assert '"PreToolUse"' in out
    assert '"athena-mcp"' in out

    # Extract both JSON objects from stdout and verify them cleanly.
    decoder = json.JSONDecoder()
    first_idx = out.index("{")
    mcp_obj, end_first = decoder.raw_decode(out, first_idx)
    second_idx = out.index("{", end_first)
    hook_obj, _ = decoder.raw_decode(out, second_idx)
    assert mcp_obj == build_claude_code_config(root)
    assert hook_obj == build_claude_code_hook_config()


def test_init_mcp_claude_code_with_hook_write_creates_both_files_safely(tmp_path, capsys):
    target = tmp_path / ".mcp.json"
    root = tmp_path / "repo"
    assert main([
        "init-mcp", "claude-code", "--with-hook",
        "--write", "--path", str(target), "--allowed-root", str(root),
    ]) == 0

    status = json.loads(capsys.readouterr().out)
    hook_file = tmp_path / ".claude" / "settings.json"
    assert status["status"] == "ok"
    assert status["client"] == "claude-code"
    assert Path(status["written_to"]) == target.resolve()
    assert Path(status["hook_written_to"]) == hook_file.resolve()
    assert json.loads(target.read_text(encoding="utf-8")) == build_claude_code_config(root)
    assert json.loads(hook_file.read_text(encoding="utf-8")) == build_claude_code_hook_config()

    # Refuses overwrite without --force and never partially overwrites.
    target.unlink()
    hook_file.write_text('{"existing": true}', encoding="utf-8")
    assert main([
        "init-mcp", "claude-code", "--with-hook",
        "--write", "--path", str(target), "--allowed-root", str(root),
    ]) == 1
    assert "FILE_EXISTS_OVERWRITE_DENIED" in capsys.readouterr().out
    assert not target.exists()
    assert json.loads(hook_file.read_text(encoding="utf-8")) == {"existing": True}

    # Succeeds with --force and explicit --hook-path.
    custom_hook = tmp_path / "custom" / "settings.json"
    assert main([
        "init-mcp", "claude-code", "--with-hook",
        "--write", "--path", str(target), "--hook-path", str(custom_hook),
        "--allowed-root", str(root), "--force",
    ]) == 0
    assert json.loads(custom_hook.read_text(encoding="utf-8")) == build_claude_code_hook_config()


@pytest.mark.parametrize("client", ["claude-desktop", "cursor", "vscode", "zed"])
def test_init_mcp_with_hook_rejects_non_claude_code_clients(client, capsys):
    assert main(["init-mcp", client, "--with-hook"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["error_code"] == "HOOK_UNSUPPORTED_CLIENT"


def test_init_mcp_hook_path_requires_write_and_blocks_git_dir(tmp_path, capsys):
    assert main(["init-mcp", "claude-code", "--hook-path", str(tmp_path / "settings.json")]) == 2
    assert "WRITE_REQUIRED" in capsys.readouterr().out

    target = tmp_path / ".mcp.json"
    git_hook = tmp_path / ".git" / "settings.json"
    assert main([
        "init-mcp", "claude-code", "--with-hook",
        "--write", "--path", str(target), "--hook-path", str(git_hook),
    ]) == 1
    assert "GIT_METADATA_WRITE_BLOCKED" in capsys.readouterr().out
    assert not target.exists()


@pytest.mark.parametrize(
    "cmd",
    [
        "git commit -m 'break api'",
        "git commit -a -m 'break api'",
        "git push origin main",
        "git -C . commit --amend --no-edit",
        "git add lib.py && git commit -m 'staged break'",
        "echo ready; git push",
    ],
)
def test_pretooluse_hook_blocks_git_commit_and_push_on_breaking_staged_changes(tmp_path, cmd):
    repo = _make_repo(tmp_path / "repo")
    (repo / "lib.py").write_text(BREAKING_SRC, encoding="utf-8")
    _git(repo, "add", "lib.py")

    res = _run_pretooluse_hook(cmd, cwd=repo)
    assert res.returncode == 2, f"Expected exit 2 for {cmd!r}, got {res.returncode} (stderr={res.stderr!r})"
    assert "lib.py" in res.stderr
    assert "potential breaking change" in res.stderr.lower()


@pytest.mark.parametrize(
    "cmd",
    [
        "git status",
        "git diff --staged",
        'git log --grep="commit"',
        'echo "git commit -m fake"',
        "pytest -k commit",
    ],
)
def test_pretooluse_hook_ignores_non_commit_or_push_commands(tmp_path, cmd):
    repo = _make_repo(tmp_path / "repo")
    (repo / "lib.py").write_text(BREAKING_SRC, encoding="utf-8")
    _git(repo, "add", "lib.py")

    res = _run_pretooluse_hook(cmd, cwd=repo)
    assert res.returncode == 0
    assert res.stderr == ""


def test_pretooluse_hook_allows_clean_staged_changes(tmp_path):
    repo = _make_repo(tmp_path / "repo")
    (repo / "lib.py").write_text(CLEAN_SRC, encoding="utf-8")
    _git(repo, "add", "lib.py")

    res = _run_pretooluse_hook("git commit -m 'compatible change'", cwd=repo)
    assert res.returncode == 0
    assert res.stderr == ""
