"""Comprehensive v1.4.0 tests for multi-language codemods, Athena + AI bridge, and closed-loop verify-fix."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from athena import __version__
from athena.ai_providers import (
    AIProviderPatchResult,
    AIRepairTask,
    _validate_and_convert_ai_edits,
    build_ai_repair_tasks,
    discover_ai_providers,
    invoke_ai_provider_for_task,
    resolve_ai_provider,
)
from athena.ast_analyzer import detect_python_doc_drift, run_structural_code_analysis
from athena.cli import main as cli_main
from athena.git_inspector import extract_revision_range_data, is_non_api_tooling_file
from athena.mcp_server import _TOOL_CATALOG_METADATA, create_mcp_server, mcp_app
from athena.remediation import (
    FixEdit,
    FixPatch,
    _apply_patches_safely,
    capture_file_snapshots,
    generate_fix_plan,
    restore_file_snapshots,
)
from athena.security import AthenaValidationError
from athena.test_selector import predict_affected_tests
from athena.token_ledger import read_gain_report
from athena.treesitter_parser import extract_multilang_call_spans, is_treesitter_available
from athena.verify_fix import detect_available_toolchains, run_closed_loop_repair, verify_fix_state


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(repo),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init")
    _git(repo, "config", "user.name", "Athena Test")
    _git(repo, "config", "user.email", "test@athena.local")


def _extract_resource_text(res_obj: object) -> str:
    if isinstance(res_obj, (str, bytes)):
        return res_obj.decode("utf-8") if isinstance(res_obj, bytes) else res_obj
    if isinstance(res_obj, list) and res_obj:
        first = res_obj[0]
        return str(getattr(first, "content", getattr(first, "text", first)))
    contents = getattr(res_obj, "contents", None)
    if contents:
        return str(getattr(contents[0], "text", contents[0]))
    return str(res_obj)


def _extract_tool_json(res_obj: object) -> dict:
    if isinstance(res_obj, dict):
        return res_obj
    if isinstance(res_obj, tuple):
        for part in reversed(res_obj):
            if isinstance(part, dict):
                return part
        if res_obj and isinstance(res_obj[0], list):
            return json.loads(str(getattr(res_obj[0][0], "text", res_obj[0][0])))
    if hasattr(res_obj, "structuredContent") and isinstance(res_obj.structuredContent, dict):
        return res_obj.structuredContent
    content = getattr(res_obj, "content", None)
    if content:
        return json.loads(str(getattr(content[0], "text", content[0])))
    raise AssertionError(f"Cannot extract JSON from tool output: {res_obj!r}")


def test_python_multiline_codemods_swaps_renames_docs_and_verify_fix(tmp_path: Path) -> None:
    repo = tmp_path / "py_multi_codemod"
    _init_repo(repo)
    (repo / "api.py").write_text(
        "def fetch_item(host: str, timeout: int = 5, retries: int = 2) -> str:\n"
        '    """Fetch item.\n\n'
        "    Args:\n"
        "        host (str): target host\n"
        "        timeout: request timeout\n"
        "        retries: retry attempts\n"
        '    """\n'
        "    return f'{host}:{timeout}:{retries}'\n\n"
        "def make_pair(first: str, second: int) -> str:\n"
        '    """Make pair.\n\n'
        "    Parameters\n"
        "    ----------\n"
        "    first : str\n"
        "        first element\n"
        "    second : int\n"
        "        second element\n"
        '    """\n'
        "    return f'{first}:{second}'\n\n"
        "def old_legacy(val: int) -> int:\n"
        "    return val + 1\n",
        encoding="utf-8",
    )
    (repo / "consumer.py").write_text(
        "from api import fetch_item, make_pair, old_legacy\n\n"
        "def run_calls() -> tuple[str, str, int]:\n"
        "    res = fetch_item(\n"
        "        'svc.local',\n"
        "        timeout=10,\n"
        "        retries=3,\n"
        "    )\n"
        "    pair = make_pair('alpha', 42)\n"
        "    num = old_legacy(9)\n"
        "    return res, pair, num\n",
        encoding="utf-8",
    )
    (repo / "test_consumer.py").write_text(
        "from consumer import run_calls\n\n"
        "def test_run_calls():\n"
        "    res, pair, num = run_calls()\n"
        "    assert res.startswith('svc.local:10')\n"
        "    assert pair == 'alpha:42'\n"
        "    assert num == 10\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1 baseline")
    _git(repo, "tag", "v1.0.0")

    # Introduce 4 real breaking changes in api.py while leaving consumer.py broken:
    # 1) timeout -> timeout_sec, drop optional retries
    # 2) make_pair swap (first, second) -> (second, first)
    # 3) rename old_legacy -> new_modern
    (repo / "api.py").write_text(
        "def fetch_item(host: str, timeout_sec: int = 5) -> str:\n"
        '    """Fetch item.\n\n'
        "    Args:\n"
        "        host (str): target host\n"
        "        timeout: request timeout\n"
        '    """\n'
        "    return f'{host}:{timeout_sec}:2'\n\n"
        "def make_pair(second: int, first: str) -> str:\n"
        '    """Make pair.\n\n'
        "    Parameters\n"
        "    ----------\n"
        "    second : int\n"
        "        second element\n"
        "    first : str\n"
        "        first element\n"
        '    """\n'
        "    return f'{first}:{second}'\n\n"
        "def new_modern(val: int) -> int:\n"
        "    return val + 1\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 breaking refactor")

    # Verify before fix: broken state MUST fail verification!
    pre_v = verify_fix_state(repo, base_ref="v1.0.0", target_ref="WORKING_TREE", run_typecheck=True, run_tests=True)
    assert pre_v.verified_ok is False

    # Docstring drift detects Google docstring param
    drift = detect_python_doc_drift((repo / "api.py").read_text(encoding="utf-8"), "api.py")
    assert any(d.referenced_symbol == "fetch_item" and "timeout" in d.snippet for d in drift)

    # Generate and apply deterministic mechanical fixes
    plan = generate_fix_plan(repo, base_ref="v1.0.0", target_ref="HEAD", apply=True)
    assert plan.status == "ok"
    assert plan.applied_count >= 4
    consumer_txt = (repo / "consumer.py").read_text(encoding="utf-8")
    assert "timeout_sec=10" in consumer_txt
    assert "retries=3" not in consumer_txt
    assert "make_pair(42, 'alpha')" in consumer_txt
    assert "new_modern(9)" in consumer_txt
    assert "from api import fetch_item, make_pair, new_modern" in consumer_txt
    api_txt = (repo / "api.py").read_text(encoding="utf-8")
    assert "timeout_sec: request timeout" in api_txt
    assert "def old_legacy(*args, **kwargs):" in api_txt

    v_after = verify_fix_state(repo, base_ref="v1.0.0", target_ref="WORKING_TREE", run_typecheck=True, run_tests=True)
    assert v_after.status == "ok"
    assert v_after.remaining_broken_callers_count == 0
    assert v_after.verified_ok is True
    assert any(r.tool == "python:py_compile" and r.status == "passed" for r in v_after.typecheck_results)
    assert any(r.tool == "pytest" and r.status == "passed" for r in v_after.test_results)


def test_non_api_tooling_files_suppressed_and_no_bogus_shims(tmp_path: Path) -> None:
    assert is_non_api_tooling_file("noxfile.py") is True
    assert is_non_api_tooling_file("scripts/release_tool.ts") is True
    assert is_non_api_tooling_file("benchmarks/bench_run.py") is True
    assert is_non_api_tooling_file("src/mylib/core.py") is False

    repo = tmp_path / "tooling_repo"
    _init_repo(repo)
    (repo / "noxfile.py").write_text("def test_pydantic_v1(session):\n    pass\n", encoding="utf-8")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "gen.ts").write_text("export function buildDocs(x: number) { return x; }\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "noxfile.py").write_text("# removed old session\n", encoding="utf-8")
    (repo / "scripts" / "gen.ts").write_text("export {}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 cleanup")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    analysis = run_structural_code_analysis(ext)
    assert all(sc.is_public_api_export is False and sc.api_surface == "internal_only" for sc in analysis.symbol_changes)

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False)
    assert all(p.category != "compat_shim" for p in plan.patches)


@pytest.mark.parametrize(
    "lang_case",
    [
        (
            "ts",
            "api.ts",
            "export function oldCalc(a: number, opt?: string): number { return a; }\n",
            "export function newCalc(a: number, opt?: string): number { return a; }\n",
            "caller.ts",
            "import { oldCalc } from './api';\nexport const v = oldCalc(1, 'hi');\n",
            "newCalc(1, 'hi')",
            True,
        ),
        (
            "go",
            "api.go",
            "package demo\nfunc OldFetch(id int) int {\n\treturn id\n}\n",
            "package demo\nfunc NewFetch(id int) int {\n\treturn id\n}\n",
            "caller.go",
            "package demo\nfunc Use() int {\n\treturn OldFetch(7)\n}\n",
            "NewFetch(7)",
            True,
        ),
        (
            "rust",
            "lib.rs",
            "pub fn old_parse(v: i32) -> i32 { v }\n",
            "pub fn new_parse(v: i32) -> i32 { v }\n",
            "main.rs",
            "fn run() -> i32 { old_parse(5) }\n",
            "new_parse(5)",
            True,
        ),
        (
            "java",
            "Api.java",
            "public class Api {\n  public static int oldSum(int x) { return x; }\n}\n",
            "public class Api {\n  public static int newSum(int x) { return x; }\n}\n",
            "App.java",
            "class App { int r = Api.oldSum(4); }\n",
            "Api.newSum(4)",
            False,
        ),
        (
            "csharp",
            "Client.cs",
            "public class Client {\n  public int Send(int timeout) { return timeout; }\n}\n",
            "public class Client {\n  public int Send(int timeoutSec) { return timeoutSec; }\n}\n",
            "Program.cs",
            "class Program { int f(Client c) { return c.Send(timeout: 9); } }\n",
            "c.Send(timeoutSec: 9)",
            False,
        ),
        (
            "kotlin",
            "Client.kt",
            "class Client {\n  fun runTask(timeout: Int): Int { return timeout }\n}\n",
            "class Client {\n  fun runTask(timeoutMs: Int): Int { return timeoutMs }\n}\n",
            "App.kt",
            "fun main(c: Client) { val r = c.runTask(timeout = 12) }\n",
            "c.runTask(timeoutMs = 12)",
            False,
        ),
        (
            "swift",
            "Client.swift",
            "public struct Client {\n  public func send(timeout: Int) -> Int { return timeout }\n}\n",
            "public struct Client {\n  public func send(timeoutSec: Int) -> Int { return timeoutSec }\n}\n",
            "App.swift",
            "func call(c: Client) -> Int { return c.send(timeout: 8) }\n",
            "c.send(timeoutSec: 8)",
            False,
        ),
        (
            "php",
            "Client.php",
            "<?php\nclass Client {\n  public function send(int $timeout): int { return $timeout; }\n}\n",
            "<?php\nclass Client {\n  public function send(int $limit): int { return $limit; }\n}\n",
            "app.php",
            "<?php\nfunction go(Client $c) { return $c->send(timeout: 3); }\n",
            "$c->send(limit: 3)",
            False,
        ),
    ],
)
def test_multilanguage_mechanical_codemods_generate_real_diffs(
    tmp_path: Path,
    lang_case: tuple[str, str, str, str, str, str, str, bool],
) -> None:
    label, def_file, old_def, new_def, call_file, caller_src, expected_sub, expect_shim = lang_case
    repo = tmp_path / f"ml_{label}"
    _init_repo(repo)
    (repo / def_file).write_text(old_def, encoding="utf-8")
    (repo / call_file).write_text(caller_src, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / def_file).write_text(new_def, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    dry = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False)
    assert dry.status == "ok"
    caller_patches = [p for p in dry.patches if p.file_path == call_file and p.edits]
    assert caller_patches, f"Expected concrete FixEdit caller patch for {label}, got {dry.patches}"
    assert expected_sub in caller_patches[0].unified_diff
    if expect_shim:
        shims = [p for p in dry.patches if p.category == "compat_shim" and p.edits]
        assert shims and shims[0].unified_diff

    applied = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=True)
    assert applied.applied_count >= 1
    assert expected_sub in (repo / call_file).read_text(encoding="utf-8")


def test_treesitter_call_spans_when_enabled() -> None:
    if not is_treesitter_available():
        pytest.skip("tree-sitter disabled or unavailable in this mode")
    spans = extract_multilang_call_spans(
        "func go(c: Client) {\n  c.send(timeout: 5, retries: 2)\n}\n",
        "App.swift",
        {"send"},
    )
    assert spans is not None and len(spans) == 1
    assert spans[0].callee_name == "send"
    assert [lbl for _, _, lbl in spans[0].arg_spans] == ["timeout", "retries"]


