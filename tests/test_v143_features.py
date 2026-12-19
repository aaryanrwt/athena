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
