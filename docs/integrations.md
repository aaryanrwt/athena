# GitHub Action, Docker, and pre-commit

## GitHub Action: sticky PR comment

Athena ships a composite action ([`action.yml`](../action.yml)) that runs
`athena breaking-changes` between the PR base and head and posts **one** comment
per PR. The comment carries a hidden marker (`<!-- athena-breaking-changes -->`),
so reruns update it instead of adding new ones.

```yaml
name: Athena
on:
  pull_request:

permissions:
  contents: read

jobs:
  athena:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write   # only needed for the sticky comment
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0              # Athena needs history for base..head
          persist-credentials: false
      - uses: aaryanrwt/athena@v1.4.2
```

Inputs: `base`, `target`, `install-source` (`git` default, or `local` to install
the checked-out ref), `ref`, `python-version`, `working-directory`,
`comment`, `fail-on-breaking`, `github-token`. Output: `breaking-changes` (count). Install optional multi-language AST support locally with `pip install "athena-mcp[ast]"` (or `pip install -e ".[ast]"` from source), set `ATHENA_TREESITTER_DISABLE=1` to force the hardened structural fallback, or set `FAST_ANYTHING_DISABLE=1` to force pure-Python execution instead of local Rust PyO3 extensions.

### `pull_request` vs `pull_request_target`

- **Use `pull_request` (default, recommended).** The PR's code runs with a
  read-only token on forks, so untrusted code cannot write to your repository.
  On fork PRs the action skips the comment (the token cannot write) and writes
  the report to the job summary instead.
- **Avoid `pull_request_target`.** It runs with a write token and secrets. Never
  check out or install the PR head in such a job. If you need comments on fork
  PRs, run Athena in an unprivileged `pull_request` job, upload the rendered
  comment as an artifact, and post it from a separate `workflow_run` job that
  checks out nothing from the PR.
- Grant `pull-requests: write` only to the job that comments; keep the rest at
  `contents: read`. The action passes inputs through environment variables and
  never interpolates them into shell code.

## Docker

```bash
docker build -t athena .
docker run --rm -v "$PWD:/repo" athena breaking-changes /repo --base main --target HEAD
```

The image is based on `python:3.13-slim`, includes `git`, runs as a non-root
user, and uses `athena` as the entrypoint.

## pre-commit

```yaml
repos:
  - repo: https://github.com/aaryanrwt/athena
    rev: v1.4.5   # use the latest release tag
    hooks:
      - id: athena-guard
```

`athena-guard` runs `athena guard .`. Two narrower hooks are also available: `athena-check` runs `athena check --staged`, and `athena-check-hard` runs `athena check --staged --hard-only`. Try it in a repository without editing its config:

```bash
pre-commit try-repo https://github.com/aaryanrwt/athena athena-check --verbose
```

## Claude Code plugin (one-command install)

The repository is also a Claude Code plugin marketplace. Inside Claude Code run:

```text
/plugin marketplace add aaryanrwt/athena
/plugin install athena@athena
```

Or from a shell: `claude plugin marketplace add aaryanrwt/athena && claude plugin install athena@athena`.

The plugin wires up:

