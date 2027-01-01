"""Athena CLI & MCP Server Entrypoint."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

from athena import __version__
from athena.ai_providers import SUPPORTED_AI_PROVIDERS, discover_ai_providers
from athena.evidence_store import DEFAULT_EVIDENCE_STORE
from athena.gates import check_staged, semver_check
from athena.html_report import render_html_report
from athena.mcp_server import (
    VALID_TOOLSETS,
    VALID_TRANSPORTS,
    add_mcp_server_arguments,
    analyze_git_history,
    detect_potential_breaking_changes,
    generate_release_notes,
    get_rust_acceleration_status,
    inspect_repository,
    mcp_app,
    run_mcp_server,
    run_mcp_stdio_server,
)
from athena.mcp_config import (
    CLIENTS,
    _validate_output_path,
    render_claude_code_setup,
    render_mcp_config,
    write_claude_code_hook_config,
    write_mcp_config,
)
from athena.remediation import generate_fix_plan
from athena.sarif import breaking_report_to_sarif, guard_findings_to_sarif
from athena.security import (
    AthenaValidationError,
    validate_repo_path,
    validate_safe_output_path,
    write_text_safely,
)
from athena.symbol_cache import configure_cache
from athena.token_ledger import get_ledger_status, read_gain_report, reset_gain_ledger
from athena.treesitter_parser import get_treesitter_status
from athena.tui import run_interactive_ui
from athena.verify_fix import detect_available_toolchains, run_closed_loop_repair, verify_fix_state


def _print_error(code: str, message: str, *, exit_code: int = 2) -> int:
    print(json.dumps({"status": "error", "error_code": code, "error_message": message}, indent=2))
    return exit_code


def _hard_breaks(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in findings if f.get("break_category", "hard_call_break") == "hard_call_break"]


def _markdown_code_cell(value: str) -> str:
    """Keep repository names and paths literal in a single GitHub Markdown cell."""
    text = " ".join(value.splitlines()).replace("|", r"\|")
    fence = "`"
    while fence in text:
        fence += "`"
    if text.startswith("`") or text.endswith("`"):
        text = f" {text} "
    return f"{fence}{text}{fence}"


def _affected_tests_markdown(result: dict[str, Any]) -> str:
    if not result["selected_tests"]:
        return "No affected tests on this page." if result["selected_count"] else "No affected tests found."

    rows = ["| Rank | Test File | Score | Reasons |", "| ---: | --- | ---: | --- |"]
    for rank, item in enumerate(result["selected_tests"], start=result["offset"] + 1):
        path = _markdown_code_cell(item["test_file"])
        reason = item["reason"].replace("_", " ").capitalize()
        matches = [*item.get("matched_modules", []), *item.get("matched_symbols", [])]
        if matches:
            reason += ": " + ", ".join(_markdown_code_cell(name) for name in dict.fromkeys(matches))
        rows.append(f"| {rank} | {path} | {item['relevance_score']:.2f} | {reason} |")
    return "\n".join(rows)


def _run_doctor(repo_path: str, cache_dir: str | None) -> dict[str, object]:
    """Collect real runtime diagnostics for Python, Git, MCP SDK, Rust kernels, and repo state."""
    git_version = ""
    git_ok = False
    try:
        proc = subprocess.run(["git", "--version"], capture_output=True, text=True, check=False, timeout=5)
        if proc.returncode == 0:
            git_ok = True
            git_version = proc.stdout.strip()
    except OSError:
        git_ok = False

    try:
        mcp_sdk_version = importlib_metadata.version("mcp")
    except importlib_metadata.PackageNotFoundError:
        mcp_sdk_version = "builtin-jsonrpc"

    rust_status = get_rust_acceleration_status()
    ts_status = get_treesitter_status()
    ledger_status = get_ledger_status()
    ev_dir = DEFAULT_EVIDENCE_STORE._storage_dir()
    ev_dir_writable = False
    if ev_dir is not None:
        try:
            ev_dir.mkdir(parents=True, exist_ok=True)
            ev_dir_writable = os.access(ev_dir, os.W_OK)
        except OSError:
            ev_dir_writable = False

    repo_diag = inspect_repository(repo_path=repo_path, max_recent_commits=1)
    graph_file_exists = False
    detected_root: Path | None = None
    if repo_diag.get("is_valid_git_repo") and repo_diag.get("repo_root"):
        detected_root = Path(str(repo_diag["repo_root"]))
        graph_file_exists = (detected_root / ".athena" / "graph.json").is_file()

    python_supported = sys.version_info >= (3, 9)
    runtime_ok = python_supported and git_ok and repo_diag.get("is_valid_git_repo")
    return {
        "status": "ok" if runtime_ok else "error",
        "athena_version": __version__,
        "python": {
            "version": platform.python_version(),
            "executable": sys.executable,
            "supported": python_supported,
        },
        "git": {
            "available": git_ok,
            "version": git_version or "unavailable",
        },
        "mcp": {
            "sdk_version": mcp_sdk_version,
            "available": True,
            "minimum_python": "3.9",
            "registered_tools": len(getattr(mcp_app, "_athena_registered_tools", ())),
            "valid_toolsets": list(VALID_TOOLSETS),
            "transports": list(VALID_TRANSPORTS),
        },
        "rust_acceleration": rust_status,
        "treesitter": ts_status,
        "token_ledger": ledger_status,
        "ai_providers": [p.model_dump(mode="json") for p in discover_ai_providers()],
        "toolchains": detect_available_toolchains(detected_root),
        "evidence_store": {
            "directory": str(ev_dir) if ev_dir is not None else None,
            "writable": ev_dir_writable,
            "retained_count": len(DEFAULT_EVIDENCE_STORE.list_retained()),
        },
        "symbol_cache": {
            "cache_dir": cache_dir,
            "enabled": bool(cache_dir),
        },
        "repository": {
            "input_path": repo_path,
            "is_valid_git_repo": bool(repo_diag.get("is_valid_git_repo")),
            "branch": repo_diag.get("current_branch"),
            "graph_index_present": graph_file_exists,
        },
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass

    parser = argparse.ArgumentParser(
        prog="athena",
        description=f"Athena v{__version__}: Local-First Multi-Language Git & AST Release-Readiness and Change-Intelligence Engine",
    )
    parser.add_argument("--version", action="version", version=f"athena {__version__}")
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="Opt-in directory for the incremental parsed-symbol cache (or set ATHENA_CACHE_DIR)",
    )
    sub = parser.add_subparsers(dest="command")

    # mcp server command (default if no subcommand or 'mcp')
    p_mcp = sub.add_parser("mcp", help="Run the Athena MCP server (stdio or local streamable-http)")
    add_mcp_server_arguments(p_mcp)

    # interactive terminal UI command
    p_ui = sub.add_parser("ui", help="Launch the interactive Athena Studio Terminal UI")
    p_ui.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")

    # inspect command
    p_inspect = sub.add_parser("inspect", help="Inspect a local Git repository (read-only)")
    p_inspect.add_argument("repo_path", help="Path to local Git repository")
    p_inspect.add_argument("--max-commits", type=int, default=10, help="Maximum recent commits to return")

    from athena.ollama_engine import DEFAULT_ENABLE_LLM, DEFAULT_OLLAMA_MODEL

    # analyze command
    p_analyze = sub.add_parser("analyze", help="Analyze Git history and code diffs between two revisions")
    p_analyze.add_argument("repo_path", help="Path to local Git repository")
    p_analyze.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_analyze.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_analyze.add_argument("--max-commits", type=int, default=100, help="Maximum commits to inspect (1..500)")
    p_analyze.add_argument("--detail", choices=["complete", "summary"], default="complete", help="Response detail level (summary retains ev_<sha256> on disk for athena view)")
    p_analyze.add_argument("--llm", action="store_true", help="Enable optional local Ollama LLM enhancement")
    p_analyze.add_argument("--no-llm", action="store_true", help="Force deterministic AST/diff mode (default)")
    p_analyze.add_argument("--model", default=DEFAULT_OLLAMA_MODEL, help="Local Ollama model tag (any installed model)")

    # breaking-changes command
    p_brk = sub.add_parser("breaking-changes", help="Detect potential breaking changes requiring human review")
    p_brk.add_argument("repo_path", help="Path to local Git repository")
    p_brk.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_brk.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_brk.add_argument("--include-low-confidence", action="store_true", help="Include low-confidence findings")
    p_brk.add_argument("--hard-only", action="store_true", help="Show only hard call-site breaks (hide behavioral/decorator advisories)")
    p_brk.add_argument("--detail", choices=["complete", "summary"], default="complete", help="Response detail level (summary retains ev_<sha256> on disk for athena view)")
    p_brk.add_argument("--llm", action="store_true", help="Enable optional local Ollama LLM enhancement")
    p_brk.add_argument("--no-llm", action="store_true", help="Force deterministic AST/diff mode (default)")
    p_brk.add_argument("--model", default=DEFAULT_OLLAMA_MODEL, help="Local Ollama model tag (any installed model)")

    # release-notes command
    p_rel = sub.add_parser("release-notes", help="Generate structured, evidence-backed release notes")
    p_rel.add_argument("repo_path", help="Path to local Git repository")
    p_rel.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_rel.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_rel.add_argument("--version", default="Unreleased", help="Release version label")
    p_rel.add_argument(
        "--audience",
        default="developers",
        choices=["end_users", "developers", "maintainers", "clients"],
        help="Target audience for release notes",
    )
    p_rel.add_argument("--output", default=None, help="Optional relative file path to save Markdown release notes")
    p_rel.add_argument("--overwrite", action="store_true", help="Allow overwriting existing output file")
    p_rel.add_argument("--markdown-only", action="store_true", help="Print only rendered Markdown instead of JSON")
    p_rel.add_argument("--llm", action="store_true", help="Enable optional local Ollama LLM enhancement")
    p_rel.add_argument("--no-llm", action="store_true", help="Force deterministic AST/diff mode (default)")
    p_rel.add_argument("--model", default=DEFAULT_OLLAMA_MODEL, help="Local Ollama model tag (any installed model)")

    p_brk.add_argument(
        "--format",
        choices=["json", "sarif"],
        default="json",
        help="Output format: json (default) or sarif (SARIF 2.1.0 for code scanning)",
    )

    # init-mcp command
    p_init = sub.add_parser("init-mcp", help="Print or write ready MCP client configuration JSON")
    p_init.add_argument("client", choices=list(CLIENTS), help="Target MCP client")
    p_init.add_argument(
        "--allowed-root",
        default=None,
        help="Workspace root embedded in the claude-code preset (default: current directory)",
    )
    p_init.add_argument("--write", action="store_true", help="Write the config to --path instead of printing it")
    p_init.add_argument("--path", default=None, help="Explicit target file path (required with --write)")
    p_init.add_argument("--force", action="store_true", help="Allow overwriting an existing --path file")
    p_init.add_argument(
        "--with-hook",
        action="store_true",
        help="Include a Claude Code PreToolUse hook (.claude/settings.json) that gates git commit/push with athena check --staged",
    )
    p_init.add_argument(
        "--hook-path",
        default=None,
        help="Explicit target path for the PreToolUse hook JSON when using --write --with-hook (default: <path-dir>/.claude/settings.json)",
    )

    # check command (pre-commit)
    p_chk = sub.add_parser("check", help="Deterministic breaking-change gate for pre-commit")
    p_chk.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_chk.add_argument("--staged", action="store_true", help="Analyze staged (index) changes against HEAD")
    p_chk.add_argument("--hard-only", action="store_true", help="Report and gate only hard call-site breaks")
    p_chk.add_argument(
        "--allow-breaking",
        action="store_true",
        help="Audit-only mode: print breaking changes but exit 0 (override for intentional breaking changes)",
    )

    # guard command (1-command staged safety gate: breaks + deps + secrets + snapshots + ledger + destructive cmds)
    p_grd = sub.add_parser("guard", help="Unified staged guardrail: breaking changes, secrets, new deps, snapshots, ledger & destructive commands")
    p_grd.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_grd.add_argument("--hard-only", action="store_true", help="Gate only on hard call-site breaks")
    p_grd.add_argument("--allow-breaking", action="store_true", help="Warn and exit 0 instead of failing")
    p_grd.add_argument("--command", dest="shell_command", default=None, help="Check a shell command for destructive operations (for PreToolUse hooks)")
    p_grd.add_argument("--max-files", type=int, default=None, help="Max staged files before diff-bloat warning (default: 12)")
    p_grd.add_argument("--max-lines", type=int, default=None, help="Max staged line churn before diff-bloat warning (default: 400)")
    p_grd.add_argument("--strict-bloat", action=argparse.BooleanOptionalAction, default=None, help="Exit 1 on diff-bloat warnings")
    p_grd.add_argument("--format", choices=["text", "sarif"], default="text", help="Output format: text (default) or sarif")
    p_grd.add_argument("--sarif-out", default=None, help="Write SARIF to this path instead of stdout")
    p_brk.add_argument("--sarif-out", default=None, help="Write SARIF to this path instead of stdout")

    # ledger command (split-commit assertion ledger)
    p_led = sub.add_parser("ledger", help="Manage split-commit AST assertion ledger (.athena/assertion_ledger.json)")
    p_led.add_argument("action", choices=["snapshot", "check"], help="Record baseline snapshot or verify HEAD against ledger")
    p_led.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_led.add_argument("--path", default=None, help="Optional custom ledger JSON path")

    # report command
    p_rep = sub.add_parser("report", help="Render a static breaking-change report")
    p_rep.add_argument("repo_path", help="Path to local Git repository")
    p_rep.add_argument("--html", action="store_true", help="Render a single-file static HTML report")
    p_rep.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_rep.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_rep.add_argument("--include-low-confidence", action="store_true", help="Include low-confidence findings")
    p_rep.add_argument("--hard-only", action="store_true", help="Include only hard call-site breaks (hide advisories)")
    p_rep.add_argument("--output", default=None, help="Relative file path inside the repository to write (default: stdout)")
    p_rep.add_argument("--overwrite", action="store_true", help="Allow overwriting an existing output file")

    # semver-check command
    p_sem = sub.add_parser("semver-check", help="Fail when the declared version bump is smaller than required")
    p_sem.add_argument("repo_path", help="Path to local Git repository")
    p_sem.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_sem.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_sem.add_argument("--declared", required=True, choices=["major", "minor", "patch"], help="Declared bump")

    # graph command
    p_graph = sub.add_parser("graph", help="Build or query Athena's persistent code knowledge graph")
    p_graph.add_argument("repo_path", nargs="?", default=".", help="Path to local repository (default: .)")
    p_graph.add_argument("--query", default="", help="Search query for trigram+IDF + hub-guarded BFS")
    p_graph.add_argument("--depth", type=int, default=2, help="BFS depth (default: 2)")
    p_graph.add_argument("--token-budget", type=int, default=2000, help="Token budget (default: 2000)")
    p_graph.add_argument("--god-nodes", action="store_true", help="List top architectural hub nodes")
    p_graph.add_argument("--path", nargs=2, metavar=("SRC", "DST"), help="Find shortest path between two symbols")
    p_graph.add_argument("--rebuild", action="store_true", help="Force graph rebuild")
    p_graph.add_argument("--detail", choices=["complete", "summary"], default="complete", help="Response detail level (summary retains ev_<sha256> on disk for athena view)")

    # map command
    p_map = sub.add_parser("map", help="Emit a <=2000-char zero-search architectural export map")
    p_map.add_argument("repo_path", nargs="?", default=".", help="Path to local repository (default: .)")
    p_map.add_argument("--max-chars", type=int, default=2000, help="Maximum output characters (default: 2000)")
    p_map.add_argument("--json", action="store_true", help="Output full JSON metadata")

    # debt command
    p_debt = sub.add_parser("debt", help="Scan for `shortcut:` technical debt markers bound to AST symbols")
    p_debt.add_argument("repo_path", nargs="?", default=".", help="Path to local repository (default: .)")
    p_debt.add_argument("--include-todos", action="store_true", help="Also include TODO/FIXME markers")
    p_debt.add_argument("--offset", type=int, default=0, help="Start item offset (default: 0)")
    p_debt.add_argument("--limit", type=int, default=None, help="Maximum items to return (1..500)")

    # view command
    p_view = sub.add_parser("view", help="Page through a retained evidence bundle by ID and facet")
    p_view.add_argument("evidence_id", help="Retained evidence ID (ev_<sha256>)")
    p_view.add_argument("--facet", required=True, help="Facet name to inspect")
    p_view.add_argument("--offset", type=int, default=0, help="Start offset")
    p_view.add_argument("--limit", type=int, default=50, help="Page size")

    # affected-tests command
    p_tests = sub.add_parser("affected-tests", help="Predict pytest/Playwright/unit tests impacted by git diff")
    p_tests.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_tests.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_tests.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_tests.add_argument("--offset", type=int, default=0, help="Start item offset (default: 0)")
    p_tests.add_argument("--limit", type=int, default=None, help="Maximum tests to return (1..500)")
    p_tests.add_argument("--format", choices=["json", "markdown"], default="json", help="Output as JSON (default) or a Markdown table")

    # doctor command (v1.3.2+)
    p_doc = sub.add_parser("doctor", help="Check Python, Git, MCP SDK, Rust kernel, Tree-sitter, cache, and repo readiness")
    p_doc.add_argument("repo_path", nargs="?", default=".", help="Optional local repository path to inspect (default: .)")

    p_doc.add_argument("--format", choices=["json"], default="json", help="Output format (default: json)")

    # fix command (v1.3.3)
    p_fix = sub.add_parser("fix", help="Generate deterministic remediation patches and unified diffs (dry-run default)")
    p_fix.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_fix.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_fix.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_fix.add_argument("--apply", action="store_true", help="Apply non-overlapping safe patches atomically on disk")
    p_fix.add_argument("--include-review-required", action="store_true", help="Also apply review_required patches when --apply is set")
    p_fix.add_argument("--include-low-confidence", action="store_true", help="Include low-confidence findings")
    p_fix.add_argument("--format", choices=["json", "diff"], default="json", help="Output format: json (default) or diff")

    # gain command (v1.3.3)
    p_gain = sub.add_parser("gain", help="Show measured raw vs compacted context/token savings across Athena runs")
    p_gain.add_argument("repo_path", nargs="?", default=".", help="Optional local repository path filter (default: .)")
    p_gain.add_argument("--all", action="store_true", help="Aggregate across all recorded repositories")
    p_gain.add_argument("--limit", type=int, default=20, help="Recent entries to return (default: 20)")
    p_gain.add_argument("--reset", action="store_true", help="Reset the local token-savings ledger file")

    # verify-fix command (v1.4.0)
    p_vfix = sub.add_parser("verify-fix", help="Verify fixes via AST re-audit, local compiler/typechecker, and affected tests")
    p_vfix.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_vfix.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_vfix.add_argument("--target", default="WORKING_TREE", help="Target revision (default: WORKING_TREE)")
    p_vfix.add_argument("--no-typecheck", action="store_true", help="Skip compiler/typechecker commands")
    p_vfix.add_argument("--no-tests", action="store_true", help="Skip affected test execution")
    p_vfix.add_argument("--max-tests", type=int, default=20, help="Maximum impacted test files to execute (1..100)")
    p_vfix.add_argument("--timeout", type=int, default=120, help="Command execution timeout in seconds")

    # repair command (v1.4.0)
    p_rep_ai = sub.add_parser(
        "repair",
        help="Run closed-loop Athena + AI repair (Ollama, Claude Code, Codex, Hermes, Pi, Cursor, handoff) with compiler/test verification",
    )
    p_rep_ai.add_argument("repo_path", nargs="?", default=".", help="Path to local Git repository (default: .)")
    p_rep_ai.add_argument("--base", default="AUTO", help="Base revision (tag, branch, SHA, or AUTO)")
    p_rep_ai.add_argument("--target", default="HEAD", help="Target revision (HEAD, tag, branch, or WORKING_TREE)")
    p_rep_ai.add_argument(
        "--provider",
        choices=list(SUPPORTED_AI_PROVIDERS),
        default="auto",
        help="AI repair backend (auto, handoff, ollama, claude-code, codex, hermes, pi, cursor, openai-compat, anthropic)",
    )
    p_rep_ai.add_argument("--model", default=None, help="Override provider model tag")
    p_rep_ai.add_argument("--base-url", default=None, help="Override HTTP API base URL")
    p_rep_ai.add_argument("--apply", action="store_true", help="Apply verified mechanical and AI patches on disk")
    p_rep_ai.add_argument("--include-review-required", action="store_true", help="Also apply review_required mechanical patches")
    p_rep_ai.add_argument("--include-low-confidence", action="store_true", help="Include low-confidence findings")
    p_rep_ai.add_argument("--max-iterations", type=int, default=2, help="Closed-loop AI verification retries (1..5)")
    p_rep_ai.add_argument("--no-typecheck", action="store_true", help="Skip compiler/typechecker verification")
    p_rep_ai.add_argument("--no-tests", action="store_true", help="Skip affected test verification")
    p_rep_ai.add_argument("--no-rollback", action="store_true", help="Keep edits on disk even if verification fails")
    p_rep_ai.add_argument("--timeout", type=int, default=120, help="Command/provider timeout in seconds")
    p_rep_ai.add_argument("--format", choices=["json", "diff"], default="json", help="Output format: json (default) or diff")

    args = parser.parse_args(argv)

    cache_dir = args.cache_dir or os.environ.get("ATHENA_CACHE_DIR") or None
    try:
        configure_cache(cache_dir)
    except AthenaValidationError as exc:
        print(json.dumps({"status": "error", "error_code": exc.code, "error_message": exc.message}, indent=2))
        return 2

    def _resolve_use_llm(cmd_args: argparse.Namespace) -> bool:
        if getattr(cmd_args, "llm", False):
            return True
        if getattr(cmd_args, "no_llm", False):
            return False
        return DEFAULT_ENABLE_LLM

    if args.command == "ui":
        return run_interactive_ui(args.repo_path)

    if args.command is None:
        if sys.stdin.isatty():
            return run_interactive_ui(".")
        try:
            run_mcp_stdio_server()
        except RuntimeError as exc:
            return _print_error("MCP_UNAVAILABLE", str(exc), exit_code=1)
        return 0

    if args.command == "mcp":
        try:
            run_mcp_server(
                transport=args.transport,
                host=args.host,
                port=args.port,
                toolsets=args.toolsets,
                read_only=args.read_only,
                allow_remote=args.allow_remote,
                allowed_roots=args.allowed_root,
            )
            return 0
        except RuntimeError as exc:
            return _print_error("MCP_UNAVAILABLE", str(exc), exit_code=1)
        except AthenaValidationError as exc:
            return _print_error(exc.code, exc.message, exit_code=2)

    if args.command == "inspect":
        res = inspect_repository(repo_path=args.repo_path, max_recent_commits=args.max_commits)
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "analyze":
        res = analyze_git_history(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            max_commits=args.max_commits,
            use_llm=_resolve_use_llm(args),
            ollama_model=args.model,
            detail=args.detail,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "breaking-changes":
        if args.format == "sarif" and args.detail == "summary":
            return _print_error(
                "INCOMPATIBLE_OPTIONS",
                "--format sarif requires complete findings; omit --detail summary when exporting SARIF.",
                exit_code=2,
            )
        res = detect_potential_breaking_changes(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            include_low_confidence=args.include_low_confidence,
            use_llm=_resolve_use_llm(args),
            ollama_model=args.model,
            detail=args.detail,
        )
        if getattr(args, "hard_only", False) and res.get("status") == "ok":
            filtered = _hard_breaks(res.get("potential_breaking_changes") or [])
            res["potential_breaking_changes"] = filtered
            res["total_potential_breaking_changes"] = len(filtered)
        if args.format == "sarif" and res.get("status") == "ok":
            payload = json.dumps(breaking_report_to_sarif(res), indent=2)
            if getattr(args, "sarif_out", None):
                Path(args.sarif_out).write_text(payload + "\n", encoding="utf-8")
            else:
                print(payload)
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "release-notes":
        res = generate_release_notes(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            release_version=args.version,
            audience=args.audience,
            output_file=args.output,
            overwrite=args.overwrite,
            use_llm=_resolve_use_llm(args),
            ollama_model=args.model,
        )
        if args.markdown_only and res.get("status") == "ok":
            print(res.get("markdown", ""))
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "init-mcp":
        try:
            with_hook = bool(args.with_hook or args.hook_path)
            if with_hook and args.client != "claude-code":
                print(json.dumps({
                    "status": "error",
                    "error_code": "HOOK_UNSUPPORTED_CLIENT",
                    "error_message": "--with-hook is only supported for the 'claude-code' client.",
                }, indent=2))
                return 1
            if args.hook_path and not args.write:
                print(json.dumps({"status": "error", "error_code": "WRITE_REQUIRED",
                                  "error_message": "--hook-path requires --write."}, indent=2))
                return 2
            if args.write:
                if not args.path:
                    print(json.dumps({"status": "error", "error_code": "PATH_REQUIRED",
                                      "error_message": "--write requires an explicit --path <file>."}, indent=2))
                    return 2
                if with_hook:
                    mcp_resolved = _validate_output_path(args.path, force=args.force)
                    hook_target = args.hook_path or str(mcp_resolved.parent / ".claude" / "settings.json")
                    _validate_output_path(hook_target, force=args.force)
                    written = write_mcp_config(
                        args.client, args.path, force=args.force, allowed_root=args.allowed_root
                    )
                    hook_written = write_claude_code_hook_config(hook_target, force=args.force)
                    print(json.dumps({
                        "status": "ok",
                        "client": args.client,
                        "written_to": str(written),
                        "hook_written_to": str(hook_written),
                    }, indent=2))
                else:
                    written = write_mcp_config(
                        args.client, args.path, force=args.force, allowed_root=args.allowed_root
                    )
                    print(json.dumps({"status": "ok", "client": args.client, "written_to": str(written)}, indent=2))
            elif args.client == "claude-code":
                print(render_claude_code_setup(args.allowed_root, with_hook=with_hook), end="")
            else:
                print(render_mcp_config(args.client, args.allowed_root), end="")
            return 0
        except AthenaValidationError as exc:
            print(json.dumps({"status": "error", "error_code": exc.code, "error_message": exc.message}, indent=2))
            return 1

    if args.command == "check":
        if not args.staged:
            print(json.dumps({"status": "error", "error_code": "MODE_REQUIRED",
                              "error_message": "Specify --staged to analyze staged changes."}, indent=2))
            return 2
        res = check_staged(args.repo_path)
        if res.get("status") != "ok":
            print(json.dumps(res, indent=2))
            return 2
        findings = res.get("potential_breaking_changes") or []
        hard = _hard_breaks(findings)
        if args.hard_only:
            findings = hard
        for f in findings:
            print(f"athena: potential breaking change [{f.get('severity')}] {f.get('file_path')}: {f.get('title')}")
        if findings:
            print(
                f"athena: {len(findings)} potential breaking change(s) in staged changes "
                f"({len(hard)} hard, {len(findings) - len(hard)} advisory); review before committing."
            )
            return 0 if args.allow_breaking else 1
        return 0

    if args.command == "ledger":
        from athena.assertion_ledger import verify_against_assertion_ledger, write_assertion_ledger

        try:
            root = validate_repo_path(args.repo_path)
        except AthenaValidationError as exc:
            print(json.dumps({"status": "error", "error_code": exc.code, "error_message": exc.message}, indent=2))
            return 2
        custom_path = Path(args.path) if args.path else None
        if args.action == "snapshot":
            saved = write_assertion_ledger(root, ledger_path=custom_path)
            print(json.dumps({"status": "ok", "action": "snapshot", "ledger_path": str(saved)}, indent=2))
            return 0
        res = verify_against_assertion_ledger(root, ledger_path=custom_path)
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    if args.command == "guard":
        from athena.assertion_ledger import DEFAULT_LEDGER_REL, verify_against_assertion_ledger
        from athena.dependency_guard import scan_diff_for_new_dependencies
        from athena.diff_bloat_guard import load_guard_config, scan_staged_diff_bloat
        from athena.guard_log import record_guard_decision
        from athena.secret_guard import scan_command_for_destructive_ops, scan_staged_secrets

        shell_cmd = getattr(args, "shell_command", None)
        if shell_cmd is not None:
            hits = scan_command_for_destructive_ops(shell_cmd)
            if hits:
                for h in hits:
                    print(f"athena guard: [destructive_command] {h['reason']}")
                try:
                    record_guard_decision(
                        validate_repo_path(args.repo_path),
                        trigger="destructive_command",
                        outcome="block",
                        reason="; ".join(h["rule"] for h in hits),
                    )
                except AthenaValidationError:
                    pass
                return 0 if args.allow_breaking else 1
            print("athena guard: command OK")
            return 0

        try:
            root = validate_repo_path(args.repo_path)
        except AthenaValidationError as exc:
            print(json.dumps({"status": "error", "error_code": exc.code, "error_message": exc.message}, indent=2))
            return 2

        res = check_staged(str(root))
        if res.get("status") != "ok":
            print(json.dumps(res, indent=2))
            return 2

        blocked = False
        findings = res.get("potential_breaking_changes") or []
        hard = _hard_breaks(findings)
        active = hard if args.hard_only else findings
        for f in active:
            print(f"athena guard: [{f.get('severity')}] {f.get('file_path')}: {f.get('title')}")
        if active:
            blocked = True
            record_guard_decision(
                root,
                trigger="hard_call_break" if args.hard_only else "breaking_change",
                outcome="block",
                files=[str(f.get("file_path") or "") for f in active],
                reason=f"{len(active)} finding(s) in staged changes ({len(hard)} hard, {len(findings) - len(hard)} advisory)",
            )

        snap_files = res.get("snapshot_files_changed") or []
        if snap_files:
            print(f"athena guard: [review_required] {len(snap_files)} snapshot/golden file(s) changed: {', '.join(snap_files[:5])}")
            record_guard_decision(
                root,
                trigger="snapshot_drift",
                outcome="review_required",
                files=snap_files,
                reason="Snapshot/golden file(s) changed in staged diff.",
            )

        new_deps = scan_diff_for_new_dependencies(root, staged=True)
        for dep in new_deps:
            print(f"athena guard: [dependency_warning] {dep['reason']}")
        if new_deps:
            record_guard_decision(
                root,
                trigger="new_dependency",
                outcome="review_required",
                files=[d["file"] for d in new_deps],
                reason=f"{len(new_deps)} new dependency addition(s) detected (slopsquatting guard).",
            )

        ledger_file = root / DEFAULT_LEDGER_REL
        if ledger_file.is_file():
            led = verify_against_assertion_ledger(root, ledger_file)
            if not led.get("ok"):
                blocked = True
                for v in (led.get("violations") or [])[:10]:
                    print(f"athena guard: [assertion_ledger] {v['file']}::{v['test']}: {v['reason']}")
                record_guard_decision(
                    root,
                    trigger="assertion_ledger_drift",
                    outcome="block",
                    files=[v["file"] for v in (led.get("violations") or [])],
                    reason=f"{led.get('violations_count', 0)} assertion ledger violation(s).",
                )

        secret_hits = scan_staged_secrets(root)
        if secret_hits:
            blocked = True
            for sh in secret_hits:
                print(f"athena guard: [secret_leak] {sh['reason']}")
            record_guard_decision(
                root,
                trigger="secret_leak",
                outcome="block",
                files=[sh["file"] for sh in secret_hits],
                reason=f"{len(secret_hits)} staged secret/sensitive-file hit(s).",
            )

        guard_config = load_guard_config(root)
        bloat = scan_staged_diff_bloat(
            root,
            max_files=int(args.max_files if getattr(args, "max_files", None) is not None else guard_config["max_files"]),
            max_lines=int(args.max_lines if getattr(args, "max_lines", None) is not None else guard_config["max_lines"]),
            ignore_paths=guard_config["ignore_paths"],
        )
        if bloat.get("bloated"):
            strict_bloat = bool(args.strict_bloat if getattr(args, "strict_bloat", None) is not None else guard_config["strict_bloat"])
            if strict_bloat:
                blocked = True
            for reason in bloat["reasons"]:
                print(f"athena guard: [diff_bloat] {reason}")
            record_guard_decision(
                root,
                trigger="diff_bloat",
                outcome="block" if strict_bloat else "warn",
                files=bloat.get("files", []),
                reason="; ".join(bloat["reasons"]),
            )

        if not blocked and not snap_files and not new_deps and not bloat.get("bloated"):
            print("athena guard: PASS (0 breaking changes, 0 secrets, 0 snapshot drifts, 0 new dependencies, 0 diff bloat)")
        if getattr(args, "format", "text") == "sarif":
            sarif_findings = [{"rule_id": f"athena/{f.get('change_kind') or 'breaking_change'}", "level": "error" if f.get("break_category") == "hard_call_break" else "warning", "message": str(f.get("title") or "breaking change"), "file": str(f.get("file_path") or "")} for f in active]
            sarif_findings += [{"rule_id": "athena/snapshot_drift", "level": "warning", "message": "Snapshot/golden file changed", "file": str(s)} for s in snap_files]
            sarif_findings += [{"rule_id": "athena/new_dependency", "level": "warning", "message": str(d.get("reason")), "file": str(d.get("file") or "")} for d in new_deps]
            sarif_findings += [{"rule_id": "athena/secret_leak", "level": "error", "message": str(s.get("reason")), "file": str(s.get("file") or "")} for s in secret_hits]
            sarif_findings += [{"rule_id": "athena/diff_bloat", "level": "warning", "message": str(r), "file": (bloat.get("files") or [""])[0]} for r in bloat.get("reasons", [])]
            payload = json.dumps(guard_findings_to_sarif(sarif_findings), indent=2)
            if getattr(args, "sarif_out", None):
                Path(args.sarif_out).write_text(payload + "\n", encoding="utf-8")
            else:
                print(payload)
        return 0 if (not blocked or args.allow_breaking) else 1

    if args.command == "report":
        if not args.html:
            print(json.dumps({"status": "error", "error_code": "FORMAT_REQUIRED",
                              "error_message": "Specify --html to render the static report."}, indent=2))
            return 2
        res = detect_potential_breaking_changes(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            include_low_confidence=args.include_low_confidence,
            use_llm=False,
        )
        if getattr(args, "hard_only", False) and res.get("status") == "ok":
            filtered = _hard_breaks(res.get("potential_breaking_changes") or [])
            res["potential_breaking_changes"] = filtered
            res["total_potential_breaking_changes"] = len(filtered)
        html_text = render_html_report(res)
        if args.output:
            try:
                root = validate_repo_path(args.repo_path)
                target = validate_safe_output_path(root, args.output, overwrite=args.overwrite)
                write_text_safely(target, html_text, overwrite=args.overwrite)
            except AthenaValidationError as exc:
                print(json.dumps({"status": "error", "error_code": exc.code, "error_message": exc.message}, indent=2))
                return 1
            print(json.dumps({"status": res.get("status"), "saved_to_file": str(target)}, indent=2))
        else:
            print(html_text, end="")
        return 0 if res.get("status") == "ok" else 1

    if args.command == "semver-check":
        try:
            res = semver_check(args.repo_path, args.base, args.target, args.declared)
        except AthenaValidationError as exc:
            res = {"status": "error", "error_code": exc.code, "error_message": exc.message}
        print(json.dumps(res, indent=2))
        if res.get("status") != "ok":
            return 2
        return 0 if res.get("gate_passed") else 1

    if args.command == "graph":
        from athena.graph_query import get_god_nodes, get_graph_stats, query_code_graph, shortest_path_between
        from athena.graph_store import DEFAULT_GRAPH_MANAGER

        try:
            cg = DEFAULT_GRAPH_MANAGER.get_or_build(args.repo_path, rebuild=args.rebuild)
            if args.path:
                out = shortest_path_between(cg, args.path[0], args.path[1])
            elif args.god_nodes:
                out = {"status": "ok", "god_nodes": get_god_nodes(cg)}
            elif args.query:
                out = query_code_graph(cg, args.query, depth=args.depth, token_budget=args.token_budget)
            else:
                out = get_graph_stats(cg)
            if args.detail == "summary" and out.get("status") == "ok":
                out = DEFAULT_EVIDENCE_STORE.retain(
                    "code_graph_query",
                    out,
                    completeness=cg.completeness,
                )
            print(json.dumps(out, indent=2))
            return 0 if out.get("status") == "ok" else 1
        except AthenaValidationError as exc:
            return _print_error(exc.code, exc.message, exit_code=2)

    if args.command == "map":
        from athena.repo_map import build_repo_map

        try:
            res = build_repo_map(args.repo_path, max_chars=args.max_chars)
            if res.get("status") != "ok":
                print(json.dumps(res, indent=2))
                return 1
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print(res["map_text"])
            return 0
        except AthenaValidationError as exc:
            return _print_error(exc.code, exc.message, exit_code=2)

    if args.command == "debt":
        from athena.debt_tracker import scan_shortcut_debt

        try:
            res = scan_shortcut_debt(
                args.repo_path,
                include_todos=args.include_todos,
                offset=args.offset,
                limit=args.limit,
            ).model_dump(mode="json")
            print(json.dumps(res, indent=2))
            return 0 if res.get("status") == "ok" else 1
        except AthenaValidationError as exc:
            return _print_error(exc.code, exc.message, exit_code=2)

    if args.command == "view":
        res = DEFAULT_EVIDENCE_STORE.inspect_view(args.evidence_id, args.facet, offset=args.offset, limit=args.limit)
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "affected-tests":
        from athena.test_selector import predict_affected_tests

        try:
            res = predict_affected_tests(
                args.repo_path,
                base_ref=args.base,
                target_ref=args.target,
                offset=args.offset,
                limit=args.limit,
            )
            if args.format == "markdown" and res.get("status") == "ok":
                print(_affected_tests_markdown(res))
            else:
                print(json.dumps(res, indent=2))
            return 0 if res.get("status") == "ok" else 1
        except AthenaValidationError as exc:
            return _print_error(exc.code, exc.message, exit_code=2)

    if args.command == "doctor":
        diag = _run_doctor(args.repo_path, cache_dir)
        print(json.dumps(diag, indent=2))
        return 0 if diag.get("status") == "ok" else 1

    if args.command == "fix":
        from athena.remediation import render_fix_plan_diff

        plan_obj = generate_fix_plan(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            apply=args.apply,
            include_review_required=args.include_review_required,
            include_low_confidence=args.include_low_confidence,
        )
        res = plan_obj.model_dump(mode="json")
        if args.format == "diff" and res.get("status") == "ok":
            rendered = render_fix_plan_diff(args.repo_path, plan_obj)
            print(rendered if rendered else "# No concrete line edits generated (see --format json for migration guides).")
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "gain":
        if args.reset:
            out = reset_gain_ledger()
            print(json.dumps(out, indent=2))
            return 0 if out.get("status") == "ok" else 1
        if isinstance(args.limit, bool) or args.limit < 1 or args.limit > 200:
            return _print_error("INVALID_LIMIT", "limit must be an integer between 1 and 200.", exit_code=2)
        scope = None if args.all else args.repo_path
        res = read_gain_report(scope, limit=args.limit)
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "verify-fix":
        v_res = verify_fix_state(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            run_typecheck=not args.no_typecheck,
            run_tests=not args.no_tests,
            max_test_files=args.max_tests,
            timeout_sec=args.timeout,
        ).model_dump(mode="json")
        print(json.dumps(v_res, indent=2))
        if v_res.get("status") != "ok":
            return 2
        return 0 if v_res.get("verified_ok") else 1

    if args.command == "repair":
        r_res = run_closed_loop_repair(
            repo_path=args.repo_path,
            base_ref=args.base,
            target_ref=args.target,
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            apply=args.apply,
            include_review_required=args.include_review_required,
            include_low_confidence=args.include_low_confidence,
            max_iterations=args.max_iterations,
            run_typecheck=not args.no_typecheck,
            run_tests=not args.no_tests,
            rollback_on_fail=not args.no_rollback,
            timeout_sec=args.timeout,
        ).model_dump(mode="json")
        if args.format == "diff" and r_res.get("status") == "ok":
            mech_diffs = [
                p["unified_diff"]
                for p in ((r_res.get("mechanical_fix_plan") or {}).get("patches") or [])
                if p.get("unified_diff")
            ]
            ai_diffs = [p["unified_diff"] for p in (r_res.get("ai_patches") or []) if p.get("unified_diff")]
            all_diffs = [*mech_diffs, *ai_diffs]
            print("\n".join(all_diffs) if all_diffs else "# No concrete line edits generated (see --format json for repair tasks).")
        else:
            print(json.dumps(r_res, indent=2))
        if r_res.get("status") != "ok":
            return 2 if str(r_res.get("error_code", "")).startswith(("INVALID_", "EMPTY_", "REPO_", "REVISION_", "AI_PROVIDER_")) else 1
        if r_res.get("dry_run"):
            return 0
        return 0 if r_res.get("verified_ok") else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

