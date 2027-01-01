from __future__ import annotations

import subprocess
from pathlib import Path

from athena.cli import main as cli_main
from athena.diff_bloat_guard import load_guard_config, parse_numstat_output


def _write_config(repo: Path, body: str) -> None:
    (repo / "pyproject.toml").write_text(body, encoding="utf-8")


def test_guard_config_loaded_and_ignore_paths(tmp_path: Path) -> None:
    _write_config(tmp_path, '[tool.athena.guard]\nmax_files = 3\nmax_lines = 50\nstrict_bloat = true\nignore_paths = ["generated/*", "*.snap"]\n')
    assert load_guard_config(tmp_path) == {"max_files": 3, "max_lines": 50, "strict_bloat": True, "ignore_paths": ["generated/*", "*.snap"]}
    stats = parse_numstat_output("10\t0\tsrc/app.py\n100\t0\tgenerated/big.py\n50\t0\tdata.snap\n", ["generated/*", "*.snap"])
    assert stats["files"] == ["src/app.py"]
    assert stats["total_churn"] == 10


def test_guard_config_missing_or_invalid_uses_defaults(tmp_path: Path) -> None:
    defaults = {"max_files": 12, "max_lines": 400, "strict_bloat": False, "ignore_paths": []}
    assert load_guard_config(tmp_path) == defaults
    _write_config(tmp_path, "[tool.athena.guard\nmax_files = nope\n")
    assert load_guard_config(tmp_path) == defaults
    _write_config(tmp_path, '[tool.athena.guard]\nmax_files = "many"\nstrict_bloat = "yes"\nignore_paths = "generated/*"\n')
    assert load_guard_config(tmp_path) == defaults


def test_guard_cli_flags_override_config(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    (repo / "base.py").write_text("x = 1\n", encoding="utf-8")
    _write_config(repo, "[tool.athena.guard]\nmax_lines = 5\nstrict_bloat = true\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    (repo / "base.py").write_text("\n".join(f"v{i} = {i}" for i in range(10)) + "\n", encoding="utf-8")
    subprocess.run(["git", "add", "base.py"], cwd=repo, check=True)
    # Config alone: strict and over threshold, so guard blocks.
    assert cli_main(["guard", str(repo)]) == 1
    assert "[diff_bloat]" in capsys.readouterr().out
    # Explicit CLI flags win over config values.
    assert cli_main(["guard", str(repo), "--max-lines", "100", "--no-strict-bloat"]) == 0
    capsys.readouterr()
