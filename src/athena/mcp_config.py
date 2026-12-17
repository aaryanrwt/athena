"""Ready-made MCP client configuration snippets for ``athena init-mcp``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from athena.security import AthenaValidationError, WINDOWS_RESERVED_NAMES, write_text_safely

CLIENTS = ("claude-desktop", "cursor", "vscode", "claude-code", "zed")

_SERVER_COMMAND = "athena"
_SERVER_ARGS = ["mcp"]
_CLAUDE_CODE_COMMAND = "uvx"
_CLAUDE_CODE_ARGS = ["athena-mcp"]

_CLAUDE_CODE_HOOK_SCRIPT = (
    'import json, re, subprocess, sys; '
    'd = json.load(sys.stdin); '
    'cmd = (d.get("tool_input") or {}).get("command") or ""; '
    r'm = re.search(r"(?:^|[;&|\n])\s*git(?:\s+(?:-[Cc]\s+\S+|-\S+))*\s+(?:commit|push)\b", cmd); '
    'r = subprocess.run(["athena", "check", "--staged"], cwd=d.get("cwd") or None, capture_output=True, text=True) if m else None; '
    'sys.stderr.write((r.stdout or "") + (r.stderr or "")) if r and r.returncode == 1 else None; '
    'sys.exit(2 if r and r.returncode == 1 else 0)'
)
CLAUDE_CODE_PRETOOLUSE_HOOK_COMMAND = f"python3 -c '{_CLAUDE_CODE_HOOK_SCRIPT}'"


def _claude_code_root(allowed_root: str | Path | None) -> str:
    """Return the workspace path embedded in the Claude Code preset."""
    if allowed_root is None or str(allowed_root).strip() == "":
        return str(Path.cwd())
    return str(Path(allowed_root).expanduser())


def _quote_cli_arg(value: str) -> str:
    """Quote one argument for the printed ``claude mcp add`` shell command."""
    if value and not any(ch.isspace() or ch in "\"'&|<>()" for ch in value):
        return value
    return '"' + value.replace('"', '\\"') + '"'


def _validate_output_path(target: str | Path, force: bool = False) -> Path:
    """Validate an explicit output file path before writing."""
    raw = str(target).strip()
    if not raw or "\x00" in raw:
        raise AthenaValidationError("INVALID_OUTPUT_PATH", "Target path is invalid.")
    path = Path(raw).expanduser()
    for part in path.parts:
        if part.lower() == ".git":
            raise AthenaValidationError("GIT_METADATA_WRITE_BLOCKED", f"Refusing to write inside Git metadata: {raw}")
        if Path(part).stem.upper() in WINDOWS_RESERVED_NAMES:
            raise AthenaValidationError("RESERVED_DEVICE_NAME_BLOCKED", f"Reserved device name in path: {raw}")
    resolved = path.resolve(strict=False)
    if resolved.is_dir():
        raise AthenaValidationError("INVALID_OUTPUT_PATH", f"Target is a directory, expected a file path: {resolved}")
    if resolved.exists() and not force:
        raise AthenaValidationError(
            "FILE_EXISTS_OVERWRITE_DENIED",
            f"Target file '{resolved}' already exists. Pass --force to overwrite it.",
        )
    return resolved


def build_claude_code_config(allowed_root: str | Path | None = None) -> dict[str, Any]:
    """Return the ``.mcp.json`` snippet for Claude Code (zero-install via uvx)."""
    root = _claude_code_root(allowed_root)
    return {
        "mcpServers": {
            "athena": {
                "command": _CLAUDE_CODE_COMMAND,
                "args": [*_CLAUDE_CODE_ARGS, "--allowed-root", root],
            }
        }
    }


def build_claude_code_hook_config() -> dict[str, Any]:
    """Return the ``.claude/settings.json`` PreToolUse hook snippet for Claude Code."""
    return {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash",
                    "hooks": [
                        {
                            "type": "command",
                            "command": CLAUDE_CODE_PRETOOLUSE_HOOK_COMMAND,
                        }
                    ],
                }
            ]
        }
    }


def render_claude_code_hook_config() -> str:
    """Return formatted JSON for the Claude Code PreToolUse hook."""
    return json.dumps(build_claude_code_hook_config(), indent=2) + "\n"


def build_claude_code_add_command(allowed_root: str | Path | None = None) -> str:
    """Return the equivalent ``claude mcp add`` command for Claude Code."""
    root = _claude_code_root(allowed_root)
    return (
        f"claude mcp add athena -- {_CLAUDE_CODE_COMMAND} "
        + " ".join([*_CLAUDE_CODE_ARGS, "--allowed-root", _quote_cli_arg(root)])
    )


def render_claude_code_setup(
    allowed_root: str | Path | None = None,
    with_hook: bool = False,
) -> str:
    """Return the Claude Code registration command, .mcp.json snippet, and optional hook."""
    root = _claude_code_root(allowed_root)
    snippet = json.dumps(build_claude_code_config(root), indent=2) + "\n"
    out = (
        "# Register Athena with Claude Code\n"
        f"{build_claude_code_add_command(root)}\n"
        "\n"
        "# Or add this to .mcp.json in your project root\n"
        f"{snippet}"
    )
    if with_hook:
        out += (
            "\n"
            "# Hard local guardrail: add this PreToolUse hook to .claude/settings.json\n"
            f"{render_claude_code_hook_config()}"
        )
    return out


def build_mcp_config(client: str, allowed_root: str | Path | None = None) -> dict[str, Any]:
    """Return the JSON-serializable MCP configuration for a supported client."""
    if client == "claude-code":
        return build_claude_code_config(allowed_root)
    if client == "zed":
        return {"context_servers": {"athena": {"command": "uvx", "args": ["athena-mcp", "--allowed-root", _claude_code_root(allowed_root)]}}}
    if client in ("claude-desktop", "cursor"):
        return {"mcpServers": {"athena": {"command": _SERVER_COMMAND, "args": list(_SERVER_ARGS)}}}
    if client == "vscode":
        return {
            "servers": {
                "athena": {"type": "stdio", "command": _SERVER_COMMAND, "args": list(_SERVER_ARGS)},
            }
        }
    raise AthenaValidationError("UNKNOWN_MCP_CLIENT", f"Unsupported client '{client}'. Choose one of: {', '.join(CLIENTS)}.")


def render_mcp_config(client: str, allowed_root: str | Path | None = None) -> str:
    return json.dumps(build_mcp_config(client, allowed_root), indent=2) + "\n"


def write_mcp_config(
    client: str,
    target: str | Path,
    force: bool = False,
    allowed_root: str | Path | None = None,
) -> Path:
    """Write the config to an explicit file path; never overwrites unless ``force`` is set."""
    resolved = _validate_output_path(target, force=force)
    write_text_safely(resolved, render_mcp_config(client, allowed_root), overwrite=force)
    return resolved


def write_claude_code_hook_config(target: str | Path, force: bool = False) -> Path:
    """Write the Claude Code PreToolUse hook config to an explicit file path."""
    resolved = _validate_output_path(target, force=force)
    write_text_safely(resolved, render_claude_code_hook_config(), overwrite=force)
    return resolved