- **MCP server:** `uvx athena-mcp` (18 tools), jailed to the open project via `ATHENA_ALLOWED_ROOTS=${CLAUDE_PROJECT_DIR}`. Requires [`uv`](https://docs.astral.sh/uv/).
- **`PreToolUse` hook:** the same recipe as the section below. It blocks `git commit` / `git push` when `athena check --staged` finds breaking changes. The hook calls `athena` from `PATH`, so install the CLI too (`uv tool install athena-mcp` or `pipx install athena-mcp`).
- **Skills:** `/athena:athena-audit` for a one-step breaking-change, blast-radius, and affected-tests review (optionally `/athena:athena-audit <base> <target>`), plus the `athena` agent protocol skill.

The plugin does not change `athena init-mcp`; use either the plugin or the `init-mcp` presets, not both, to avoid registering the server and hook twice.

## Claude Code `PreToolUse` hook (hard local guardrail)

MCP tools alone are advisory when an agent has unrestricted `Bash` access and can run `git commit` or `git push` directly. Add this tested `PreToolUse` hook to `.claude/settings.json` in your project root to intercept `Bash` calls matching `git commit` or `git push` and run `athena check --staged` before the command executes:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -c 'import json, re, subprocess, sys; d = json.load(sys.stdin); cmd = (d.get(\"tool_input\") or {}).get(\"command\") or \"\"; m = re.search(r\"(?:^|[;&|\\n])\\s*git(?:\\s+(?:-[Cc]\\s+\\S+|-\\S+))*\\s+(?:commit|push)\\b\", cmd); r = subprocess.run([\"athena\", \"check\", \"--staged\"], cwd=d.get(\"cwd\") or None, capture_output=True, text=True) if m else None; sys.stderr.write((r.stdout or \"\") + (r.stderr or \"\")) if r and r.returncode == 1 else None; sys.exit(2 if r and r.returncode == 1 else 0)'"
          }
        ]
      }
    ]
  }
}
```

How it works:

- Reads the Claude Code hook JSON payload from `stdin` and inspects `tool_input.command` (no `jq` required).
- Matches `git commit` and `git push` commands (including global flags such as `git -C <dir> commit` and chained commands like `git add . && git commit`), while ignoring unrelated commands (`git status`, `git diff`, `git log --grep="commit"`, `pytest`).
- Runs `athena check --staged` in the hook `cwd`. When breaking changes are detected (`athena` exits `1`), the hook writes the findings to `stderr` and exits with **code `2`**, causing Claude Code to block the tool call and return the report to the agent.
- You can generate this snippet directly from the CLI with:

```bash
athena init-mcp claude-code --with-hook
# Or write both .mcp.json and .claude/settings.json safely:
athena init-mcp claude-code --with-hook --write --path .mcp.json
```

> **Notes:** On Windows, replace `python3` with `python` (or the full path to the Python interpreter where `athena` is installed). Because `athena check --staged` analyzes staged changes, pair this hook with the `pre-commit` hook above if you also want to guard `git commit -a` workflows that stage files during commit.

## Athena + AI Closed-Loop Repair & Standalone Verification

Athena pairs **standalone deterministic analysis & mechanical fixes** (`athena fix` + `athena verify-fix`, zero LLM—built for breaking-change detection, caller tracing, impacted test selection, fail-closed verification, and zero-false-edit mechanical codemods such as 1-to-1 renames, kwarg renames, 2-arg swaps, `None` guards, and docstrings) with **`Athena + AI` repair** (`athena repair` / MCP `prepare_ai_repair_tasks` -> `verify_fix` or `run_ai_repair`, built for semantic, type, and multi-file contract migrations) across all **14 languages**:

- **Zero-key MCP `handoff` (`prepare_ai_repair_tasks` / `--provider handoff`):** Clone this repository and register Athena via `athena init-mcp` / `athena mcp` to emit compact per-caller repair slices (`context_radius=15`, `file_imports`, read-only candidate context, mechanical `TODO_VALUE` draft hints, impacted tests, and recommended verification commands) for any MCP client, then re-check via `verify_fix`.
- **Verified Local & HTTP Backends (`athena repair` / `run_ai_repair`):** Live-verified with local `ollama` (any locally installed model compatible with your hardware), `openai-compat` (any OpenAI-compatible HTTP endpoint via `--model` or `ATHENA_AI_MODEL`), `handoff`, and `auto` provider discovery. Experimental external CLI adapters (`claude-code`, `codex`, `hermes`, `pi`, `cursor`) and direct `anthropic` HTTP are mock/preflight-tested only and need live community verification (see [`CONTRIBUTING.md`](../CONTRIBUTING.md)).
- **Guardrails & Bit-Exact Raw-Byte Rollback:** AI edits are jailed to `allowed_files`, snapped within `+-3` lines with `L<n>:` prefix stripping, checked against Python `ast.parse` (`SyntaxError` rejection) and AST-level test-assertion preservation rules (allowing test call-site argument updates while rejecting assertion/raises deletion, skip injection, or trivial `assert True/False` cheats), and executed under `Popen` process-tree timeout cleanup. Any non-passing repair restores modified files from raw byte snapshots (`capture_file_snapshots` / `restore_file_snapshots`) so CRLF, UTF-8 BOM bytes, and unrelated dirty or untracked files stay untouched.

### 14-Language Verification Matrix & Fail-Closed Policy

| Language | Compiler / Syntax Check | Test Runner |
| :--- | :--- | :--- |
| Python | `python -m py_compile` (+ `mypy`/`pyright` if configured) | `pytest` |
| TypeScript | `tsc --noEmit` | `vitest` / `jest` / `mocha` / `npm test` |
| JavaScript | `node --check` | `vitest` / `jest` / `mocha` / `npm test` |
| Go | `go vet` | `go test -short -count=1` |
| Rust | `cargo check` | `cargo test` |
| C# | `dotnet build` (supports `.sln`, `.slnx`, `Directory.Build.props`) | `dotnet test` |
| Java | `javac` / `mvn test-compile` / `gradle testClasses` | `mvn test` / `gradle test` |
| Kotlin | `kotlinc` / `mvn` / `gradle` | `gradle test` / `mvn test` |
| Swift | `swift build` | `swift test` |
| PHP | `php -l` | `phpunit` / `pest` / `artisan test` |
| C / C++ | `cmake --build` / `clang++` / `g++` / `gcc` syntax check | `ctest` |
| Ruby | `ruby -c` | `rspec` / `rails test` |
| Scala | `scalac` / `sbt Test/compile` | `sbt test` |

`verify-fix` fails closed: `verification_status` is set to `verified_pass` (`verified_ok=True`) **only** when applicable compilers/tests execute and pass with zero remaining broken callers (`verified_fail`, `unverified_missing_toolchain`, `unverified_no_checks`, or `unverified_checks_disabled` otherwise).

### Loopback Proxy Troubleshooting (`claude-code`)

If `ANTHROPIC_BASE_URL` points to an unreachable local proxy (for example `http://127.0.0.1:<port>`), Athena probes the loopback port first and fails fast in ~1–1.5s with an explicit diagnostic rather than hanging until CLI timeout. Start your local proxy or unset `ANTHROPIC_BASE_URL` (and run `claude /login` or configure an API key).