def test_ai_providers_security_discovery_and_mocked_transports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    secret_oa = "sk-proj-testsecret999999999999999999999999"
    secret_ant = "sk-ant-testsecret888888888888888888888888"
    monkeypatch.setenv("OPENAI_API_KEY", secret_oa)
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret_ant)

    def _offline_get(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("athena.ai_providers.httpx.get", _offline_get)
    providers = discover_ai_providers()
    serialized = json.dumps([p.model_dump(mode="json") for p in providers])
    assert secret_oa not in serialized
    assert secret_ant not in serialized
    assert any(p.provider == "handoff" and p.available for p in providers)
    assert any(p.provider == "openai-compat" and p.available for p in providers)
    assert any(p.provider == "anthropic" and p.available for p in providers)

    # Clear API keys + CLI tools -> auto resolves cleanly to handoff
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ATHENA_AI_API_KEY", raising=False)
    monkeypatch.delenv("ATHENA_AI_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("athena.ai_providers.shutil.which", lambda _cmd: None)
    auto_res = resolve_ai_provider("auto")
    assert auto_res.provider == "handoff"

    # Prompt-injection path-jail enforcement & +-3 line snap
    repo = tmp_path / "ai_jail"
    _init_repo(repo)
    (repo / "caller.py").write_text("# hdr\nval = compute(1)\n", encoding="utf-8")
    (repo / "forbidden.py").write_text("SECRET = 1\n", encoding="utf-8")
    outside = tmp_path / "outside.py"
    outside.write_text("OUT = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    task = AIRepairTask(
        task_id="task_001",
        finding_id="f1",
        symbol_name="compute",
        language_family="python",
        change_kind="signature_changed",
        definition_file="api.py",
        allowed_files=["caller.py"],
        instructions="update caller.py",
    )
    parsed = {
        "summary": "fix caller",
        "edits": [
            {"file_path": "../outside.py", "start_line": 1, "end_line": 1, "original_text": "OUT = 1", "replacement_text": "PWN = 1"},
            {"file_path": "forbidden.py", "start_line": 1, "end_line": 1, "original_text": "SECRET = 1", "replacement_text": "PWN = 1"},
            # Deliberately off by +2 lines (line 4 instead of line 2) to test +-3 snap
            {"file_path": "caller.py", "start_line": 4, "end_line": 4, "original_text": "val = compute(1)", "replacement_text": "val = compute(1, mode='v2')"},
        ],
    }
    patches = _validate_and_convert_ai_edits(repo, task, parsed, provider="ollama")
    assert len(patches) == 1
    assert patches[0].file_path == "caller.py"
    assert patches[0].edits[0].start_line == 2
    assert patches[0].source == "ai:ollama"

    # Mocked Ollama (<think> tag stripping), OpenAI-compat, Anthropic, and CLI subprocess adapters
    def _mock_ollama_get(url, **kwargs):
        return SimpleNamespace(status_code=200, json=lambda: {"models": [{"name": "qwen3:4b"}]})

    monkeypatch.setattr("athena.ai_providers.httpx.get", _mock_ollama_get)

    def _mock_http_post(url, **kwargs):
        good_json = json.dumps({
            "summary": "patched caller",
            "edits": [{"file_path": "caller.py", "start_line": 2, "end_line": 2, "original_text": "val = compute(1)", "replacement_text": "val = compute(1, mode='v2')"}],
        })
        if "/api/chat" in url:
            return SimpleNamespace(status_code=200, json=lambda: {"message": {"content": f"<think>reasoning</think>\n{good_json}"}})
        if "/chat/completions" in url:
            return SimpleNamespace(status_code=200, json=lambda: {"choices": [{"message": {"content": good_json}}]})
        return SimpleNamespace(status_code=200, json=lambda: {"content": [{"type": "text", "text": good_json}]})

    monkeypatch.setattr("athena.ai_providers.httpx.post", _mock_http_post)
    r_ol = invoke_ai_provider_for_task(repo, task, provider="ollama", model="qwen3:4b")
    assert r_ol.status == "ok" and len(r_ol.patches) == 1

    monkeypatch.setenv("OPENAI_API_KEY", secret_oa)
    r_oa = invoke_ai_provider_for_task(repo, task, provider="openai-compat", model="test-model")
    assert r_oa.status == "ok"

    monkeypatch.setenv("ANTHROPIC_API_KEY", secret_ant)
    r_ant = invoke_ai_provider_for_task(repo, task, provider="anthropic", model="test-model")
    assert r_ant.status == "ok"

    monkeypatch.setattr("athena.ai_providers.shutil.which", lambda cmd: f"/fake/bin/{cmd}")
    monkeypatch.setattr(
        "athena.ai_providers.subprocess.run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "result": json.dumps({
                    "summary": "cli patch",
                    "edits": [{"file_path": "caller.py", "start_line": 2, "end_line": 2, "original_text": "val = compute(1)", "replacement_text": "val = compute(1, mode='v2')"}],
                })
            }),
            stderr="",
        ),
    )
    for cli_prov in ("claude-code", "codex", "hermes", "pi", "cursor"):
        r_cli = invoke_ai_provider_for_task(repo, task, provider=cli_prov)
        assert r_cli.status == "ok" and r_cli.patches[0].source == f"ai:{cli_prov}"


def test_closed_loop_verify_fix_feedback_and_automatic_rollback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "closed_loop"
    _init_repo(repo)
    (repo / "service.py").write_text("def compute(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
    (repo / "client.py").write_text(
        "from service import compute\n\ndef run() -> int:\n    return compute(5)\n",
        encoding="utf-8",
    )
    (repo / "test_service.py").write_text(
        "from client import run\n\ndef test_run():\n    assert run() == 10\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    # Semantic change: compute requires scaling factor `factor: int`
    (repo / "service.py").write_text(
        "def compute(x: int, factor: int) -> int:\n    return x * factor\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 require factor")

    # Check token ledger logs repair task compression cleanly in handoff mode
    dry_handoff = run_closed_loop_repair(repo, base_ref="v1", target_ref="HEAD", provider="handoff", apply=False)
    assert dry_handoff.status == "ok" and dry_handoff.dry_run is True
    assert len(dry_handoff.ai_repair_tasks) >= 1
    assert read_gain_report(repo)["total_commands"] >= 1

    # Simulate 2-iteration closed loop: iteration 1 proposes broken factor=99 (pytest fails),
    # iteration 2 receives failure feedback and repairs to factor=2 (pytest + py_compile + AST pass!)
    monkeypatch.setattr(
        "athena.verify_fix.resolve_ai_provider",
        lambda req, **kw: SimpleNamespace(provider="ollama", available=True, default_model="mock-coder"),
    )
    captured_feedback: list[str] = []

    def _two_step_ai(repo_root, task, *, provider, model, base_url, feedback, timeout_sec):
        from athena.ai_providers import AIProviderPatchResult
        from athena.remediation import FixEdit, FixPatch, _render_unified_diff

        captured_feedback.append(feedback)
        lines = (repo_root / "client.py").read_text(encoding="utf-8").splitlines()
        target_ln = next(i for i, l in enumerate(lines, 1) if "return compute(" in l)
        orig = lines[target_ln - 1]
        repl = "    return compute(5, 99)" if len(captured_feedback) == 1 else "    return compute(5, 2)"
        ed = FixEdit(file_path="client.py", start_line=target_ln, end_line=target_ln, original_text=orig, replacement_text=repl)
        pt = FixPatch(
            fix_id="ai_step",
            finding_id=task.finding_id,
            symbol_name=task.symbol_name,
            file_path="client.py",
            category="caller_update",
            applicability="review_required",
            summary="update call",
            edits=[ed],
            unified_diff=_render_unified_diff("client.py", lines, [ed]),
            source=f"ai:{provider}",
        )
        return AIProviderPatchResult(
            provider=provider,
            model=model,
            task_id=task.task_id,
            status="ok",
            summary=pt.summary,
            patches=[pt],
        )

    monkeypatch.setattr("athena.verify_fix.invoke_ai_provider_for_task", _two_step_ai)
    loop_res = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="HEAD",
        provider="ollama",
        apply=True,
        max_iterations=2,
        rollback_on_fail=True,
    )
    assert loop_res.status == "ok"
    assert loop_res.verified_ok is True
    assert loop_res.rolled_back is False
    assert len(loop_res.iterations) == 2
    assert "Tests `pytest` failed" in captured_feedback[1] or "99" in captured_feedback[1]
    assert "return compute(5, 2)" in (repo / "client.py").read_text(encoding="utf-8")

    # Now test automatic rollback when AI keeps failing through max_iterations
    _git(repo, "checkout", "--", "client.py")

    def _always_bad_ai(repo_root, task, *, provider, model, base_url, feedback, timeout_sec):
        from athena.ai_providers import AIProviderPatchResult
        from athena.remediation import FixEdit, FixPatch, _render_unified_diff

        lines = (repo_root / "client.py").read_text(encoding="utf-8").splitlines()
        target_ln = next(i for i, l in enumerate(lines, 1) if "return compute(" in l)
        ed = FixEdit(file_path="client.py", start_line=target_ln, end_line=target_ln, original_text=lines[target_ln - 1], replacement_text="    return compute(5, 999)")
        pt = FixPatch(
            fix_id="bad_step",
            finding_id=task.finding_id,
            symbol_name=task.symbol_name,
            file_path="client.py",
            category="caller_update",
            applicability="review_required",
            summary="bad",
            edits=[ed],
            unified_diff=_render_unified_diff("client.py", lines, [ed]),
            source=f"ai:{provider}",
        )
        return AIProviderPatchResult(
            provider=provider,
            model=model,
            task_id=task.task_id,
            status="ok",
            summary="bad",
            patches=[pt],
        )

    monkeypatch.setattr("athena.verify_fix.invoke_ai_provider_for_task", _always_bad_ai)
    fail_res = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="HEAD",
        provider="ollama",
        apply=True,
        max_iterations=2,
        rollback_on_fail=True,
    )
    assert fail_res.status == "ok"
    assert fail_res.verified_ok is False
    assert fail_res.rolled_back is True
    assert "return compute(5)" in (repo / "client.py").read_text(encoding="utf-8")


