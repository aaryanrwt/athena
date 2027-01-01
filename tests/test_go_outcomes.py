import json

from athena.verify_fix import diff_go_test_outcomes, parse_go_test_json_outcomes


def _events(*rows):
    return "\n".join(json.dumps(r) for r in rows)


def test_parse_go_test_json_outcomes() -> None:
    out = parse_go_test_json_outcomes(_events(
        {"Action": "run", "Package": "example.com/p", "Test": "TestA"},
        {"Action": "pass", "Package": "example.com/p", "Test": "TestA"},
        {"Action": "skip", "Package": "example.com/p", "Test": "TestB"},
        {"Action": "fail", "Package": "example.com/q", "Test": "TestC"},
        {"Action": "pass", "Package": "example.com/p"},
    ) + "\nnot json\n")
    assert out["test_ids"] == ["example.com/p#TestA", "example.com/p#TestB", "example.com/q#TestC"]
    assert out["passed"] == ["example.com/p#TestA"]
    assert out["skipped_count"] == 1


def test_diff_go_test_outcomes_fails_closed() -> None:
    base = parse_go_test_json_outcomes(_events(
        {"Action": "pass", "Package": "p", "Test": "TestA"},
        {"Action": "pass", "Package": "p", "Test": "TestB"},
    ))
    curr = parse_go_test_json_outcomes(_events(
        {"Action": "skip", "Package": "p", "Test": "TestA"},
    ))
    issues = diff_go_test_outcomes(base, curr)
    assert any("p#TestB" in i and "go test" in i for i in issues)
    assert any("no longer pass" in i for i in issues)
    assert any("Skipped" in i for i in issues)
    assert diff_go_test_outcomes(base, base) == []
