"""Tests for Athena v1.4.4 snapshot & golden-file guard and review_required surfacing."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

from athena.ai_providers import is_snapshot_or_golden_path
from athena.html_report import render_html_report
from athena.release_notes import run_breaking_change_detection
from athena.verify_fix import detect_snapshot_drift, fingerprint_snapshot_files, verify_fix_state


def _load_render_comment():
    script_path = Path(__file__).resolve().parent.parent / ".github" / "action-scripts" / "render_comment.py"
    spec = importlib.util.spec_from_file_location("render_comment", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_snapshot_and_golden_path_matching() -> None:
    assert is_snapshot_or_golden_path("tests/__snapshots__/test_api.ambr") is True
    assert is_snapshot_or_golden_path("tests/snapshots/response.json") is True
    assert is_snapshot_or_golden_path("testdata/golden/out.txt") is True
    assert is_snapshot_or_golden_path("tests/foo.snap") is True
    assert is_snapshot_or_golden_path("tests/foo.snap.new") is True
    assert is_snapshot_or_golden_path("tests/foo.golden") is True
    assert is_snapshot_or_golden_path("tests/foo.amber") is True
    assert is_snapshot_or_golden_path("tests/foo.approved.json") is True
    assert is_snapshot_or_golden_path("src/billing.py") is False
    assert is_snapshot_or_golden_path("tests/test_billing.py") is False


def test_real_repo_snapshot_mutation_fails_verify_and_flags_review_required(tmp_path: Path) -> None:
    repo = tmp_path / "snap_repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)

    (repo / "lib.py").write_text("def render():\n    return 'v1'\n", encoding="utf-8")
    snap_dir = repo / "tests" / "__snapshots__"
    snap_dir.mkdir(parents=True)
    snap_file = snap_dir / "render.snap"
    snap_file.write_text("v1\n", encoding="utf-8")
    (repo / "tests" / "test_render.py").write_text(
        "from pathlib import Path\n"
        "from lib import render\n"
        "def test_render():\n"
        "    expected = Path('tests/__snapshots__/render.snap').read_text(encoding='utf-8').strip()\n"
        "    assert render() == expected\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=repo, check=True, capture_output=True)

    # 1. Baseline passes and fingerprints the snapshot file
    base_snaps = fingerprint_snapshot_files(repo)
    assert list(base_snaps.keys()) == ["tests/__snapshots__/render.snap"]
    assert detect_snapshot_drift(base_snaps, fingerprint_snapshot_files(repo)) == []

    # 2. Simulate an autonomous agent regenerating the snapshot to hide a regression
    (repo / "lib.py").write_text("def render():\n    return 'bugged'\n", encoding="utf-8")
    snap_file.write_text("bugged\n", encoding="utf-8")

    # Even though pytest itself passes with the updated snapshot, verify_fix_state fails closed!
    rep = verify_fix_state(
        repo,
        base_ref="HEAD",
        target_ref="WORKING_TREE",
        run_typecheck=False,
        run_tests=True,
        _selected_tests=["tests/test_render.py"],
        baseline_snapshot_hashes=base_snaps,
    )
    assert rep.verified_ok is False
    assert rep.verification_status == "verified_fail"
    assert "Snapshot/golden file(s)" in rep.feedback_for_ai
    assert "modified during autonomous repair" in rep.feedback_for_ai
    assert "tests/__snapshots__/render.snap" in rep.feedback_for_ai

    # 3. In a committed PR diff, breaking-changes reports it as review_required (no crash / no false hard break)
    subprocess.run(["git", "commit", "-am", "update snapshot"], cwd=repo, check=True, capture_output=True)
    brk = run_breaking_change_detection(str(repo), base_ref="HEAD~1", target_ref="HEAD", use_llm=False)
    brk_dict = brk.model_dump()
    assert brk_dict["status"] == "ok"
    assert brk_dict["snapshot_files_changed"] == ["tests/__snapshots__/render.snap"]
    assert brk_dict["hard_call_breaks_count"] == 0

    # 4. Both HTML report and PR comment surface the snapshot review_required callout
    html_out = render_html_report(brk_dict)
    assert "<script" not in html_out.lower()
    assert "Snapshot / Golden Files Changed" in html_out
    assert "tests/__snapshots__/render.snap" in html_out

    rc = _load_render_comment()
    md_out = rc.render(brk_dict)
    assert "Snapshot / Golden Files Changed (`review_required` — 1)" in md_out
    assert "`tests/__snapshots__/render.snap`" in md_out