## Maintainer setup

### GitHub Release & Version Tagging

1. Tag a release commit (for example `git tag v1.4.1 && git push origin v1.4.1`).
2. Create a GitHub Release with release notes generated via `athena release-notes`.

### GitHub Marketplace listing

1. Make sure `action.yml` is at the repository root and the repository is public.
2. Tag a release (for example `v1.4.1`) and move a major tag (`v1`) to it.
3. On the release page choose *Publish this Action to the GitHub Marketplace*,
   pick a category, and accept the Marketplace developer agreement.

## Troubleshooting & FAQ

**My client says `uvx: command not found`.** Run `uvx --version` in a terminal.
If it is missing, install uv with `python -m pip install uv` and restart the
client. If only the client fails, set its `command` to the full path printed by
`command -v uvx` (macOS/Linux) or `(Get-Command uvx).Source` (PowerShell).

**Does MCP require Python 3.10?** Athena uses its built-in JSON-RPC server
on Python 3.9 for both stdio and Streamable HTTP. To use the official MCP
SDK, run Athena with Python 3.10 or newer, for example
`uvx --python 3.11 --from athena-mcp athena mcp`.

**How do I pass a Windows path with spaces?** Use the `athena mcp` subcommand
for `--allowed-root`. Replace the example with an existing project folder.
Keep the entire path in one JSON argument, with backslashes escaped:

```json
{
  "command": "uvx",
  "args": ["--from", "athena-mcp", "athena", "mcp", "--allowed-root", "C:\\Work\\My Project"]
}
```

**Why can't verification find my project's packages?** To select the project's
Python interpreter explicitly, run one of these from the project root before
launching Athena, or set the same absolute path in your client's environment:

```sh
export ATHENA_TARGET_PYTHON="$PWD/.venv/bin/python"
```

```powershell
$env:ATHENA_TARGET_PYTHON = (Resolve-Path ".venv\Scripts\python.exe").Path
```


## SARIF / GitHub Code Scanning

Export SARIF 2.1.0 and upload it to Code Scanning:

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
    with:
      fetch-depth: 0
  - run: pip install athena-mcp
  - run: athena breaking-changes . --format sarif --sarif-out athena.sarif
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: athena.sarif
```

`athena guard . --format sarif --sarif-out athena.sarif` exports staged guard findings the same way.
