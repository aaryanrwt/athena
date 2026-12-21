"""Regression tests for the standalone athena-mcp argv entrypoint.

Issue #42: ``athena-mcp --allowed-root <path>`` silently ignored the flag,
so ATHENA_ALLOWED_ROOTS was never populated and the workspace jail was
unenforced for anyone launching the standalone console script.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from athena import mcp_server
from athena.security import AthenaValidationError, validate_repo_path


def _capture_run(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(mcp_server, "run_mcp_server", fake_run)
    return captured


def test_main_allowed_root_merges_with_existing_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_root = tmp_path / "env-root"
    cli_root = tmp_path / "cli-root"
    second_cli_root = tmp_path / "second-cli-root"
    for root in (env_root, cli_root, second_cli_root):
        root.mkdir()
    monkeypatch.setenv("ATHENA_ALLOWED_ROOTS", str(env_root))
    captured = _capture_run(monkeypatch)

    mcp_server.main(
        [
            "--allowed-root",
            str(cli_root),
            "--allowed-root",
            str(second_cli_root),
            "--read-only",
        ]
    )

    assert captured["allowed_roots"] == [str(env_root), str(cli_root), str(second_cli_root)]
    assert captured["transport"] == "stdio"
    assert captured["read_only"] is True


def test_main_allowed_root_enforces_workspace_jail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    allowed_root = tmp_path / "allowed"
    inside_repo = allowed_root / "repo"
    outside_repo = tmp_path / "outside" / "repo"
    inside_repo.mkdir(parents=True)
    outside_repo.mkdir(parents=True)
    monkeypatch.setenv("ATHENA_ALLOWED_ROOTS", "")

    class FakeServer:
        def run(self, transport: str) -> None:
            assert transport == "stdio"

    monkeypatch.setattr(mcp_server, "mcp_app", FakeServer())

    mcp_server.main(["--allowed-root", str(allowed_root)])

    assert os.environ["ATHENA_ALLOWED_ROOTS"] == str(allowed_root.resolve())
    assert validate_repo_path(inside_repo) == inside_repo.resolve()
    with pytest.raises(AthenaValidationError) as excinfo:
        validate_repo_path(outside_repo)
    assert excinfo.value.code == "REPO_PATH_OUTSIDE_ALLOWED_ROOTS"


def test_main_defaults_preserve_env_roots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_root = tmp_path / "env-root"
    env_root.mkdir()
    monkeypatch.setenv("ATHENA_ALLOWED_ROOTS", str(env_root))
    captured = _capture_run(monkeypatch)

    mcp_server.main([])

    assert captured == {
        "transport": "stdio",
        "host": "127.0.0.1",
        "port": 8765,
        "toolsets": None,
        "read_only": False,
        "allow_remote": False,
        "allowed_roots": [str(env_root)],
    }


def test_main_rejects_unknown_arguments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    captured = _capture_run(monkeypatch)

    with pytest.raises(SystemExit) as excinfo:
        mcp_server.main(["--definitely-unknown"])

    assert excinfo.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err
    assert captured == {}


def test_main_help_lists_allowed_root(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        mcp_server.main(["--help"])

    assert excinfo.value.code == 0
    assert "--allowed-root" in capsys.readouterr().out
