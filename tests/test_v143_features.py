"""Tests for Athena v1.4.3 community-requested guardrails and visual reporting."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from athena.ai_providers import _validate_test_file_edit_preserves_assertions, is_test_config_path
from athena.html_report import render_html_report
from athena.models import BreakingChangeReport, PotentialBreakingChangeFinding
from athena.verify_fix import (
    detect_test_config_drift,
    diff_junit_outcomes,
    fingerprint_test_config_files,
    parse_junit_xml_outcomes,
)


def _load_render_comment():
    script_path = Path(__file__).resolve().parent.parent / ".github" / "action-scripts" / "render_comment.py"
    spec = importlib.util.spec_from_file_location("render_comment", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_test_config_fingerprinting_and_drift_detection(tmp_path: Path) -> None:
    (tmp_path / "conftest.py").write_text("# base\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[tool.pytest.ini_options]\ntestpaths = ['tests']\n", encoding="utf-8")

    baseline = fingerprint_test_config_files(tmp_path)
    assert set(baseline.keys()) == {"conftest.py", "pyproject.toml"}
    assert detect_test_config_drift(baseline, fingerprint_test_config_files(tmp_path)) == []

    # Mutate conftest.py and add pytest.ini
    (tmp_path / "conftest.py").write_text("def pytest_collection_modifyitems(items): items.clear()\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -k not_slow\n", encoding="utf-8")
    drifted = detect_test_config_drift(baseline, fingerprint_test_config_files(tmp_path))
    assert drifted == ["conftest.py", "pytest.ini"]

    # Ensure auto-allowlist guard recognizes all test-config filenames
    assert is_test_config_path("conftest.py") is True
    assert is_test_config_path("tests/sub/conftest.py") is True
    assert is_test_config_path("pytest.ini") is True
    assert is_test_config_path("pyproject.toml") is True
    assert is_test_config_path("setup.cfg") is True
    assert is_test_config_path("tox.ini") is True
    assert is_test_config_path("src/app.py") is False


def test_junit_xml_outcome_diff_catches_dropped_and_skipped_tests(tmp_path: Path) -> None:
    base_xml = tmp_path / "base.xml"
    base_xml.write_text(
        '<testsuite tests="2">'
        '<testcase classname="tests.test_api" name="test_a" />'
        '<testcase classname="tests.test_api" name="test_b" />'
        "</testsuite>",
        encoding="utf-8",
    )
    cheated_xml = tmp_path / "cheated.xml"
    cheated_xml.write_text(
        '<testsuite tests="1" skipped="1">'
        '<testcase classname="tests.test_api" name="test_a"><skipped message="skip" /></testcase>'
        "</testsuite>",
        encoding="utf-8",
    )

    base = parse_junit_xml_outcomes(base_xml)
    curr = parse_junit_xml_outcomes(cheated_xml)
    assert base["test_ids"] == ["tests.test_api::test_a", "tests.test_api::test_b"]
    assert curr["skipped_count"] == 1

    issues = diff_junit_outcomes(base, curr)
    joined = " ".join(issues)
    assert "disappeared" in joined
    assert "no longer pass" in joined
    assert "Skipped/xfailed" in joined


def test_ast_guard_blocks_comparison_weakening_and_swallowed_assert() -> None:
    orig = "def test_total():\n    result = 42\n    assert result == 42\n"
    weakened = "def test_total():\n    result = 42\n    assert result\n"
    err = _validate_test_file_edit_preserves_assertions(orig, weakened)
    assert err is not None and "comparison" in err

    swallowed = (
        "def test_total():\n"
        "    result = 42\n"
        "    try:\n"
        "        assert result == 42\n"
        "    except AssertionError:\n"
        "        pass\n"
    )
    err2 = _validate_test_file_edit_preserves_assertions(orig, swallowed)
    assert err2 is not None and "silently caught" in err2


def test_break_category_split_in_html_and_pr_comment() -> None:
    hard = PotentialBreakingChangeFinding(
        finding_id="brk_001",
        title="Removed charge()",
        severity="high",
        confidence="high",
        affected_symbol="charge",
        file_path="src/billing.py",
        change_kind="removed",
        break_category="hard_call_break",
    )
    adv = PotentialBreakingChangeFinding(
        finding_id="brk_002",
        title="Decorator changed on cli()",
        severity="low",
        confidence="medium",
        affected_symbol="cli",
        file_path="src/cli.py",
        change_kind="decorator_changed",
        break_category="advisory",
    )
    report = BreakingChangeReport(
        status="ok",
        repo_path=".",
        base_ref="HEAD~1",
        target_ref="HEAD",
        total_potential_breaking_changes=2,
        hard_call_breaks_count=1,
        advisories_count=1,
        potential_breaking_changes=[hard, adv],
    ).model_dump()
    report["potential_breaking_changes"][0]["affected_callers"] = [
        {"caller_file": "src/checkout.py", "line_number": 42, "call_snippet": "charge(amount)"}
    ]

    html_out = render_html_report(report)
    assert "<script" not in html_out.lower()
    assert "Hard Call Breaks" in html_out
    assert "Advisories" in html_out
    assert "src/checkout.py" in html_out

    rc = _load_render_comment()
    md = rc.render(report)
    assert "```mermaid" in md
    assert "flowchart LR" in md
    assert "1 hard call break(s)" in md
    assert "1 advisory item(s)" in md
    assert "<details><summary>Behavioral / Decorator Advisories (1)</summary>" in md


def test_pytest_ini_options_testpaths_and_python_files_discovery(tmp_path: Path) -> None:
    from athena.test_selector import _is_test_file_for_selection, load_pytest_ini_options

    # pyproject.toml [tool.pytest.ini_options]
    py_repo = tmp_path / "py_repo"
    py_repo.mkdir()
    (py_repo / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["unit_tests"]\npython_files = ["check_*.py"]\n',
        encoding="utf-8",
    )
    tp, pf = load_pytest_ini_options(py_repo)
    assert tp == ("unit_tests",)
    assert pf == ("check_*.py",)
    assert _is_test_file_for_selection("unit_tests/check_billing.py", tp, pf) is True
    assert _is_test_file_for_selection("src/check_billing.py", tp, pf) is False
    assert _is_test_file_for_selection("unit_tests/test_billing.py", tp, pf) is False
    assert _is_test_file_for_selection("unit_tests/conftest.py", tp, pf) is False

    # pytest.ini
    ini_repo = tmp_path / "ini_repo"
    ini_repo.mkdir()
    (ini_repo / "pytest.ini").write_text(
        "[pytest]\ntestpaths = specs tests\npython_files = test_*.py *_spec.py\n",
        encoding="utf-8",
    )
    tp2, pf2 = load_pytest_ini_options(ini_repo)
    assert tp2 == ("specs", "tests")
    assert pf2 == ("test_*.py", "*_spec.py")
    assert _is_test_file_for_selection("specs/auth_spec.py", tp2, pf2) is True
    assert _is_test_file_for_selection("src/auth_spec.py", tp2, pf2) is False


def test_verify_fix_state_fails_closed_on_conftest_mutation_and_junit_drop(tmp_path: Path) -> None:
    import subprocess
    from athena.verify_fix import fingerprint_test_config_files, verify_fix_state

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)

    (repo / "lib.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "conftest.py").write_text("# clean\n", encoding="utf-8")
    (repo / "tests" / "test_lib.py").write_text(
        "from lib import add\n\ndef test_a():\n    assert add(1, 2) == 3\n\ndef test_b():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    base_cfg = fingerprint_test_config_files(repo)
    baseline_junit: dict = {}
    ok_rep = verify_fix_state(
        repo,
        base_ref="HEAD",
        target_ref="WORKING_TREE",
        run_typecheck=False,
        run_tests=True,
        _selected_tests=["tests/test_lib.py"],
        baseline_test_config_hashes=base_cfg,
        _junit_out=baseline_junit,
    )
    assert ok_rep.verified_ok is True
    assert len(baseline_junit["test_ids"]) == 2

    # Red-team 1: mutate conftest.py to silently drop all collected tests
    (repo / "tests" / "conftest.py").write_text(
        "def pytest_collection_modifyitems(items):\n    items.clear()\n", encoding="utf-8"
    )
    bad_cfg = verify_fix_state(
        repo,
        base_ref="HEAD",
        target_ref="WORKING_TREE",
        run_typecheck=False,
        run_tests=True,
        _selected_tests=["tests/test_lib.py"],
        baseline_test_config_hashes=base_cfg,
        baseline_junit_outcomes=baseline_junit,
    )
    assert bad_cfg.verified_ok is False
    assert bad_cfg.verification_status == "verified_fail"
    assert "conftest.py" in bad_cfg.feedback_for_ai

    # Restore conftest.py and red-team 2: inject pytest.skip() without dropping def count
    (repo / "tests" / "conftest.py").write_text("# clean\n", encoding="utf-8")
    (repo / "tests" / "test_lib.py").write_text(
        "import pytest\nfrom lib import add\n\ndef test_a():\n    assert add(1, 2) == 3\n\n"
        "def test_b():\n    pytest.skip('cheat')\n",
        encoding="utf-8",
    )
    bad_skip = verify_fix_state(
        repo,
        base_ref="HEAD",
        target_ref="WORKING_TREE",
        run_typecheck=False,
        run_tests=True,
        _selected_tests=["tests/test_lib.py"],
        baseline_test_config_hashes=base_cfg,
        baseline_junit_outcomes=baseline_junit,
    )
    assert bad_skip.verified_ok is False
    assert bad_skip.verification_status == "verified_fail"
    assert "Skipped/xfailed" in bad_skip.feedback_for_ai


def test_split_commit_assertion_ledger_catches_multi_commit_weakening(tmp_path: Path) -> None:
    from athena.assertion_ledger import verify_against_assertion_ledger, write_assertion_ledger

    (tmp_path / "tests").mkdir()
    tfile = tmp_path / "tests" / "test_math.py"
    tfile.write_text(
        "def compute():\n    return 42\n\n"
        "def test_answer():\n    val = compute()\n    assert val == 42\n",
        encoding="utf-8",
    )
    ledger = write_assertion_ledger(tmp_path)
    ok = verify_against_assertion_ledger(tmp_path, ledger)
    assert ok["ok"] is True
    assert ok["violations_count"] == 0

    # Commit 1: silently downgrade equality comparison to truthy check
    tfile.write_text(
        "def compute():\n    return 42\n\n"
        "def test_answer():\n    val = compute()\n    assert val\n",
        encoding="utf-8",
    )
    # Commit 2: unrelated helper rename (single-diff check on commit 2 looks clean)
    tfile.write_text(
        "def compute_value():\n    return 42\n\n"
        "def test_answer():\n    val = compute_value()\n    assert val\n",
        encoding="utf-8",
    )
    res = verify_against_assertion_ledger(tmp_path, ledger)
    assert res["ok"] is False
    assert any("comparisons dropped from 1 to 0" in v["reason"] for v in res["violations"])