def test_cli_verify_fix_repair_doctor_and_mcp_v140(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "cli_mcp_v140"
    _init_repo(repo)
    (repo / "lib.py").write_text("def greet(name: str) -> str:\n    return f'hi {name}'\n", encoding="utf-8")
    (repo / "test_lib.py").write_text("from lib import greet\n\ndef test_g():\n    assert greet('a') == 'hi a'\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "lib.py").write_text("def greet(name: str, exclaim: bool = False) -> str:\n    return f'hi {name}!' if exclaim else f'hi {name}'\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    assert __version__.startswith("1.4.4")
    assert detect_available_toolchains(repo)["available"]["python"] is True

    assert cli_main(["doctor", str(repo)]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["mcp"]["registered_tools"] == 18
    assert "ai_providers" in doc and "toolchains" in doc

    assert cli_main(["verify-fix", str(repo), "--base", "v1"]) == 0
    vf_out = json.loads(capsys.readouterr().out)
    assert vf_out["verified_ok"] is True

    assert cli_main(["repair", str(repo), "--base", "v1", "--provider", "handoff"]) == 0
    rep_out = json.loads(capsys.readouterr().out)
    assert rep_out["provider_used"] == "handoff" and rep_out["dry_run"] is True

    async def _check_mcp() -> None:
        tools = await mcp_app.list_tools()
        names = {t.name for t in tools}
        assert len(tools) == 18 and len(_TOOL_CATALOG_METADATA) == 18
        assert {"prepare_ai_repair_tasks", "verify_fix", "run_ai_repair"}.issubset(names)

        ro = create_mcp_server(read_only=True)
        ro_names = {t.name for t in await ro.list_tools()}
        assert "run_ai_repair" not in ro_names
        assert {"prepare_ai_repair_tasks", "verify_fix"}.issubset(ro_names)

        res_uris = {str(r.uri) for r in await mcp_app.list_resources()}
        assert "athena://ai/providers" in res_uris
        prov_json = json.loads(_extract_resource_text(await mcp_app.read_resource("athena://ai/providers")))
        assert prov_json["status"] == "ok" and "supported_providers" in prov_json

        prompts = {p.name for p in await mcp_app.list_prompts()}
        assert "guided_breaking_fix" in prompts

        prep = _extract_tool_json(
            await mcp_app.call_tool("prepare_ai_repair_tasks", {"repo_path": str(repo), "base_ref": "v1", "target_ref": "HEAD"})
        )
        assert prep["status"] == "ok"
        assert prep["recommended_workflow"] == "mcp_agent_control_loop"
        assert isinstance(prep["affected_tests"], list)
        assert isinstance(prep["recommended_verification_commands"], list)
        assert isinstance(prep["toolchains"], dict)
        assert "control_loop_guidance" in prep and "verify_fix" in prep["control_loop_guidance"]

        vf_mcp = _extract_tool_json(
            await mcp_app.call_tool("verify_fix", {"repo_path": str(repo), "base_ref": "v1", "target_ref": "WORKING_TREE"})
        )
        assert vf_mcp["status"] == "ok" and vf_mcp["verified_ok"] is True

    asyncio.run(_check_mcp())


def test_raw_byte_rollback_crlf_bom_nonascii_and_exception_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "rollback_bytes"
    _init_repo(repo)
    _git(repo, "config", "core.autocrlf", "false")

    (repo / "service.py").write_bytes(b"def compute(x: int) -> int:\r\n    return x * 2\r\n")
    caller_raw = (
        "\ufeff# Probe: caf\u00e9 \u2014 \u03b1\r\nfrom service import compute\r\n\r\ndef run() -> int:\r\n    return compute(5)\r\n"
    ).encode("utf-8")
    untouched_raw = "\ufeff# Keep exact BOM & CRLF\r\nVALUE = 'caf\u00e9'\r\n".encode("utf-8")
    (repo / "caller.py").write_bytes(caller_raw)
    (repo / "untouched.py").write_bytes(untouched_raw)
    (repo / "notes.md").write_bytes(b"# notes\r\n")
    (repo / "test_service.py").write_text("from caller import run\n\ndef test_run():\n    assert run() == 10\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "service.py").write_bytes(b"def compute(x: int, factor: int) -> int:\r\n    return x * factor\r\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 breaking")

    # Add unrelated dirty edit & untracked file
    (repo / "notes.md").write_bytes(b"# notes\r\ndirty line\r\n")
    (repo / "extra.tmp").write_bytes(b"keep-untracked-\xc3\xa9\n")

    # 1. Direct snapshot capture/apply/restore preserves CRLF, BOM, and untouched file mtime
    untouched_stat_before = (repo / "untouched.py").stat().st_mtime_ns
    snaps = capture_file_snapshots(repo, ["caller.py", "untouched.py"])
    touched: set[str] = set()
    p_edit = FixPatch(
        fix_id="p1",
        symbol_name="compute",
        file_path="caller.py",
        category="caller_update",
        applicability="safe",
        summary="edit",
        edits=[FixEdit(file_path="caller.py", start_line=5, end_line=5, original_text="    return compute(5)", replacement_text="    return compute(5, 2)")],
    )
    applied, _ = _apply_patches_safely(repo, [p_edit], include_review_required=False, touched_files=touched)
    assert applied == 1 and touched == {"caller.py"}
    assert (repo / "caller.py").read_bytes().startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in (repo / "caller.py").read_bytes()
    restored = restore_file_snapshots(repo, snaps, modified_paths=touched)
    assert restored == 1
    assert (repo / "caller.py").read_bytes() == caller_raw
    assert (repo / "untouched.py").read_bytes() == untouched_raw
    assert (repo / "untouched.py").stat().st_mtime_ns == untouched_stat_before

    # 1b. Line-1 edit on UTF-8 BOM file with leading '\ufeff' applies cleanly and keeps single BOM
    touched_bom: set[str] = set()
    p_bom_line1 = FixPatch(
        fix_id="p_bom1",
        symbol_name="compute",
        file_path="caller.py",
        category="caller_update",
        applicability="safe",
        summary="bom line 1 edit",
        edits=[
            FixEdit(
                file_path="caller.py",
                start_line=1,
                end_line=1,
                original_text="\ufeff# Probe: caf\u00e9 \u2014 \u03b1",
                replacement_text="\ufeff# Probe: caf\u00e9 \u2014 \u03b1 # updated",
            )
        ],
    )
    applied_bom, conflicts_bom = _apply_patches_safely(
        repo, [p_bom_line1], include_review_required=False, touched_files=touched_bom
    )
    assert applied_bom == 1 and conflicts_bom == 0 and touched_bom == {"caller.py"}
    bom_bytes_after = (repo / "caller.py").read_bytes()
    assert bom_bytes_after.startswith(b"\xef\xbb\xbf#") and not bom_bytes_after.startswith(b"\xef\xbb\xbf\xef\xbb\xbf")
    assert restore_file_snapshots(repo, snaps, modified_paths=touched_bom) == 1
    assert (repo / "caller.py").read_bytes() == caller_raw

    # 2. Exception raised mid-loop after touching disk STILL triggers raw-byte rollback
    monkeypatch.setattr(
        "athena.verify_fix.resolve_ai_provider",
        lambda req, **kw: SimpleNamespace(provider="ollama", available=True, default_model="mock-coder"),
    )
    calls = {"n": 0}

    def _crash_on_iter2(repo_root, task, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise AthenaValidationError("OLLAMA_TIMEOUT", "transient /api/tags timeout")
        ed = FixEdit(file_path="caller.py", start_line=5, end_line=5, original_text="    return compute(5)", replacement_text="    return compute(5, 999)")
        pt = FixPatch(
            fix_id="it1",
            finding_id=task.finding_id,
            symbol_name=task.symbol_name,
            file_path="caller.py",
            category="caller_update",
            applicability="review_required",
            summary="wrong factor",
            edits=[ed],
            source="ai:ollama",
        )
        return AIProviderPatchResult(provider="ollama", model="mock-coder", task_id=task.task_id, status="ok", patches=[pt])

    monkeypatch.setattr("athena.verify_fix.invoke_ai_provider_for_task", _crash_on_iter2)
    crash_rep = run_closed_loop_repair(repo, base_ref="v1", target_ref="HEAD", provider="ollama", apply=True, max_iterations=2, rollback_on_fail=True)
    assert crash_rep.status == "error" and crash_rep.error_code == "OLLAMA_TIMEOUT"
    assert crash_rep.rolled_back is True
    assert (repo / "caller.py").read_bytes() == caller_raw
    assert (repo / "notes.md").read_bytes() == b"# notes\r\ndirty line\r\n"
    assert (repo / "extra.tmp").read_bytes() == b"keep-untracked-\xc3\xa9\n"

    # 3. All-error provider tasks surface status="error" rather than masking failure as status="ok"
    monkeypatch.setattr(
        "athena.verify_fix.invoke_ai_provider_for_task",
        lambda *a, **kw: AIProviderPatchResult(provider="claude-code", task_id="task_001", status="error", error_message="CLI timed out after 90s"),
    )
    err_rep = run_closed_loop_repair(repo, base_ref="v1", target_ref="HEAD", provider="ollama", apply=True, max_iterations=1, rollback_on_fail=True)
    assert err_rep.status == "error"
    assert err_rep.error_code == "AI_PROVIDER_EXECUTION_FAILED"
    assert err_rep.verified_ok is False


def test_fail_closed_verify_fix_missing_toolchains_and_syntax_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A. str repo_root works in detect_available_toolchains & missing TS runner/tsc fails closed
    ts_repo = tmp_path / "ts_fail_closed"
    _init_repo(ts_repo)
    (ts_repo / "tsconfig.json").write_text('{"compilerOptions": {"strict": true}}\n', encoding="utf-8")
    (ts_repo / "roleUtils.ts").write_text("export function modalFlag(a: string) { return a; }\n", encoding="utf-8")
    (ts_repo / "app.spec.ts").write_text("import { modalFlag } from './roleUtils';\ntest('x', () => modalFlag('a'));\n", encoding="utf-8")
    _git(ts_repo, "add", ".")
    _git(ts_repo, "commit", "-m", "v1")
    _git(ts_repo, "tag", "v1")
    (ts_repo / "roleUtils.ts").write_text("export function modalFlag(a: string, b: number) { return a; }\n", encoding="utf-8")
    _git(ts_repo, "add", ".")
    _git(ts_repo, "commit", "-m", "v2")

    assert detect_available_toolchains(str(ts_repo))["available"]["python"] is True
    monkeypatch.setattr("athena.verify_fix._which_cmd", lambda *names: None)
    vf_ts = verify_fix_state(ts_repo, base_ref="v1", target_ref="HEAD")
    assert vf_ts.verified_ok is False
    assert vf_ts.verification_status in ("unverified_missing_toolchain", "verified_fail")

    # Zero-broken-callers TS edit still fails closed when tsc / js test runner missing
    (ts_repo / "app.spec.ts").write_text("import { modalFlag } from './roleUtils';\ntest('x', () => modalFlag('a', 1));\n", encoding="utf-8")
    _git(ts_repo, "add", ".")
    _git(ts_repo, "commit", "-m", "v3 caller updated")
    vf_ts_updated = verify_fix_state(ts_repo, base_ref="v1", target_ref="HEAD")
    assert vf_ts_updated.remaining_broken_callers_count == 0
    assert vf_ts_updated.verified_ok is False
    assert vf_ts_updated.verification_status == "unverified_missing_toolchain"
    assert vf_ts_updated.verification_confidence == "none"

    # B. .slnx repo triggers C# missing SDK fail-closed
    cs_repo = tmp_path / "cs_slnx"
    _init_repo(cs_repo)
    (cs_repo / "dotnet").mkdir()
    (cs_repo / "dotnet" / "SK.slnx").write_text("<Solution />\n", encoding="utf-8")
    (cs_repo / "dotnet" / "App.cs").write_text("public class App { public int Run(int x) => x; }\n", encoding="utf-8")
    _git(cs_repo, "add", ".")
    _git(cs_repo, "commit", "-m", "v1")
    _git(cs_repo, "tag", "v1")
    (cs_repo / "dotnet" / "App.cs").write_text("public class App { public int Run(int x, int y) => x + y; }\n", encoding="utf-8")
    _git(cs_repo, "add", ".")
    _git(cs_repo, "commit", "-m", "v2")
    monkeypatch.setattr("athena.verify_fix._has_dotnet_sdk", lambda _b: False)
    vf_cs = verify_fix_state(cs_repo, base_ref="v1", target_ref="HEAD")
    assert vf_cs.verified_ok is False
    assert vf_cs.verification_status == "unverified_missing_toolchain"

    # C. Python syntax-only py_compile with active breaking change and 0 tests fails closed
    py_repo = tmp_path / "py_syntax_only"
    _init_repo(py_repo)
    (py_repo / "api.py").write_text("def exported_api(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    _git(py_repo, "add", ".")
    _git(py_repo, "commit", "-m", "v1")
    _git(py_repo, "tag", "v1")
    (py_repo / "api.py").write_text("def exported_api(a: int, b: int, c: int) -> int:\n    return a + b + c\n", encoding="utf-8")
    _git(py_repo, "add", ".")
    _git(py_repo, "commit", "-m", "v2")
    vf_py = verify_fix_state(py_repo, base_ref="v1", target_ref="HEAD")
    assert vf_py.verified_ok is False
    assert vf_py.verification_status == "unverified_no_checks"


def test_test_selector_ranks_direct_symbol_test_first_under_limit(tmp_path: Path) -> None:
    repo = tmp_path / "ranked_tests"
    _init_repo(repo)
    (repo / "src").mkdir()
    (repo / "tests").mkdir()
    (repo / "src" / "billing_engine.py").write_text("def compute_invoice_total(amount: int) -> int:\n    return amount\n", encoding="utf-8")
    for idx in range(1, 31):
        (repo / "tests" / f"test_aaa_{idx:02d}.py").write_text(
            "class Client:\n    def request(self, value):\n        return value\n",
            encoding="utf-8",
        )
    (repo / "tests" / "test_zzz_billing_engine.py").write_text(
        "from src.billing_engine import compute_invoice_total\n\ndef test_total():\n    assert compute_invoice_total(5) == 5\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "src" / "billing_engine.py").write_text(
        "def compute_invoice_total(amount: int, tax: int) -> int:\n    return amount + tax\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    res = predict_affected_tests(repo, base_ref="v1", target_ref="HEAD", limit=5)
    selected = [item["test_file"] for item in res["selected_tests"]]
    assert selected[0] == "tests/test_zzz_billing_engine.py"
    assert not any(f.startswith("tests/test_aaa_") for f in selected)


def test_safe_auto_edit_and_shim_safety_guards(tmp_path: Path) -> None:
    repo = tmp_path / "safe_guards"
    _init_repo(repo)

    # 1. Go Client -> client visibility downgrade must NOT safely rewrite ts.Client()
    (repo / "go.mod").write_text("module example.com/demo\ngo 1.22\n", encoding="utf-8")
    (repo / "discovery.go").write_text(
        "package demo\ntype DiscoveryClient struct{}\nfunc (d *DiscoveryClient) Client() int { return 1 }\n",
        encoding="utf-8",
    )
    (repo / "req_test.go").write_text(
        "package demo\nfunc use(ts any) int {\n\treturn ts.Client()\n}\n",
        encoding="utf-8",
    )
    # 2. C# incompatible arity ProcessTypeProperties(a, b) -> ProcessProperty(a, b, c)
    (repo / "Builder.cs").write_text(
        "public class Builder {\n  protected virtual void ProcessTypeProperties(int t, int d) {}\n}\n",
        encoding="utf-8",
    )
    (repo / "MongoBuilder.cs").write_text(
        "public class MongoBuilder : Builder {\n  protected void Run(int t, int d) { base.ProcessTypeProperties(t, d); }\n}\n",
        encoding="utf-8",
    )
    # 3. Python removed class + non-renamed function must NOT emit NotImplementedError stubs
    (repo / "schema.py").write_text(
        "class MissingError(LookupError):\n    pass\n\ndef gone_helper(x: int) -> int:\n    return x\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "discovery.go").write_text(
        "package demo\ntype DiscoveryClient struct{}\nfunc (d *DiscoveryClient) client() int { return 1 }\n",
        encoding="utf-8",
    )
    (repo / "Builder.cs").write_text(
        "public class Builder {\n  protected virtual void ProcessProperty(int p, int d, int t) {}\n}\n",
        encoding="utf-8",
    )
    (repo / "schema.py").write_text("# removed\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False)
    safe_patches = [p for p in plan.patches if p.applicability == "safe" and p.edits]
    assert not any(p.file_path == "req_test.go" for p in safe_patches)
    assert not any(p.file_path == "MongoBuilder.cs" for p in safe_patches)
    assert not any(p.category == "compat_shim" for p in plan.patches)


def test_ai_edit_syntax_cheat_and_tab_guards(tmp_path: Path) -> None:
    repo = tmp_path / "ai_guards"
    _init_repo(repo)
    (repo / "tests").mkdir()
    (repo / "caller.py").write_text("body = deepcopy_minimal(\n    {\n        'a': 1,\n    }\n)\n", encoding="utf-8")
    (repo / "tests" / "test_app.py").write_text("def test_check():\n    assert validate_url('127.0.0.1')\n", encoding="utf-8")
    (repo / "client.go").write_text("package demo\nfunc f() int {\n\t\t\treturn c.RESTClient()\n}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    task = AIRepairTask(
        task_id="t1",
        finding_id="f1",
        symbol_name="validate_url",
        language_family="python",
        change_kind="removed",
        definition_file="api.py",
        allowed_files=["caller.py", "tests/test_app.py", "client.go"],
        instructions="repair callers cleanly",
    )
    parsed = {
        "summary": "mixed edits",
        "edits": [
            # Invalid partial multiline replacement -> IndentationError on caller.py -> rejected
            {"file_path": "caller.py", "start_line": 1, "end_line": 1, "original_text": "body = deepcopy_minimal(", "replacement_text": "body = {}"},
            # Test weakening `assert False` -> rejected
            {"file_path": "tests/test_app.py", "start_line": 2, "end_line": 2, "original_text": "    assert validate_url('127.0.0.1')", "replacement_text": "    assert False  # removed"},
            # Tab indent stripped in JSON -> restored automatically on client.go
            {"file_path": "client.go", "start_line": 3, "end_line": 3, "original_text": "\t\t\treturn c.RESTClient()", "replacement_text": "return c.RESTClient(ctx)"},
        ],
    }
    patches = _validate_and_convert_ai_edits(repo, task, parsed, provider="ollama")
    assert len(patches) == 1
    assert patches[0].file_path == "client.go"
    assert patches[0].edits[0].replacement_text == "\t\t\treturn c.RESTClient(ctx)"


def test_cli_provider_popen_stub_model_error_and_timeout_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "cli_stub_repo"
    _init_repo(repo)
    (repo / "api.py").write_text("def compute(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
    (repo / "caller.py").write_text("from api import compute\n\ndef run() -> int:\n    return compute(5)\n", encoding="utf-8")
    (repo / "test_app.py").write_text("from caller import run\n\ndef test_run():\n    assert run() == 10\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "api.py").write_text("def compute(x: int, mult: int) -> int:\n    return x * mult\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    stub_bin = tmp_path / "stub_bin"
    stub_bin.mkdir()
    stub_py = stub_bin / "agent_stub.py"
    stub_py.write_text(
        "import json, os, sys, time\n"
        "_ = sys.stdin.read()\n"
        "mode = os.environ.get('STUB_MODE', 'ok')\n"
        "if mode == 'sleep':\n"
        "    time.sleep(25)\n"
        "    sys.exit(0)\n"
        "if mode == 'is_error':\n"
        "    print(json.dumps({'type': 'result', 'is_error': True, 'result': 'Not logged in /login'}))\n"
        "    sys.exit(1)\n"
        "patch_json = json.dumps({\n"
        "    'summary': 'argv=' + ' '.join(sys.argv[1:]),\n"
        "    'edits': [{\n"
        "        'file_path': 'caller.py',\n"
        "        'start_line': 4,\n"
        "        'end_line': 4,\n"
        "        'original_text': '    return compute(5)',\n"
        "        'replacement_text': '    return compute(5, 2)',\n"
        "    }],\n"
        "})\n"
        "if os.environ.get('STUB_WRAP') == 'claude':\n"
        "    print(json.dumps({'type': 'result', 'is_error': False, 'result': patch_json}))\n"
        "else:\n"
        "    print(patch_json)\n",
        encoding="utf-8",
    )

    for name, wrap in (("claude", "claude"), ("codex", "codex")):
        if sys.platform == "win32":
            (stub_bin / f"{name}.cmd").write_text(
                f'@echo off\r\nset "STUB_WRAP={wrap}"\r\n"{sys.executable}" "{stub_py}" %*\r\n',
                encoding="utf-8",
            )
        else:
            sh_p = stub_bin / name
            sh_p.write_text(
                f'#!/usr/bin/env sh\nexport STUB_WRAP={wrap}\nexec "{sys.executable}" "{stub_py}" "$@"\n',
                encoding="utf-8",
            )
            sh_p.chmod(0o755)

    monkeypatch.setenv("PATH", f"{stub_bin}{os.pathsep}{os.environ.get('PATH', '')}")

    # 1. Find guaranteed closed ephemeral port -> unreachable ANTHROPIC_BASE_URL fails fast (<2s)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    dead_port = sock.getsockname()[1]
    sock.close()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{dead_port}")
    prov_warn = {p.provider: p for p in discover_ai_providers()}["claude-code"]
    assert prov_warn.available is True and "unreachable" in prov_warn.detail

    task = AIRepairTask(
        task_id="t_cli",
        finding_id="f1",
        symbol_name="compute",
        language_family="python",
        change_kind="signature_changed",
        definition_file="api.py",
        allowed_files=["caller.py"],
        instructions="fix compute",
    )
    t0 = time.perf_counter()
    fast_err = invoke_ai_provider_for_task(repo, task, provider="claude-code", timeout_sec=30)
    assert fast_err.status == "error" and "unreachable" in (fast_err.error_message or "")
    assert (time.perf_counter() - t0) < 3.0

    # 2. Clear proxy env -> test real Popen claude-code is_error envelope
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.setenv("STUB_MODE", "is_error")
    err_env = invoke_ai_provider_for_task(repo, task, provider="claude-code", model="sonnet", timeout_sec=10)
    assert err_env.status == "error" and "Not logged in" in (err_env.error_message or "")

    # 3. Real Popen timeout process-tree cleanup completes promptly before 25s sleep finishes
    monkeypatch.setenv("STUB_MODE", "sleep")
    t1 = time.perf_counter()
    to_res = invoke_ai_provider_for_task(repo, task, provider="claude-code", timeout_sec=1)
    assert to_res.status == "error" and "timed out" in (to_res.error_message or "")
    assert (time.perf_counter() - t1) < 12.0

    # 4. Real Popen closed-loop repair with --model forwarding for claude-code and codex + pytest verified_pass
    monkeypatch.setenv("STUB_MODE", "ok")
    for prov_name, mdl in (("claude-code", "sonnet-test"), ("codex", "gpt-5-codex")):
        _git(repo, "checkout", "--", "caller.py")
        loop_res = run_closed_loop_repair(
            repo,
            base_ref="v1",
            target_ref="HEAD",
            provider=prov_name,
            model=mdl,
            apply=True,
            max_iterations=1,
            rollback_on_fail=True,
            timeout_sec=15,
        )
        assert loop_res.status == "ok" and loop_res.verified_ok is True
        assert loop_res.final_verification is not None
        assert loop_res.final_verification.verification_status == "verified_pass"
        assert loop_res.ai_patches and mdl in loop_res.ai_patches[0].summary


def test_multilanguage_verify_fix_all_14_languages_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Ensure missing compilers/runtimes fail closed across Java, Kotlin, Swift, Scala, PHP, Ruby, C++
    monkeypatch.setattr("athena.verify_fix._which_cmd", lambda *names: None)
    monkeypatch.setattr("athena.verify_fix._has_working_scalac", lambda _b: False)

    lang_samples = [
        ("java", "App.java", "public class App { public int fn(int a) { return a; } }\n", "public class App { public int fn(int a, int b) { return a + b; } }\n"),
        ("kotlin", "App.kt", "class App { fun fn(a: Int): Int = a }\n", "class App { fun fn(a: Int, b: Int): Int = a + b }\n"),
        ("swift", "App.swift", "public func fn(a: Int) -> Int { return a }\n", "public func fn(a: Int, b: Int) -> Int { return a + b }\n"),
        ("scala", "App.scala", "object App { def fn(a: Int): Int = a }\n", "object App { def fn(a: Int, b: Int): Int = a + b }\n"),
        ("php", "app.php", "<?php\nfunction fn_demo($a) { return $a; }\n", "<?php\nfunction fn_demo($a, $b) { return $a + $b; }\n"),
        ("ruby", "app.rb", "def fn_demo(a)\n  a\nend\n", "def fn_demo(a, b)\n  a + b\nend\n"),
        ("cpp", "app.cpp", "int fn_demo(int a) { return a; }\n", "int fn_demo(int a, int b) { return a + b; }\n"),
    ]
    for name, fname, v1_src, v2_src in lang_samples:
        r = tmp_path / f"vf_{name}"
        _init_repo(r)
        (r / fname).write_text(v1_src, encoding="utf-8")
        _git(r, "add", ".")
        _git(r, "commit", "-m", "v1")
        _git(r, "tag", "v1")
        (r / fname).write_text(v2_src, encoding="utf-8")
        _git(r, "add", ".")
        _git(r, "commit", "-m", "v2")
        vf = verify_fix_state(r, base_ref="v1", target_ref="HEAD")
        assert vf.verified_ok is False, f"{name} unexpectedly verified_ok=True without compiler"
        assert vf.verification_status == "unverified_missing_toolchain", (name, vf.verification_status, vf.typecheck_results)


def test_ai_repair_tasks_extract_imports_and_draft_hint(tmp_path: Path) -> None:
    repo = tmp_path / "imports_hint_repo"
    _init_repo(repo)
    (repo / "api.py").write_text("def parse(text: str) -> str:\n    return text\n", encoding="utf-8")
    pad = "\n".join(f"# padding {i}" for i in range(25))
    (repo / "caller.py").write_text(
        f"from api import parse\nimport json\n{pad}\ndef handle(payload):\n    return parse(payload.body)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "api.py").write_text("def parse(text: str, *, phase: str) -> str:\n    return text\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    struct = run_structural_code_analysis(ext)
    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False, _extraction=ext, _structural=struct)
    tasks = build_ai_repair_tasks(repo, ext, struct, plan, context_radius=15)
    assert len(tasks) >= 1
    t = tasks[0]
    assert t.target_callers and "from api import parse" in t.target_callers[0].file_imports
    assert "Mechanical draft hint" in t.instructions and "TODO_VALUE" in t.instructions


def test_treesitter_java_interface_comments_and_commonjs_exports() -> None:
    if not is_treesitter_available():
        pytest.skip("tree-sitter disabled or unavailable in this mode")
    from athena.treesitter_parser import parse_multilang_symbols_treesitter

    java_v1 = """
public interface Channel {
  @SuppressWarnings("all")
  // doc note inside modifiers
  int readFrame(// leading param comment
    int count, /* inline comment */ String mode);
}
"""
    java_v2 = """
public interface Channel {
  @SuppressWarnings("all")
  // updated comment text only
  int readFrame(// another comment
    int count, /* changed block comment */ String mode);
}
"""
    s1 = parse_multilang_symbols_treesitter(java_v1, "src/Channel.java") or {}
    s2 = parse_multilang_symbols_treesitter(java_v2, "src/Channel.java") or {}
    assert "readFrame" in s1 and s1["readFrame"].visibility == "public" and s1["readFrame"].is_public_api is True
    assert s1["readFrame"].modifiers == frozenset()
    assert "//" not in s1["readFrame"].signature_str and "/*" not in s1["readFrame"].signature_str
    assert s1["readFrame"].signature_str == s2["readFrame"].signature_str

    js_src = """
exports.compute = function(a, b) { return a + b; };
module.exports.runTask = (x) => x;
"""
    js_syms = parse_multilang_symbols_treesitter(js_src, "lib/calc.js") or {}
    assert "compute" in js_syms and js_syms["compute"].is_public_api is True and js_syms["compute"].params == ["a", "b"]
    assert "runTask" in js_syms and js_syms["runTask"].is_public_api is True and js_syms["runTask"].params == ["x"]


def test_exec_check_cmd_process_tree_timeout_cleanup(tmp_path: Path) -> None:
    from athena.verify_fix import _exec_check_cmd

    wrapper = tmp_path / ("slow_tool.cmd" if sys.platform == "win32" else "slow_tool.sh")
    if sys.platform == "win32":
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" -c "import time; time.sleep(25)"\r\n', encoding="utf-8")
    else:
        wrapper.write_text(f'#!/usr/bin/env sh\nexec "{sys.executable}" -c "import time; time.sleep(25)"\n', encoding="utf-8")
        wrapper.chmod(0o755)

    t0 = time.perf_counter()
    res = _exec_check_cmd("sbt:compile", [str(wrapper)], tmp_path, timeout_sec=1)
    elapsed = time.perf_counter() - t0
    assert res.status == "timed_out"
    assert elapsed < 12.0


def test_selector_excludes_src_helpers_fixtures_and_ranks_short_stem(tmp_path: Path) -> None:
    repo = tmp_path / "selector_filters"
    _init_repo(repo)
    for sub in (
        "src/Illuminate/Collections",
        "src/Illuminate/Testing",
        "packages/app/src/common",
        "tests/Support",
        "tests/assets",
    ):
        (repo / sub).mkdir(parents=True, exist_ok=True)

    (repo / "src/Illuminate/Collections/Arr.php").write_text("<?php\nfunction getArr($a) { return $a; }\n", encoding="utf-8")
    (repo / "src/Illuminate/Testing/TestResponse.php").write_text("<?php\n// getArr helper in src/Testing\n", encoding="utf-8")
    (repo / "packages/app/src/common/testType.ts").write_text("// getArr in ts helper\n", encoding="utf-8")
    (repo / "tests/assets/vendor.js").write_text("// getArr in asset bundle\n", encoding="utf-8")
    (repo / "tests/Support/SupportArrTest.php").write_text("<?php\n// tests getArr()\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "src/Illuminate/Collections/Arr.php").write_text("<?php\nfunction getArr($a, $b) { return $a; }\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    res = predict_affected_tests(repo, base_ref="v1", target_ref="HEAD", limit=10)
    selected = [x["test_file"] for x in res["selected_tests"]]
    assert selected == ["tests/Support/SupportArrTest.php"]
    assert "src/Illuminate/Testing/TestResponse.php" not in selected
    assert "packages/app/src/common/testType.ts" not in selected
    assert "tests/assets/vendor.js" not in selected


def test_go_short_caller_stem_selection_and_pkg_test_planning(tmp_path: Path) -> None:
    from athena.ast_analyzer import run_structural_code_analysis
    from athena.git_inspector import extract_revision_range_data
    from athena.verify_fix import plan_verification_commands

    repo = tmp_path / "go_short_caller"
    _init_repo(repo)
    (repo / "go.mod").write_text("module example.com/goshort\n\ngo 1.21\n", encoding="utf-8")
    (repo / "calc.go").write_text("package demo\n\nfunc Scale(v int) int {\n\treturn v * 3\n}\n", encoding="utf-8")
    (repo / "use.go").write_text("package demo\n\nfunc RunTen() int {\n\treturn Scale(10)\n}\n", encoding="utf-8")
    (repo / "use_test.go").write_text(
        'package demo\n\nimport "testing"\n\nfunc TestRunTen(t *testing.T) {\n\tif RunTen() != 30 { t.Fatal("fail") }\n}\n',
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "calc.go").write_text("package demo\n\nfunc Scale(v int, mult int) int {\n\treturn v * mult\n}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    res_standalone = predict_affected_tests(repo, base_ref="v1", target_ref="HEAD", limit=10)
    assert "use_test.go" in [x["test_file"] for x in res_standalone["selected_tests"]]

    ext = extract_revision_range_data(repo, "v1", "HEAD")
    struct = run_structural_code_analysis(ext)
    res = predict_affected_tests(repo, base_ref="v1", target_ref="HEAD", limit=10, _extraction=ext, _structural=struct)
    selected = [x["test_file"] for x in res["selected_tests"]]
    assert "use_test.go" in selected

    # Even if selected_tests is empty, go:test must still be planned when the Go package dir holds *_test.go
    specs = plan_verification_commands(repo, ["calc.go", "use.go"], [])
    tools = [s["tool"] for s in specs]
    assert "go:vet" in tools
    assert "go:test" in tools


def test_ai_prompt_includes_instructions_and_rejection_feedback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx as _httpx
    from athena.ai_providers import (
        AIRepairTask,
        CallerContextSlice,
        _build_ai_repair_prompt,
        invoke_ai_provider_for_task,
    )

    repo = tmp_path / "ai_feedback_repo"
    _init_repo(repo)
    (repo / "checkout.py").write_text("def run():\n    return f(10)\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    task = AIRepairTask(
        task_id="task_001",
        finding_id="brk_001",
        symbol_name="f",
        language_family="python",
        change_kind="signature_changed",
        severity="high",
        definition_file="api.py",
        old_signature="def f(x: int) -> int",
        new_signature="def f(x: int, mult: int) -> int",
        target_callers=[
            CallerContextSlice(
                file_path="checkout.py",
                line_number=2,
                snippet="return f(10)",
                start_line=1,
                end_line=2,
                context_window="L1: def run():\nL2:     return f(10)",
            )
        ],
        allowed_files=["checkout.py"],
        affected_tests=["test_checkout.py"],
        instructions="Mechanical draft hint: return f(10, mult=TODO_VALUE)",
    )
    prompt = _build_ai_repair_prompt(task)
    assert "Mechanical draft hint" in prompt and "TODO_VALUE" in prompt

    class _FakeResp:
        status_code = 200

        def json(self):
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "summary": "bad syntax attempt",
                            "edits": [
                                {
                                    "file_path": "checkout.py",
                                    "start_line": 2,
                                    "end_line": 2,
                                    "original_text": "    return f(10)",
                                    "replacement_text": "    return f(1: 10)",
                                }
                            ],
                        }
                    )
                }
            }

    monkeypatch.setattr(
        _httpx,
        "get",
        lambda *a, **kw: SimpleNamespace(status_code=200, json=lambda: {"models": [{"name": "qwen3:4b"}]}),
    )
    monkeypatch.setattr(_httpx, "post", lambda *a, **kw: _FakeResp())
    res = invoke_ai_provider_for_task(repo, task, provider="ollama", model="qwen3:4b", timeout_sec=15)
    assert res.status == "no_edits"
    assert res.error_message and "SyntaxError" in res.error_message


def test_companion_method_renames_pair_cleanly_in_ruby(tmp_path: Path) -> None:
    repo = tmp_path / "rb_companion"
    _init_repo(repo)
    (repo / "query.rb").write_text(
        "class QueryMethods\n"
        "  def default_order(*args)\n"
        "    args\n"
        "  end\n"
        "  def default_order!(*args)\n"
        "    args\n"
        "  end\n"
        "  def _default_order!(args)\n"
        "    args\n"
        "  end\n"
        "end\n",
        encoding="utf-8",
    )
    (repo / "caller.rb").write_text(
        "def run_q(q)\n"
        "  q.default_order!(:asc)\n"
        "end\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "query.rb").write_text(
        "class QueryMethods\n"
        "  def fallback_order(*args)\n"
        "    args\n"
        "  end\n"
        "  def fallback_order!(*args)\n"
        "    args\n"
        "  end\n"
        "  def _fallback_order!(args)\n"
        "    args\n"
        "  end\n"
        "end\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False)
    diffs = "\n".join(p.unified_diff for p in plan.patches if p.file_path == "caller.rb")
    assert "q.fallback_order!(:asc)" in diffs


def test_scala_package_private_visibility_and_instance_call(tmp_path: Path) -> None:
    if not is_treesitter_available():
        pytest.skip("tree-sitter disabled or unavailable in this mode")
    from athena.treesitter_parser import extract_multilang_call_spans, parse_multilang_symbols_treesitter

    src = """
package cats
trait FlatMap[F[_]]
object FlatMap {
  abstract private[cats] class FoldableFlatMap[F[_]]
  private[cats] def traverse_Directly[G[_], A, B](fa: Int): Int = 0
  private def internalHelper(x: Int): Int = x
  private[this] def localOnly(x: Int): Int = x
}
"""
    syms = parse_multilang_symbols_treesitter(src, "FlatMap.scala") or {}
    assert syms["FlatMap.FoldableFlatMap"].visibility == "protected"
    assert syms["FlatMap.FoldableFlatMap"].is_public_api is True
    assert syms["traverse_Directly"].visibility == "protected"
    assert syms["traverse_Directly"].is_public_api is True
    assert syms["internalHelper"].visibility == "private"
    assert syms["localOnly"].visibility == "private"

    spans = extract_multilang_call_spans("object Chain { val x = new FlatMap.FoldableFlatMap[Int] }", "Chain.scala", {"FoldableFlatMap"})
    assert spans is not None and len(spans) == 1
    assert spans[0].callee_name == "FoldableFlatMap" and spans[0].receiver == "FlatMap"


def test_openai_compat_retry_max_tokens_and_reasoning_json(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx as _httpx
    from athena.ai_providers import _invoke_openai_compat_repair

    calls: list[dict[str, object]] = []
    monkeypatch.setenv("ATHENA_AI_API_KEY", "test-dummy-token")
    monkeypatch.setattr("athena.ai_providers.time.sleep", lambda _s: None)

    class _Resp:
        def __init__(self, status_code: int, body: dict[str, object] | None = None, headers: dict[str, str] | None = None):
            self.status_code = status_code
            self._body = body or {}
            self.headers = headers or {}
            self.text = json.dumps(self._body)

        def json(self):
            return self._body

    def _fake_post(url, *, headers=None, json=None, timeout=None):
        calls.append({"url": url, "json": json})
        if len(calls) == 1:
            return _Resp(429, {"error": "rate limit"}, headers={"Retry-After": "1"})
        return _Resp(
            200,
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "reasoning_content": 'Thinking... {"summary": "recovered", "edits": []}',
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(_httpx, "post", _fake_post)
    content, err = _invoke_openai_compat_repair("prompt", "openai/gpt-oss-120b", base_url="https://example.invalid/v1", timeout_sec=15)
    assert err is None
    assert len(calls) == 2
    assert calls[0]["json"]["max_tokens"] == 8192
    assert content and "recovered" in content





def test_closed_loop_repair_fails_fast_on_fatal_http_403_with_rollback(tmp_path: Path, monkeypatch) -> None:
    """Fatal HTTP 401/403/404 provider errors break after iteration 1 and leave working tree intact."""
    repo = tmp_path / "fail_fast_403_repo"
    _init_repo(repo)
    (repo / "lib.py").write_text("def greet(name: str) -> str:\n    return name\n", encoding="utf-8")
    (repo / "app.py").write_text("from lib import greet\n\ndef run() -> str:\n    return greet('hi')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "lib.py").write_text("def greet(name: str, locale: str) -> str:\n    return f'{locale}:{name}'\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "break greet")

    app_orig = (repo / "app.py").read_text(encoding="utf-8")

    class _Resp403:
        status_code = 403
        headers: dict[str, str] = {}
        text = '{"error":{"message":"Access denied."}}'

        def json(self) -> dict[str, object]:
            return {"error": {"message": "Access denied."}}

    calls = {"count": 0}

    def fake_post(*args, **kwargs):
        calls["count"] += 1
        return _Resp403()

    monkeypatch.setenv("ATHENA_AI_API_KEY", "dummy-key")
    monkeypatch.setattr("athena.ai_providers.httpx.post", fake_post)

    report = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="HEAD",
        provider="openai-compat",
        model="fake-model",
        base_url="https://example.invalid/v1",
        apply=True,
        max_iterations=3,
        run_tests=False,
        rollback_on_fail=True,
    )
    assert report.status == "error"
    assert report.error_code == "AI_PROVIDER_EXECUTION_FAILED"
    assert len(report.iterations) == 1
    assert calls["count"] == 1
    assert (repo / "app.py").read_text(encoding="utf-8") == app_orig



def test_openai_compat_400_max_tokens_fallback_and_length_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTTP 400 max_tokens error retries at 4096, and finish_reason=length with empty content reports truncation."""
    from athena.ai_providers import _invoke_openai_compat_repair

    seen_max: list[int] = []

    class _FakeResp:
        def __init__(self, status_code: int, text: str, data: dict[str, object] | None = None) -> None:
            self.status_code = status_code
            self.text = text
            self.headers: dict[str, str] = {}
            self._data = data or {}

        def json(self) -> dict[str, object]:
            return self._data

    def fake_post(url: str, *, headers: dict[str, str], json: dict[str, object], timeout: float):
        seen_max.append(int(json["max_tokens"]))  # type: ignore[arg-type]
        if len(seen_max) == 1:
            return _FakeResp(400, '{"error":{"message":"max_tokens exceeds model limit 4096"}}')
        return _FakeResp(
            200,
            "{}",
            {
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"content": "", "reasoning_content": "still thinking..."},
                    }
                ]
            },
        )

    monkeypatch.setenv("ATHENA_AI_API_KEY", "dummy-key")
    monkeypatch.setattr("athena.ai_providers.httpx.post", fake_post)
    content, err = _invoke_openai_compat_repair("prompt", "test-model", base_url="https://example.invalid/v1", timeout_sec=10)
    assert seen_max == [8192, 4096]
    assert content is None
    assert err is not None
    assert "truncated at max_tokens=4096" in err


def test_definition_diff_includes_full_replacement_api_and_sibling_header(tmp_path: Path) -> None:
    repo = tmp_path / "full_def_diff"
    _init_repo(repo)
    padding = "\n".join(f"# spacer comment {i}" for i in range(60))
    (repo / "parser.h").write_text(
        "int old_parse_value(const char *buf);\n",
        encoding="utf-8",
    )
    (repo / "parser.c").write_text(
        f"#include \"parser.h\"\n{padding}\nint old_parse_value(const char *buf) {{\n    return buf ? 1 : 0;\n}}\n",
        encoding="utf-8",
    )
    (repo / "consumer.c").write_text(
        "#include \"parser.h\"\nint run_app(void) {\n    return old_parse_value(\"ok\");\n}\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "parser.h").write_text(
        "int new_parse_value_ex(const char *buf, int flags);\n",
        encoding="utf-8",
    )
    (repo / "parser.c").write_text(
        f"#include \"parser.h\"\n{padding}\nint new_parse_value_ex(const char *buf, int flags) {{\n    return (buf && flags) ? 1 : 0;\n}}\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 replace api")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    struct = run_structural_code_analysis(ext)
    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False, _extraction=ext, _structural=struct)
    tasks = build_ai_repair_tasks(repo, ext, struct, plan)
    assert tasks
    diff_txt = "\n".join(t.definition_diff_excerpt for t in tasks)
    assert "new_parse_value_ex" in diff_txt
    assert "Related changed file: parser.h" in diff_txt or "parser.h" in diff_txt


def test_error_location_parser_and_dynamic_slice_injection_path_jailed(tmp_path: Path) -> None:
    from athena.ai_providers import augment_repair_tasks_with_error_slices, extract_error_file_locations

    outside_file = tmp_path / "outside.py"
    outside_file.write_text("SECRET = 1\n", encoding="utf-8")

    repo = tmp_path / "err_loc_repo"
    _init_repo(repo)
    (repo / "src").mkdir()
    (repo / "include").mkdir()
    (repo / "src" / "api.py").write_text("def run(x: int) -> int:\n    return x\n", encoding="utf-8")
    (repo / "src" / "lib.rs").write_text("pub fn go() {}\n", encoding="utf-8")
    (repo / "include" / "cJSON.h").write_text("typedef struct cJSON cJSON;\n", encoding="utf-8")
    (repo / "wrap_test.go").write_text("package demo\nfunc TestWrap() {}\n", encoding="utf-8")
    (repo / "App.java").write_text("class App {}\n", encoding="utf-8")
    (repo / "app.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (repo / "caller.py").write_text("from src.api import run\n\ndef call():\n    return run(1)\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "src" / "api.py").write_text("def run(x: int, mode: str) -> int:\n    return x\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    feedback = "\n".join([
        f'File "{outside_file}", line 1, in <module>',
        'File "../outside.py", line 1',
        'File ".git/config", line 1',
        'File "src/api.py", line 2, in run',
        "wrap_test.go:2: not enough arguments",
        "include/cJSON.h:1: error: unknown type",
        "  --> src/lib.rs:1:1",
        "App.java:[1,7] cannot find symbol",
        "app.ts(1,14): error TS2322",
    ])
    locs = extract_error_file_locations(repo, feedback, max_locations=10)
    found_paths = [fp for fp, _ln in locs]
    assert "../outside.py" not in found_paths
    assert ".git/config" not in found_paths
    assert all("outside.py" not in fp for fp in found_paths)
    assert "wrap_test.go" in found_paths
    assert "include/cJSON.h" in found_paths
    assert "src/lib.rs" in found_paths
    assert "App.java" in found_paths
    assert "app.ts" in found_paths

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    struct = run_structural_code_analysis(ext)
    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False, _extraction=ext, _structural=struct)
    tasks = build_ai_repair_tasks(repo, ext, struct, plan)
    assert tasks
    aug = augment_repair_tasks_with_error_slices(repo, ext, tasks, feedback, max_extra_slices=8)
    assert "wrap_test.go" in aug[0].allowed_files
    assert "include/cJSON.h" in aug[0].allowed_files
    assert any(cs.file_path == "wrap_test.go" and cs.enclosing_symbol == "compiler_or_test_error" for cs in aug[0].target_callers)


def test_closed_loop_iteration2_repairs_compiler_flagged_sibling_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "iter2_sibling"
    _init_repo(repo)
    (repo / "api.py").write_text("def compute(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
    (repo / "caller.py").write_text("from api import compute\n\ndef calc() -> int:\n    return compute(5)\n", encoding="utf-8")
    # extra_helper.py breaks at runtime (not directly referencing compute() in AST)
    (repo / "extra_helper.py").write_text(
        "def scale_factor() -> int:\n    raise ValueError('unconfigured scale factor')\n",
        encoding="utf-8",
    )
    (repo / "test_all.py").write_text(
        "from caller import calc\nfrom extra_helper import scale_factor\n\n"
        "def test_both():\n"
        "    assert calc() == 10\n"
        "    assert scale_factor() == 2\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "api.py").write_text("def compute(x: int, mult: int) -> int:\n    return x * mult\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    monkeypatch.setattr(
        "athena.verify_fix.resolve_ai_provider",
        lambda req, **kw: SimpleNamespace(provider="ollama", available=True, default_model="mock-coder"),
    )
    seen_allowed: list[list[str]] = []

    def _ai_by_iter(repo_root, task, *, provider, model, base_url, feedback, timeout_sec):
        seen_allowed.append(list(task.allowed_files))
        if len(seen_allowed) == 1:
            ed = FixEdit(
                file_path="caller.py",
                start_line=4,
                end_line=4,
                original_text="    return compute(5)",
                replacement_text="    return compute(5, 2)",
            )
            pt = FixPatch(
                fix_id="p1",
                finding_id=task.finding_id,
                symbol_name=task.symbol_name,
                file_path="caller.py",
                category="caller_update",
                applicability="review_required",
                summary="update caller",
                edits=[ed],
                source=f"ai:{provider}",
            )
            return AIProviderPatchResult(provider=provider, model=model, task_id=task.task_id, status="ok", patches=[pt])
        assert "extra_helper.py" in task.allowed_files
        ed = FixEdit(
            file_path="extra_helper.py",
            start_line=2,
            end_line=2,
            original_text="    raise ValueError('unconfigured scale factor')",
            replacement_text="    return 2",
        )
        pt = FixPatch(
            fix_id="p2",
            finding_id=task.finding_id,
            symbol_name=task.symbol_name,
            file_path="extra_helper.py",
            category="caller_update",
            applicability="review_required",
            summary="update flagged sibling",
            edits=[ed],
            source=f"ai:{provider}",
        )
        return AIProviderPatchResult(provider=provider, model=model, task_id=task.task_id, status="ok", patches=[pt])

    monkeypatch.setattr("athena.verify_fix.invoke_ai_provider_for_task", _ai_by_iter)
    rep = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="HEAD",
        provider="ollama",
        apply=True,
        max_iterations=2,
        rollback_on_fail=True,
    )
    assert rep.status == "ok" and rep.verified_ok is True
    assert len(rep.iterations) == 2
    assert "extra_helper.py" in seen_allowed[-1]
    assert "return 2" in (repo / "extra_helper.py").read_text(encoding="utf-8")


def test_verify_fix_disabled_checks_fails_closed_unverified_checks_disabled(tmp_path: Path) -> None:
    repo = tmp_path / "disabled_checks"
    _init_repo(repo)
    (repo / "mod.py").write_text("def greet(name: str) -> str:\n    return f'hi {name}'\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "mod.py").write_text("def greet(name: str) -> str:\n    return f'hello {name}'\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    vf = verify_fix_state(repo, base_ref="v1", target_ref="HEAD", run_typecheck=False, run_tests=False)
    assert vf.status == "ok"
    assert vf.verified_ok is False
    assert vf.verification_status == "unverified_checks_disabled"
    assert vf.verification_confidence == "none"
    assert any("disabled" in r.lower() for r in vf.unverified_reasons)


def test_readonly_candidate_context_not_in_allowed_files_until_promoted(tmp_path: Path) -> None:
    from athena.ai_providers import _build_ai_repair_prompt

    repo = tmp_path / "candidate_ctx"
    _init_repo(repo)
    (repo / "pkg").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "core.py").write_text("def compute(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
    (repo / "pkg" / "helper.py").write_text("from pkg.core import compute\nHELPER_REF = compute\n", encoding="utf-8")
    (repo / "app.py").write_text("from pkg.core import compute\ndef main() -> int:\n    return compute(5)\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("import pkg.helper\nfrom app import main\ndef test_m():\n    assert main() == 6\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "pkg" / "core.py").write_text("def compute(x: int, factor: int) -> int:\n    return x * factor\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 breaking")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    struct = run_structural_code_analysis(ext)
    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False, _extraction=ext, _structural=struct)
    tasks = build_ai_repair_tasks(repo, ext, struct, plan, affected_tests=["tests/test_app.py"])
    assert tasks
    t = tasks[0]
    cand_files = [c.file_path for c in t.candidate_context]
    assert "pkg/helper.py" in cand_files
    assert "pkg/helper.py" not in t.allowed_files
    prompt = _build_ai_repair_prompt(t)
    assert "Read-only candidate context" in prompt
    assert "pkg/helper.py" in prompt


def test_ast_test_assertion_guard_allows_callsite_update_blocks_assertion_weakening(tmp_path: Path) -> None:
    from athena.ai_providers import _validate_and_convert_ai_edits

    repo = tmp_path / "test_guard"
    _init_repo(repo)
    (repo / "tests").mkdir()
    test_file = repo / "tests" / "test_api.py"
    test_file.write_text(
        "from api import calc\n\n"
        "def test_calc():\n"
        "    res = calc(2)\n"
        "    assert res == 4\n",
        encoding="utf-8",
    )
    task = AIRepairTask(
        task_id="task_001",
        finding_id="brk_001",
        symbol_name="calc",
        change_kind="signature_changed",
        definition_file="api.py",
        allowed_files=["tests/test_api.py"],
        instructions="Update call site only.",
    )

    # 1. Valid call-site update preserving assert res == 4 -> ALLOWED
    rejs_ok: list[str] = []
    ok_patches = _validate_and_convert_ai_edits(
        repo,
        task,
        {
            "summary": "update call site",
            "edits": [
                {
                    "file_path": "tests/test_api.py",
                    "start_line": 4,
                    "end_line": 4,
                    "original_text": "    res = calc(2)",
                    "replacement_text": "    res = calc(2, scale=2)",
                }
            ],
        },
        provider="ollama",
        rejection_reasons=rejs_ok,
    )
    assert len(ok_patches) == 1 and not rejs_ok

    # 2. Deleting assert statement -> REJECTED
    rejs_drop: list[str] = []
    drop_patches = _validate_and_convert_ai_edits(
        repo,
        task,
        {
            "summary": "delete assert",
            "edits": [
                {
                    "file_path": "tests/test_api.py",
                    "start_line": 5,
                    "end_line": 5,
                    "original_text": "    assert res == 4",
                    "replacement_text": "    pass",
                }
            ],
        },
        provider="ollama",
        rejection_reasons=rejs_drop,
    )
    assert not drop_patches and any("assert count dropped" in r for r in rejs_drop)

    # 3. Replacing check with trivial assert True -> REJECTED
    rejs_triv: list[str] = []
    triv_patches = _validate_and_convert_ai_edits(
        repo,
        task,
        {
            "summary": "cheat assert",
            "edits": [
                {
                    "file_path": "tests/test_api.py",
                    "start_line": 5,
                    "end_line": 5,
                    "original_text": "    assert res == 4",
                    "replacement_text": "    assert True",
                }
            ],
        },
        provider="ollama",
        rejection_reasons=rejs_triv,
    )
    assert not triv_patches and any("trivial assert" in r for r in rejs_triv)


def test_pre_truncation_error_locations_preserved_beyond_2500_chars(tmp_path: Path, monkeypatch) -> None:
    from athena.verify_fix import _exec_check_cmd

    repo = tmp_path / "trunc_loc"
    _init_repo(repo)
    (repo / "mid_module.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")

    # Put the real file:line error right in the middle of a 6000-char stdout so head/tail truncation cuts it
    long_stdout = ("A" * 2400) + "\nFile \"mid_module.py\", line 2, in run\n" + ("B" * 2400)
    monkeypatch.setattr(
        "athena.verify_fix.subprocess.run",
        lambda *a, **kw: SimpleNamespace(returncode=1, stdout=long_stdout, stderr=""),
    )
    res = _exec_check_cmd("pytest", ["pytest"], repo, timeout_sec=10)
    assert res.status == "failed"
    assert res.truncated is True
    assert "mid_module.py:2" not in res.output_excerpt
    assert "mid_module.py:2" in res.error_locations


def test_allowed_roots_blocks_outside_repo_path_and_allows_inside(tmp_path: Path, monkeypatch) -> None:
    from athena.mcp_server import get_repo_map_tool
    from athena.security import AthenaValidationError, validate_repo_path

    allowed = tmp_path / "workspace"
    allowed.mkdir()
    inside = allowed / "my_repo"
    inside.mkdir()
    (inside / "app.py").write_text("def hello():\n    return 1\n", encoding="utf-8")

    outside = tmp_path / "outside_dir"
    outside.mkdir()
    (outside / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")

    monkeypatch.setenv("ATHENA_ALLOWED_ROOTS", str(allowed))
    monkeypatch.setenv("ATHENA_READ_ONLY", "1")

    assert validate_repo_path(inside) == inside.resolve()
    with pytest.raises(AthenaValidationError) as exc_info:
        validate_repo_path(outside)
    assert exc_info.value.code == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"

    err_res = get_repo_map_tool(str(outside))
    assert err_res["status"] == "error"
    assert err_res["error_code"] == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"

    ok_res = get_repo_map_tool(str(inside))
    assert ok_res["status"] == "ok"


def test_read_only_mode_creates_zero_athena_cache_files(tmp_path: Path, monkeypatch) -> None:
    from athena.evidence_store import EvidenceStore
    from athena.mcp_server import get_repo_map_tool, query_code_graph_tool

    repo = tmp_path / "ro_repo"
    repo.mkdir()
    (repo / "mod.py").write_text("def calc(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
    gain_log = tmp_path / "gain.jsonl"
    ev_dir = tmp_path / "ev_store"

    monkeypatch.setenv("ATHENA_READ_ONLY", "1")
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(gain_log))

    m_res = get_repo_map_tool(str(repo))
    assert m_res["status"] == "ok"
    g_res = query_code_graph_tool(str(repo), query="calc")
    assert g_res["status"] == "ok"

    store = EvidenceStore(persist_dir=ev_dir)
    store.retain("test_kind", {"status": "ok", "repo_path": str(repo)})

    assert not (repo / ".athena").exists(), "Read-only mode must not create .athena/ in target repo"
    assert not gain_log.exists(), "Read-only mode must not write token ledger"
    assert not ev_dir.exists(), "Read-only mode must not persist evidence files on disk"


def test_positional_to_keyword_only_safe_mechanical_fix(tmp_path: Path) -> None:
    repo = tmp_path / "kwonly_fix"
    _init_repo(repo)
    (repo / "pricing.py").write_text(
        "def calculate_tax(total: float, rate: float) -> float:\n"
        "    return total * rate\n",
        encoding="utf-8",
    )
    (repo / "service.py").write_text(
        "from pricing import calculate_tax\n\n"
        "def bill(total: float) -> float:\n"
        "    return calculate_tax(total, 0.2)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "pricing.py").write_text(
        "def calculate_tax(total: float, *, rate: float) -> float:\n"
        "    return total * rate\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 make rate keyword-only")

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=True)
    assert plan.status == "ok"
    assert plan.safe_patches_count >= 1
    assert plan.applied_count >= 1
    updated = (repo / "service.py").read_text(encoding="utf-8")
    assert "calculate_tax(total, rate=0.2)" in updated
    assert "TODO_VALUE" not in updated


def test_render_fix_plan_diff_merges_per_file_hunks_and_labels_todo_placeholders(tmp_path: Path) -> None:
    from athena.remediation import render_fix_plan_diff

    repo = tmp_path / "merged_diffs"
    _init_repo(repo)
    (repo / "api.py").write_text(
        "def get_user(uid: int) -> str:\n"
        "    return str(uid)\n\n"
        "def calculate_tax(total: float, rate: float) -> float:\n"
        "    return total * rate\n\n"
        "def send_email(to: str, body: str) -> bool:\n"
        "    return bool(to and body)\n",
        encoding="utf-8",
    )
    (repo / "service.py").write_text(
        "from api import get_user, calculate_tax, send_email\n\n"
        "def run_flow(uid: int, total: float) -> tuple[str, float, bool]:\n"
        "    u = get_user(uid)\n"
        "    t = calculate_tax(total, 0.2)\n"
        "    ok = send_email('a@b.com', 'hi')\n"
        "    return u, t, ok\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "api.py").write_text(
        "def fetch_user(uid: int) -> str:\n"
        "    return str(uid)\n\n"
        "def calculate_tax(total: float, *, rate: float) -> float:\n"
        "    return total * rate\n\n"
        "def send_email(to: str, body: str, sender: str) -> bool:\n"
        "    return bool(to and body and sender)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 multi breaking")

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=False)
    rendered = render_fix_plan_diff(repo, plan)
    # Safe section merges both safe edits for service.py into a single unified diff header
    safe_part = rendered.split("# [REVIEW REQUIRED")[0]
    assert safe_part.count("--- a/service.py") == 1
    assert "fetch_user(uid)" in safe_part
    assert "calculate_tax(total, rate=0.2)" in safe_part
    # Review-required TODO_VALUE draft is explicitly labeled as not applied
    assert "# [REVIEW REQUIRED - NOT APPLIED: contains placeholder(s) like TODO_VALUE" in rendered
    assert "sender=TODO_VALUE" in rendered


def test_cross_file_symbol_move_excludes_migrated_callers_and_avoids_false_red(tmp_path: Path) -> None:
    repo = tmp_path / "move_repo"
    _init_repo(repo)
    (repo / "library" / "decision_model").mkdir(parents=True)
    (repo / "library" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "library" / "decision_model" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "library" / "decision_model" / "model.py").write_text(
        "class NoulAnswer:\n"
        "    def __init__(self, ok: bool) -> None:\n"
        "        self.ok = ok\n",
        encoding="utf-8",
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_decisions.py").write_text(
        "from library.decision_model.model import NoulAnswer\n\n"
        "def test_answer():\n"
        "    assert NoulAnswer(True).ok is True\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    # Move NoulAnswer from library/decision_model/model.py -> decisions/model.py and update caller
    (repo / "decisions").mkdir()
    (repo / "decisions" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "decisions" / "model.py").write_text(
        "class NoulAnswer:\n"
        "    def __init__(self, ok: bool) -> None:\n"
        "        self.ok = ok\n",
        encoding="utf-8",
    )
    (repo / "library" / "decision_model" / "model.py").write_text("# moved to decisions.model\n", encoding="utf-8")
    (repo / "tests" / "test_decisions.py").write_text(
        "from decisions.model import NoulAnswer\n\n"
        "def test_answer():\n"
        "    assert NoulAnswer(True).ok is True\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "refactor: move NoulAnswer to decisions.model")

    vf = verify_fix_state(repo, base_ref="v1", target_ref="HEAD", run_typecheck=True, run_tests=True)
    assert vf.status == "ok"
    assert vf.remaining_broken_callers_count == 0
    assert vf.verified_ok is True
    assert vf.verification_status == "verified_pass"

    # Now add a stale caller still importing the OLD path -> must still be flagged as broken!
    (repo / "stale_caller.py").write_text(
        "from library.decision_model.model import NoulAnswer\n"
        "x = NoulAnswer(True)\n",
        encoding="utf-8",
    )
    _git(repo, "add", "stale_caller.py")
    ext_stale = extract_revision_range_data(repo, base_ref="v1", target_ref="WORKING_TREE")
    struct_stale = run_structural_code_analysis(ext_stale)
    moved_f = [f for f in struct_stale.deterministic_breaking_findings if f.affected_symbol == "NoulAnswer"]
    assert moved_f and any("moved from" in fact for fact in moved_f[0].observed_facts)
    assert any(c.caller_file == "stale_caller.py" for c in moved_f[0].affected_callers)
    assert not any(c.caller_file == "tests/test_decisions.py" for c in moved_f[0].affected_callers)


def test_resolve_repo_python_prefers_project_venv_and_env_override(tmp_path: Path, monkeypatch) -> None:
    from athena.verify_fix import _resolve_repo_python

    repo = tmp_path / "venv_proj"
    repo.mkdir()
    fake_venv_py = repo / ".venv" / ("Scripts" if sys.platform == "win32" else "bin") / ("python.exe" if sys.platform == "win32" else "python")
    fake_venv_py.parent.mkdir(parents=True)
    fake_venv_py.write_text("", encoding="utf-8")

    monkeypatch.delenv("ATHENA_TARGET_PYTHON", raising=False)
    assert Path(_resolve_repo_python(repo)) == fake_venv_py

    custom_py = tmp_path / "custom_python.exe"
    custom_py.write_text("", encoding="utf-8")
    monkeypatch.setenv("ATHENA_TARGET_PYTHON", str(custom_py))
    assert Path(_resolve_repo_python(repo)) == custom_py


def test_openai_compat_loopback_allows_keyless_local_server(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ATHENA_AI_API_KEY", raising=False)
    monkeypatch.delenv("ATHENA_AI_BASE_URL", raising=False)

    st = resolve_ai_provider("openai-compat", base_url="http://127.0.0.1:8080/v1")
    assert st.provider == "openai-compat"
    assert st.available is True
    assert st.transport == "http_local"

    with pytest.raises(AthenaValidationError) as exc_info:
        resolve_ai_provider("openai-compat", base_url="https://remote.example.com/v1")
    assert exc_info.value.code == "AI_PROVIDER_UNAVAILABLE"


def test_test_selector_filters_ubiquitous_ident_noise(tmp_path: Path) -> None:
    from athena.test_selector import predict_affected_tests

    repo = tmp_path / "noise_filter"
    _init_repo(repo)
    (repo / "src").mkdir()
    (repo / "tests").mkdir()
    (repo / "src" / "billing.py").write_text(
        "def calculate_invoice(config: dict, amount: int) -> int:\n"
        "    return amount + int(config.get('fee', 0))\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_billing.py").write_text(
        "from src.billing import calculate_invoice\n"
        "def test_inv():\n"
        "    assert calculate_invoice({'fee': 1}, 5) == 6\n",
        encoding="utf-8",
    )
    # 20 unrelated test files that only mention a ubiquitous identifier `config`
    for i in range(20):
        (repo / "tests" / f"test_unrelated_{i:02d}.py").write_text(
            f"def test_other_{i}():\n"
            f"    config = {{'k': {i}}}\n"
            f"    assert config['k'] == {i}\n",
            encoding="utf-8",
        )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "src" / "billing.py").write_text(
        "def calculate_invoice(config: dict, amount: int, tax: int = 0) -> int:\n"
        "    return amount + tax + int(config.get('fee', 0))\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 update calculate_invoice")

    res = predict_affected_tests(repo, base_ref="v1", target_ref="HEAD")
    selected_paths = [x["test_file"] for x in res["selected_tests"]]
    assert "tests/test_billing.py" in selected_paths
    assert len(selected_paths) < 5, f"Expected ubiquitous-ident noise filtered out, got {len(selected_paths)} tests"


def test_rename_with_reordered_or_renamed_params_downgraded_to_review_required(tmp_path: Path) -> None:
    """Renaming calculate_discount(price, percent) -> apply_discount(rate, price) must NOT be marked safe."""
    repo = tmp_path / "unsafe_rename"
    _init_repo(repo)
    (repo / "pricing.py").write_text(
        "def calculate_discount(price: float, percent: float) -> float:\n"
        "    return price * (1.0 - percent / 100.0)\n",
        encoding="utf-8",
    )
    (repo / "cart.py").write_text(
        "from pricing import calculate_discount\n\n"
        "def cart_total(subtotal: float) -> float:\n"
        "    return calculate_discount(subtotal, 15)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "pricing.py").write_text(
        "def apply_discount(rate: float, price: float) -> float:\n"
        "    return price * (1.0 - rate)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 rename and flip args")

    plan = generate_fix_plan(repo, base_ref="v1", target_ref="HEAD", apply=True)
    assert plan.status == "ok"
    assert plan.safe_patches_count == 0
    assert plan.applied_count == 0
    assert any(p.applicability == "review_required" for p in plan.patches)
    # Caller file must remain untouched because patch was downgraded to review_required
    assert "calculate_discount(subtotal, 15)" in (repo / "cart.py").read_text(encoding="utf-8")


def test_failed_mechanical_repair_hands_tasks_to_ai_handoff_instead_of_zero_tasks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a safe mechanical patch applies cleanly but tests still fail, handoff must get concrete AI tasks."""
    monkeypatch.setenv("ATHENA_GAIN_LOG", str(tmp_path / "gain.jsonl"))
    repo = tmp_path / "failed_mech_handoff"
    _init_repo(repo)
    (repo / "pricing.py").write_text(
        "def compute_fee(amount: float) -> float:\n"
        "    return amount * 0.10\n",
        encoding="utf-8",
    )
    (repo / "billing.py").write_text(
        "from pricing import compute_fee\n\n"
        "def total(amount: float) -> float:\n"
        "    return amount + compute_fee(amount)\n",
        encoding="utf-8",
    )
    (repo / "test_billing.py").write_text(
        "from billing import total\n\n"
        "def test_total():\n"
        "    assert round(total(100.0), 2) == 110.0\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    # Identical signature rename, but semantic unit changed (now returns cents instead of dollars -> test fails!)
    (repo / "pricing.py").write_text(
        "def calc_fee(amount: float) -> float:\n"
        "    return amount * 10.0\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 rename with semantic change")

    report = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="HEAD",
        provider="handoff",
        apply=True,
        rollback_on_fail=True,
    )
    assert report.status == "ok"
    assert report.mechanical_fix_plan.applied_count >= 1
    assert report.verified_ok is False
    assert report.rolled_back is True
    assert len(report.ai_repair_tasks) >= 1, "Expected failed mechanical repair to hand tasks to AI instead of 0 tasks"
    # Verify rollback restored billing.py cleanly
    assert "compute_fee(amount)" in (repo / "billing.py").read_text(encoding="utf-8")


def test_verify_fix_no_tests_with_only_syntax_check_fails_closed_on_breaking_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--no-tests with only py_compile on an active breaking change must fail closed as unverified_checks_disabled."""
    repo = tmp_path / "no_tests_syntax_only"
    _init_repo(repo)
    (repo / "api.py").write_text("def greet(name: str) -> str:\n    return f'hi {name}'\n", encoding="utf-8")
    (repo / "caller.py").write_text("from api import greet\n\ndef run() -> str:\n    return greet('a')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    # Signature changed and caller updated, so 0 broken callers, but active breaking finding remains
    (repo / "api.py").write_text("def greet(name: str, excited: bool) -> str:\n    return f'hi {name}'\n", encoding="utf-8")
    (repo / "caller.py").write_text("from api import greet\n\ndef run() -> str:\n    return greet('a', True)\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    # Force only syntax check (py_compile) to run by simulating no mypy/pyright available
    from athena import verify_fix as vf_mod
    from athena.verify_fix import CommandCheckResult

    monkeypatch.setattr(
        vf_mod,
        "_run_typechecks",
        lambda *_a, **_kw: [
            CommandCheckResult(tool="python:py_compile", command="python -m py_compile api.py caller.py", status="passed", exit_code=0)
        ],
    )

    rep = verify_fix_state(repo, base_ref="v1", target_ref="HEAD", run_typecheck=True, run_tests=False)
    assert rep.status == "ok"
    assert rep.verified_ok is False
    assert rep.verification_status == "unverified_checks_disabled"
    assert rep.verification_confidence == "none"
    assert any("--no-tests" in r for r in rep.unverified_reasons)


def test_removed_import_and_yaml_jinja_template_refs_detected_and_downgrade_confidence(
    tmp_path: Path,
) -> None:
    """Removed Python imports (filter registrations) and YAML/Jinja refs must be detected and downgrade confidence."""
    repo = tmp_path / "nemo_template_case"
    _init_repo(repo)
    (repo / "pkg").mkdir()
    (repo / "prompts").mkdir()
    (repo / "tests").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "filters.py").write_text(
        "def first_turns(turns: list, n: int) -> list:\n"
        "    return turns[:n]\n\n"
        "def last_turns(turns: list, n: int) -> list:\n"
        "    return turns[-n:]\n",
        encoding="utf-8",
    )
    (repo / "pkg" / "taskmanager.py").write_text(
        "from pkg.filters import first_turns, last_turns\n\n"
        "FILTERS = {'first_turns': first_turns, 'last_turns': last_turns}\n",
        encoding="utf-8",
    )
    (repo / "prompts" / "cohere.yml").write_text(
        "prompts:\n"
        "  - task: general\n"
        "    content: '{{ history | last_turns(1) }}'\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_filters.py").write_text(
        "from pkg.filters import last_turns\n\n"
        "def test_last_turns():\n"
        "    assert last_turns([1, 2, 3], 1) == [3]\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    # 1. Remove first_turns (leaving stale import in taskmanager.py) and add required param to last_turns
    (repo / "pkg" / "filters.py").write_text(
        "def take_first_turns(n: int, turns: list) -> list:\n"
        "    return turns[:n]\n\n"
        "def last_turns(turns: list, n: int, skip_system: bool) -> list:\n"
        "    return turns[-n:]\n",
        encoding="utf-8",
    )
    # Update Python test caller for last_turns so Python tests pass, while prompts/cohere.yml still calls last_turns(1)
    (repo / "tests" / "test_filters.py").write_text(
        "from pkg.filters import last_turns\n\n"
        "def test_last_turns():\n"
        "    assert last_turns([1, 2, 3], 1, skip_system=False) == [3]\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 break filters")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="HEAD")
    struct = run_structural_code_analysis(ext)

    # Check 1: taskmanager.py stale import of removed `first_turns` is caught as a broken caller
    first_findings = [f for f in struct.deterministic_breaking_findings if f.affected_symbol == "first_turns"]
    assert first_findings, "Expected breaking finding for removed first_turns"
    assert any(
        c.caller_file == "pkg/taskmanager.py" and c.arity_mismatch_detected
        for c in first_findings[0].affected_callers
    ), "Expected stale import in pkg/taskmanager.py to be flagged as a broken caller"

    # Check 2: prompts/cohere.yml Jinja reference to `last_turns` is flagged as template_or_config_reference
    tpl_refs = [
        u for u in struct.unresolved_dynamic_calls if u.pattern_kind == "template_or_config_reference"
    ]
    assert any(
        u.file_path == "prompts/cohere.yml" and u.referenced_symbol_hint == "last_turns"
        for u in tpl_refs
    ), f"Expected prompts/cohere.yml template_or_config_reference, got {tpl_refs}"

    # Check 3: After fixing taskmanager.py import (so 0 Python broken callers and pytest passes),
    # verify_fix_state must downgrade confidence from 'high' to 'medium' due to prompts/cohere.yml!
    (repo / "pkg" / "taskmanager.py").write_text(
        "from pkg.filters import take_first_turns, last_turns\n\n"
        "FILTERS = {'first_turns': lambda h, n: take_first_turns(n, h), 'last_turns': last_turns}\n",
        encoding="utf-8",
    )
    rep = verify_fix_state(repo, base_ref="v1", target_ref="WORKING_TREE", run_typecheck=True, run_tests=True)
    assert rep.status == "ok"
    assert rep.verified_ok is True
    assert rep.verification_confidence == "medium", f"Expected downgraded confidence 'medium', got {rep.verification_confidence}"
    assert any("prompts/cohere.yml" in r for r in rep.unverified_reasons)


def test_fix_apply_diff_output_does_not_duplicate_applied_insertions(tmp_path: Path) -> None:
    """After --apply, the rendered diff must reflect the change once, not re-diff the patched file."""
    from athena.remediation import render_fix_plan_diff

    repo = tmp_path / "apply_render"
    _init_repo(repo)
    (repo / "shop").mkdir()
    (repo / "shop" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "shop" / "pricing.py").write_text(
        "def get_price(item: str, qty: int) -> float:\n    return 1.0 * qty\n", encoding="utf-8"
    )
    (repo / "shop" / "cart.py").write_text(
        "from shop.pricing import get_price\n\n\ndef total() -> float:\n    return get_price('a', 2)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "shop" / "pricing.py").write_text(
        "def fetch_price(item: str, qty: int) -> float:\n    return 1.0 * qty\n", encoding="utf-8"
    )

    dry = generate_fix_plan(repo, base_ref="v1", target_ref="WORKING_TREE", apply=False)
    dry_diff = render_fix_plan_diff(repo, dry)
    applied = generate_fix_plan(repo, base_ref="v1", target_ref="WORKING_TREE", apply=True)
    applied_diff = render_fix_plan_diff(repo, applied)

    assert applied.applied_count >= 1
    on_disk = (repo / "shop" / "pricing.py").read_text(encoding="utf-8")
    assert on_disk.count("def get_price(") <= 1
    assert applied_diff.count("+def get_price(") == dry_diff.count("+def get_price(")
    assert applied_diff.count("+def get_price(") <= 1


def test_v142_test_guard_blocks_smoke_test_deletion_and_unittest_assert_drop() -> None:
    """QuanTradin regression: deleting a 0-assert smoke test or unittest self.assert* must be rejected."""
    from athena.ai_providers import _validate_test_file_edit_preserves_assertions

    orig_smoke = (
        "def test_smoke():\n"
        "    run_job()\n\n"
        "def test_value():\n"
        "    assert compute() == 1\n"
    )
    # Deletes smoke test (0 asserts) while keeping test_value intact -> MUST be rejected!
    dropped_smoke = "def test_value():\n    assert compute() == 1\n"
    err1 = _validate_test_file_edit_preserves_assertions(orig_smoke, dropped_smoke)
    assert err1 is not None and "test function count dropped" in err1

    # Drops unittest self.assertEqual -> MUST be rejected!
    orig_ut = (
        "import unittest\n\n"
        "class TestCalc(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(1 + 1, 2)\n"
    )
    dropped_ut = (
        "import unittest\n\n"
        "class TestCalc(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        _ = 1 + 1\n"
    )
    err2 = _validate_test_file_edit_preserves_assertions(orig_ut, dropped_ut)
    assert err2 is not None and "unittest assert* count dropped" in err2


def test_v142_kwargs_passthrough_downgrades_verify_fix_confidence(tmp_path: Path) -> None:
    """KolmoPDF regression: unresolved **kwargs forwarding on a signature-changed symbol downgrades confidence."""
    repo = tmp_path / "kwargs_wrap"
    _init_repo(repo)
    (repo / "api.py").write_text(
        "def send(msg: str, timeout: int = 5) -> str:\n"
        "    return f'{msg}:{timeout}'\n",
        encoding="utf-8",
    )
    (repo / "wrapper.py").write_text(
        "from api import send\n\n"
        "def forward(msg: str, **kwargs) -> str:\n"
        "    return send(msg, **kwargs)\n",
        encoding="utf-8",
    )
    (repo / "test_api.py").write_text(
        "from api import send\n\n"
        "def test_send():\n"
        "    assert send('hi', timeout_sec=5) == 'hi:5'\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "api.py").write_text(
        "def send(msg: str, timeout_sec: int = 5) -> str:\n"
        "    return f'{msg}:{timeout_sec}'\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2 rename param timeout -> timeout_sec")

    rep = verify_fix_state(repo, base_ref="v1", target_ref="HEAD", run_typecheck=True, run_tests=True)
    assert rep.status == "ok"
    assert rep.verified_ok is True
    assert rep.verification_confidence == "medium"
    assert any("kwargs" in r for r in rep.unverified_reasons)


def test_v142_enclosing_function_slice_and_resilient_line_reanchoring(tmp_path: Path) -> None:
    """Off-by-10 line-number drift in LLM JSON edits still re-anchors cleanly onto exact allowlisted lines."""
    from athena.ai_providers import _validate_and_convert_ai_edits

    repo = tmp_path / "reanchor"
    repo.mkdir()
    lines = [f"# padding {i}" for i in range(1, 20)] + [
        "def run_task(x: int) -> int:",
        "    return compute_val(x)",
    ]
    (repo / "app.py").write_text("\n".join(lines) + "\n", encoding="utf-8")

    task = AIRepairTask(
        task_id="t1",
        finding_id="f1",
        symbol_name="compute_val",
        change_kind="signature_changed",
        definition_file="api.py",
        allowed_files=["app.py"],
        instructions="update caller",
    )
    # Model reports start_line=12 (off by 9 lines from actual line 21!), but original_text is exact
    parsed = {
        "summary": "pass default flag",
        "edits": [
            {
                "file_path": "app.py",
                "start_line": 12,
                "end_line": 12,
                "original_text": "    return compute_val(x)",
                "replacement_text": "    return compute_val(x, strict=True)",
            }
        ],
    }
    patches = _validate_and_convert_ai_edits(repo, task, parsed, provider="ollama")
    assert len(patches) == 1
    assert patches[0].edits[0].start_line == 21
    assert patches[0].edits[0].replacement_text == "    return compute_val(x, strict=True)"


def test_v142_pytest_failed_symbol_resolution_refresh_and_src_spec_exclusion(tmp_path: Path) -> None:
    """v1.4.2: pytest FAILED path::test_fn AST resolution, fresh disk refresh, and src/*_spec.py exclusion."""
    from athena.ai_providers import (
        AIRepairTask,
        CallerContextSlice,
        augment_repair_tasks_with_error_slices,
        extract_error_file_locations,
    )
    from athena.test_selector import _is_test_file_for_selection

    assert _is_test_file_for_selection("src/pkg/evals_spec.py") is False
    assert _is_test_file_for_selection("tests/test_evals_spec.py") is True

    repo = tmp_path / "pytest_ast_res"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_demo.py").write_text(
        "def helper():\n    return 1\n\ndef test_broken_case():\n    assert helper() == 2\n",
        encoding="utf-8",
    )
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")

    locs = extract_error_file_locations(repo, "FAILED tests/test_demo.py::test_broken_case - AssertionError")
    assert ("tests/test_demo.py", 4) in locs

    # Simulate stale iteration-1 slice on app.py, then update app.py on disk and refresh_existing=True
    task = AIRepairTask(
        task_id="t1",
        finding_id="f1",
        symbol_name="helper",
        change_kind="signature_changed",
        definition_file="app.py",
        allowed_files=["app.py"],
        target_callers=[
            CallerContextSlice(
                file_path="app.py",
                line_number=1,
                snippet="x = 1",
                start_line=1,
                end_line=1,
                context_window="L1: x = 1",
            )
        ],
        instructions="fix",
    )
    (repo / "app.py").write_text("x = 999\n", encoding="utf-8")
    dummy_ext = SimpleNamespace(resolved_target_sha="WORKING_TREE")
    refreshed = augment_repair_tasks_with_error_slices(
        repo,
        dummy_ext,
        [task],
        "FAILED tests/test_demo.py::test_broken_case",
        refresh_existing=True,
    )
    assert "tests/test_demo.py" in refreshed[0].allowed_files
    assert any("x = 999" in cs.context_window for cs in refreshed[0].target_callers)
    assert refreshed[0].target_callers[0].file_path == "tests/test_demo.py"



def test_guard_preserves_comparisons_and_visible_failures() -> None:
    from athena.ai_providers import _validate_test_file_edit_preserves_assertions as validate

    original = "assert fetch(1) == 42"
    assert validate(original, "assert fetch(1)") is not None
    assert validate(original, "assert fetch(1, timeout=2) == 42") is None
    for clause in ("except AssertionError", "except Exception", "except", "except (ValueError, AssertionError)"):
        wrapped = f"try:\n    {original}\n{clause}:\n    pass"
        assert validate(original, wrapped) is not None
    assert validate(original, f"try:\n    {original}\nexcept Exception:\n    raise") is None


def test_context_slice_sha256_fresh_dispatch_and_fail_closed_on_disk_edit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Issue #33: slices record disk SHA-256 and fail closed before LLM dispatch if file drifts."""
    from athena.ai_providers import (
        AIProviderStatus,
        StaleContextSliceError,
        augment_repair_tasks_with_error_slices,
        verify_context_slices_fresh,
    )

    repo = tmp_path / "sha256_slice_repo"
    _init_repo(repo)
    (repo / "api.py").write_text("def greet(name: str) -> str:\n    return f'hi {name}'\n", encoding="utf-8")
    (repo / "caller.py").write_text("from api import greet\n\ndef run() -> str:\n    return greet('a')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")

    (repo / "api.py").write_text(
        "def greet(name: str, formal: bool) -> str:\n    return f'hi {name}'\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    ext = extract_revision_range_data(repo, base_ref="v1", target_ref="WORKING_TREE", max_commits=20)
    struct = run_structural_code_analysis(ext)
    plan = generate_fix_plan(repo, ext, struct, apply=False)
    tasks = build_ai_repair_tasks(repo, ext, struct, plan, max_tasks=4, skip_mechanically_handled=False)
    assert tasks and tasks[0].target_callers

    caller_path = repo / "caller.py"
    expected_sha = hashlib.sha256(caller_path.read_bytes()).hexdigest()
    assert tasks[0].target_callers[0].source_sha256 == expected_sha
    assert verify_context_slices_fresh(repo, tasks) == ["caller.py"]

    dispatched: list[str] = []
    monkeypatch.setattr(
        "athena.ai_providers.resolve_ai_provider",
        lambda provider, **kw: AIProviderStatus(
            provider="anthropic",
            available=True,
            transport="http",
            detail="stub",
            default_model="claude-test",
        ),
    )

    def _fake_anthropic(prompt: str, model: str, **kw):
        dispatched.append(prompt)
        return json.dumps({"summary": "ok", "edits": []}), None

    monkeypatch.setattr("athena.ai_providers._invoke_anthropic_repair", _fake_anthropic)

    # 1. Fresh slice passes validation and dispatches normally
    res_ok = invoke_ai_provider_for_task(repo, tasks[0], provider="anthropic")
    assert res_ok.status == "no_edits"
    assert len(dispatched) == 1

    # 2. Modifying caller.py on disk without refreshing fails closed before dispatching
    caller_path.write_text("from api import greet\n\ndef run() -> str:\n    return greet('edited')\n", encoding="utf-8")
    with pytest.raises(StaleContextSliceError) as exc_info:
        verify_context_slices_fresh(repo, tasks)
    assert exc_info.value.code == "stale_context_slice"
    assert "caller.py" in exc_info.value.drifted_files
    assert "caller.py" in str(exc_info.value)

    with pytest.raises(StaleContextSliceError):
        invoke_ai_provider_for_task(repo, tasks[0], provider="anthropic")
    assert len(dispatched) == 1, "stale slice must not dispatch a prompt to the provider"

    # 3. Refreshing slices updates source_sha256 and passes validation
    refreshed = augment_repair_tasks_with_error_slices(
        repo,
        ext,
        tasks,
        "",
        refresh_existing=True,
    )
    new_sha = hashlib.sha256(caller_path.read_bytes()).hexdigest()
    assert new_sha != expected_sha
    assert refreshed[0].target_callers[0].source_sha256 == new_sha
    assert "edited" in refreshed[0].target_callers[0].context_window
    assert verify_context_slices_fresh(repo, refreshed) == ["caller.py"]

    res_refreshed = invoke_ai_provider_for_task(repo, refreshed[0], provider="anthropic")
    assert res_refreshed.status == "no_edits"
    assert len(dispatched) == 2


def test_closed_loop_repair_fails_closed_on_stale_context_slice(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Issue #33: run_closed_loop_repair returns structured stale_context_slice failure without LLM call."""
    from athena.ai_providers import AIProviderStatus, AIRepairTask, CallerContextSlice

    repo = tmp_path / "closed_loop_stale_repo"
    _init_repo(repo)
    caller = repo / "caller.py"
    caller.write_text("x = 1\n", encoding="utf-8")
    (repo / "api.py").write_text("def f(a):\n    return a\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    _git(repo, "tag", "v1")
    (repo / "api.py").write_text("def f(a, b):\n    return a + b\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    stale_task = AIRepairTask(
        task_id="task_001",
        finding_id="f1",
        symbol_name="f",
        change_kind="signature_changed",
        definition_file="api.py",
        allowed_files=["caller.py"],
        target_callers=[
            CallerContextSlice(
                file_path="caller.py",
                line_number=1,
                snippet="x = 1",
                start_line=1,
                end_line=1,
                context_window="L1: x = 1",
                source_sha256="0" * 64,
            )
        ],
        instructions="fix",
    )

    monkeypatch.setattr(
        "athena.verify_fix.resolve_ai_provider",
        lambda *a, **kw: AIProviderStatus(
            provider="anthropic",
            available=True,
            transport="http",
            detail="stub",
            default_model="claude-test",
        ),
    )
    monkeypatch.setattr("athena.verify_fix.build_ai_repair_tasks", lambda *a, **kw: [stale_task])
    called = 0

    def _never_called(*a, **kw):
        nonlocal called
        called += 1
        raise AssertionError("provider should not be called for stale slices")

    monkeypatch.setattr("athena.verify_fix.invoke_ai_provider_for_task", _never_called)

    report = run_closed_loop_repair(
        repo,
        base_ref="v1",
        target_ref="WORKING_TREE",
        provider="anthropic",
        apply=False,
        run_typecheck=False,
        run_tests=False,
    )
    assert report.status == "error"
    assert report.error_code == "stale_context_slice"
    assert "caller.py" in (report.error_message or "")
    assert called == 0
