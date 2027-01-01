from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _hooks():
    hooks = []
    current = None
    for line in (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("- "):
            current = {}
            hooks.append(current)
            line = line[2:]
        if current is not None and ": " in line:
            key, value = line.strip().split(": ", 1)
            current[key] = value
    return hooks


def test_pre_commit_hooks_are_well_formed():
    hooks = {hook["id"]: hook for hook in _hooks()}
    assert hooks["athena-guard"]["entry"] == "athena guard ."
    assert hooks["athena-check-hard"]["entry"] == "athena check --staged --hard-only"
    assert hooks["athena-check"]["entry"] == "athena check --staged"
    cli = (ROOT / "src" / "athena" / "cli.py").read_text(encoding="utf-8")
    for hook in hooks.values():
        for field in ("id", "name", "entry", "language"):
            assert hook[field]
        assert hook["language"] == "python"
        assert hook["pass_filenames"] == "false"
        subcommand = hook["entry"].split()[1]
        assert subcommand in {"guard", "check"}
        assert subcommand in cli
