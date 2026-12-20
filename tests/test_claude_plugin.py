"""Tests for the Claude Code plugin/marketplace pack and the pre-commit hook manifest."""

from __future__ import annotations

import json
import re
from pathlib import Path

from athena import __version__
from athena.mcp_config import build_claude_code_hook_config

_REPO_ROOT = Path(__file__).resolve().parents[1]
_PLUGIN_DIR = _REPO_ROOT / ".claude-plugin"


def _load(name: str) -> dict:
    return json.loads((_PLUGIN_DIR / name).read_text(encoding="utf-8"))


def test_plugin_manifest_is_valid_and_versioned_with_the_package():
    plugin = _load("plugin.json")
    assert plugin["name"] == "athena"
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]*", plugin["name"])
    assert plugin["version"] == __version__
    assert plugin["license"] == "Apache-2.0"
    assert plugin["description"].strip()


def test_plugin_mcp_server_is_zero_install_and_jailed_to_the_project():
    server = _load("plugin.json")["mcpServers"]["athena"]
    assert server["command"] == "uvx"
    assert server["args"] == ["athena-mcp"]
    # The `athena-mcp` entrypoint does not parse argv, so the workspace jail is passed
    # through the environment variable that athena.security enforces.
    assert server["env"] == {"ATHENA_ALLOWED_ROOTS": "${CLAUDE_PROJECT_DIR}"}


def test_plugin_hook_matches_the_init_mcp_pretooluse_recipe():
    # Single source of truth: the plugin must register exactly the hook that
    # `athena init-mcp claude-code --with-hook` generates (covered by test_claude_code_hook.py).
    assert _load("plugin.json")["hooks"] == build_claude_code_hook_config()["hooks"]


def test_plugin_skills_exist_with_frontmatter():
    for skill in ("athena", "athena-audit"):
        text = (_REPO_ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"---\n(.*?)\n---\n", text, flags=re.DOTALL)
        assert match is not None, f"skills/{skill}/SKILL.md is missing YAML frontmatter"
        assert re.search(rf"^name: {re.escape(skill)}$", match.group(1), flags=re.MULTILINE)
        assert re.search(r"^description: \S", match.group(1), flags=re.MULTILINE)

    audit = (_REPO_ROOT / "skills" / "athena-audit" / "SKILL.md").read_text(encoding="utf-8")
    for tool in ("detect_potential_breaking_changes", "predict_affected_tests", "athena check --staged"):
        assert tool in audit


def test_marketplace_lists_the_root_plugin():
    plugin = _load("plugin.json")
    market = _load("marketplace.json")
    assert market["name"] == "athena"
    assert market["owner"]["name"].strip()
    entries = {p["name"]: p for p in market["plugins"]}
    assert set(entries) == {"athena"}
    assert entries["athena"]["source"] == "./"
    assert entries["athena"]["version"] == plugin["version"]


def test_pre_commit_hooks_manifest_runs_staged_check():
    text = (_REPO_ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
    assert re.search(r"^- id: athena-check$", text, flags=re.MULTILINE)
    assert re.search(r"^\s+entry: athena check --staged$", text, flags=re.MULTILINE)
    assert re.search(r"^\s+language: python$", text, flags=re.MULTILINE)
    assert re.search(r"^\s+pass_filenames: false$", text, flags=re.MULTILINE)
