"""Regression tests for issue #42: ``athena-mcp`` must honour ``--allowed-root`` and reject unknown flags."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import athena.mcp_server as mcp_server_module
from athena.mcp_server import get_repo_map_tool
from athena.mcp_server import main as athena_mcp_main
from athena.security import AthenaValidationError, validate_repo_path

SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")


class _FakeServer:
    def __init__(self) -> None:
        self.run_calls: list[dict[str, Any]] = []

    def run(self, **kwargs: Any) -> None:
        self.run_calls.append(kwargs)


@pytest.fixture()
def fake_server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace the real MCP server so ``main()`` returns instead of blocking on stdio."""
    # main() writes these into os.environ. delenv() alone records no undo for an unset variable,
    # so setenv() first to make monkeypatch restore the original state after the test.
    for name in ("ATHENA_ALLOWED_ROOTS", "ATHENA_READ_ONLY"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)

    state: dict[str, Any] = {"default": _FakeServer(), "created": []}

    def _fake_create(**kwargs: Any) -> _FakeServer:
        server = _FakeServer()
        state["created"].append((kwargs, server))
        return server

    monkeypatch.setattr(mcp_server_module, "mcp_app", state["default"])
    monkeypatch.setattr(mcp_server_module, "create_mcp_server", _fake_create)
    return state


@pytest.fixture()
def workspace(tmp_path: Path) -> dict[str, Path]:
    allowed = tmp_path / "workspace"
    inside = allowed / "my_repo"
    inside.mkdir(parents=True)
    (inside / "app.py").write_text("def hello():\n    return 1\n", encoding="utf-8")

    outside = tmp_path / "outside_dir"
    outside.mkdir()
    (outside / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")
    return {"allowed": allowed, "inside": inside, "outside": outside}


def test_allowed_root_flag_enforces_workspace_jail(fake_server: dict[str, Any], workspace: dict[str, Path]) -> None:
    athena_mcp_main(["--allowed-root", str(workspace["allowed"])])

    assert fake_server["default"].run_calls == [{"transport": "stdio"}]
    assert os.environ["ATHENA_ALLOWED_ROOTS"] == str(workspace["allowed"].resolve())

    # Inside the root: allowed.
    assert validate_repo_path(workspace["inside"]) == workspace["inside"].resolve()
    assert get_repo_map_tool(str(workspace["inside"]))["status"] == "ok"

    # Outside the root: blocked.
    with pytest.raises(AthenaValidationError) as exc_info:
        validate_repo_path(workspace["outside"])
    assert exc_info.value.code == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"
    err = get_repo_map_tool(str(workspace["outside"]))
    assert err["status"] == "error"
    assert err["error_code"] == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"


def test_allowed_root_flag_is_repeatable(fake_server: dict[str, Any], tmp_path: Path) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()

    athena_mcp_main(["--allowed-root", str(root_a), "--allowed-root", str(root_b)])

    assert os.environ["ATHENA_ALLOWED_ROOTS"].split(os.pathsep) == [str(root_a.resolve()), str(root_b.resolve())]
    assert validate_repo_path(root_a) == root_a.resolve()
    assert validate_repo_path(root_b) == root_b.resolve()
    with pytest.raises(AthenaValidationError) as exc_info:
        validate_repo_path(tmp_path)
    assert exc_info.value.code == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"


def test_env_var_behaviour_unchanged_without_flag(
    fake_server: dict[str, Any], workspace: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ATHENA_ALLOWED_ROOTS", str(workspace["allowed"]))

    athena_mcp_main([])

    assert fake_server["default"].run_calls == [{"transport": "stdio"}]
    assert os.environ["ATHENA_ALLOWED_ROOTS"] == str(workspace["allowed"])
    assert validate_repo_path(workspace["inside"]) == workspace["inside"].resolve()
    with pytest.raises(AthenaValidationError) as exc_info:
        validate_repo_path(workspace["outside"])
    assert exc_info.value.code == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"


def test_no_flag_and_no_env_stays_unrestricted(fake_server: dict[str, Any], workspace: dict[str, Path]) -> None:
    athena_mcp_main([])

    assert "ATHENA_ALLOWED_ROOTS" not in os.environ
    assert validate_repo_path(workspace["outside"]) == workspace["outside"].resolve()


def test_unknown_flag_fails_loudly(fake_server: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        athena_mcp_main(["--allowed-roots", "/tmp"])  # typo: plural

    assert exc_info.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err
    assert fake_server["default"].run_calls == []
    assert fake_server["created"] == []


def test_missing_allowed_root_exits_with_validation_error(
    fake_server: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        athena_mcp_main(["--allowed-root", str(tmp_path / "does-not-exist")])

    assert exc_info.value.code == 2
    assert "INVALID_ALLOWED_ROOT" in capsys.readouterr().err
    assert fake_server["default"].run_calls == []


def test_other_documented_flags_are_forwarded(fake_server: dict[str, Any], workspace: dict[str, Path]) -> None:
    athena_mcp_main(
        ["--toolsets", "git,graph", "--read-only", "--allowed-root", str(workspace["allowed"])]
    )

    assert fake_server["default"].run_calls == []
    assert len(fake_server["created"]) == 1
    kwargs, server = fake_server["created"][0]
    assert kwargs == {"toolsets": "git,graph", "read_only": True}
    assert server.run_calls == [{"transport": "stdio"}]
    assert os.environ["ATHENA_READ_ONLY"] == "1"
    assert os.environ["ATHENA_ALLOWED_ROOTS"] == str(workspace["allowed"].resolve())


def test_athena_mcp_cli_parser_matches_athena_mcp_subcommand() -> None:
    """``athena mcp`` and ``athena-mcp`` share one flag definition, so they cannot drift apart again."""
    from athena.mcp_server import build_mcp_arg_parser

    standalone = {a.dest for a in build_mcp_arg_parser()._actions} - {"help", "version"}
    assert standalone == {"transport", "host", "port", "toolsets", "read_only", "allowed_root", "allow_remote"}


def _subprocess_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("ATHENA_ALLOWED_ROOTS", None)
    env.pop("ATHENA_READ_ONLY", None)
    env["PYTHONPATH"] = SRC_DIR + os.pathsep + env.get("PYTHONPATH", "")
    return env


def test_module_entrypoint_rejects_unknown_flag_in_subprocess() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "athena.mcp_server", "--definitely-not-a-flag"],
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 2
    assert "unrecognized arguments" in proc.stderr


@pytest.mark.timeout(120)
def test_real_stdio_server_enforces_allowed_root_flag(workspace: dict[str, Path]) -> None:
    """End-to-end: launch ``athena-mcp --allowed-root <dir>`` over real stdio JSON-RPC."""
    from athena._mcp_compat import ClientSession, StdioServerParameters, stdio_client

    def _payload(result: Any) -> dict[str, Any]:
        if getattr(result, "structuredContent", None):
            return result.structuredContent
        return json.loads(result.content[0].text)

    async def _run() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "athena.mcp_server", "--allowed-root", str(workspace["allowed"])],
            env=_subprocess_env(),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                blocked = _payload(await session.call_tool("get_repo_map", {"repo_path": str(workspace["outside"])}))
                assert blocked["status"] == "error"
                assert blocked["error_code"] == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"

                allowed = _payload(await session.call_tool("get_repo_map", {"repo_path": str(workspace["inside"])}))
                assert allowed["status"] == "ok"

    asyncio.run(_run())
