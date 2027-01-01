import json
import subprocess
from pathlib import Path

from athena.cli import main as cli_main
from athena.sarif_report import guard_findings_to_sarif


def test_guard_sarif_empty_and_multi() -> None:
    empty = guard_findings_to_sarif([])
    assert empty["version"] == "2.1.0" and empty["$schema"]
    assert empty["runs"][0]["results"] == []
    payload = guard_findings_to_sarif([
        {"rule_id": "athena/secret_leak", "level": "error", "message": "secret", "file": "a.py", "line": 3},
        {"rule_id": "athena/diff_bloat", "level": "warning", "message": "bloat", "file": "b.py"},
    ])
    run = payload["runs"][0]
    assert [r["id"] for r in run["tool"]["driver"]["rules"]] == ["athena/diff_bloat", "athena/secret_leak"]
    loc = run["results"][1]["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == "a.py"
    assert loc["region"] == {"startLine": 3, "endLine": 3}


def test_guard_cli_sarif_out(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"; repo.mkdir()
    for cmd in (["git", "init"], ["git", "config", "user.email", "t@example.com"], ["git", "config", "user.name", "Test"]):
        subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
    (repo / "base.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    out = tmp_path / "athena.sarif"
    assert cli_main(["guard", str(repo), "--format", "sarif", "--sarif-out", str(out)]) == 0
    capsys.readouterr()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["version"] == "2.1.0"
    assert payload["runs"][0]["results"] == []
