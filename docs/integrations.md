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
      - uses: aaryanrwt/athena@v1.4.0
```

Inputs: `base`, `target`, `install-source` (`git` default, or `local` to install
the checked-out ref), `ref`, `python-version`, `working-directory`,
`comment`, `fail-on-breaking`, `github-token`. Output: `breaking-changes` (count). Install optional multi-language AST support locally with `pip install -e ".[ast]"`, set `ATHENA_TREESITTER_DISABLE=1` to force the hardened structural fallback, or set `FAST_ANYTHING_DISABLE=1` to force pure-Python execution instead of local Rust PyO3 extensions.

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
    rev: v1.4.0   # use the latest release tag
    hooks:
      - id: athena-check
```

The hook runs `athena check --staged`.

## Athena + AI Closed-Loop Repair & Standalone Verification

Athena pairs **standalone deterministic analysis & mechanical fixes** (`athena fix` + `athena verify-fix`, zero LLM—built for breaking-change detection, caller tracing, impacted test selection, fail-closed verification, and zero-false-edit mechanical codemods such as 1-to-1 renames, kwarg renames, 2-arg swaps, `None` guards, and docstrings) with **`Athena + AI` repair** (`athena repair` / MCP `prepare_ai_repair_tasks` -> `verify_fix` or `run_ai_repair`, built for semantic, type, and multi-file contract migrations) across all **14 languages**:

- **Zero-key MCP `handoff` (`prepare_ai_repair_tasks` / `--provider handoff`):** Clone this repository and register Athena via `athena init-mcp` / `athena mcp` to emit compact per-caller repair slices (`context_radius=15`, `file_imports`, mechanical `TODO_VALUE` draft hints, impacted tests, and recommended verification commands) for Claude Code, Codex, Cursor, Hermes, Pi, or VS Code, then re-check via `verify_fix`.
- **Direct CLI & Local / HTTP Backends (`athena repair` / `run_ai_repair`):** Supports `claude-code`, `codex`, `hermes`, `pi`, `cursor`, local `ollama` (any locally installed model compatible with your hardware), `openai-compat`, `anthropic`, and `auto` provider discovery.
- **Guardrails & Bit-Exact Raw-Byte Rollback:** AI edits are jailed to `allowed_files`, snapped within `+-3` lines with `L<n>:` prefix stripping, checked against Python `ast.parse` (`SyntaxError` rejection) and test-cheat (`assert False`) rules, and executed under `Popen` process-tree timeout cleanup. Any non-passing repair restores modified files from raw byte snapshots (`capture_file_snapshots` / `restore_file_snapshots`) so CRLF, UTF-8 BOM bytes, and unrelated dirty or untracked files stay untouched.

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

`verify-fix` fails closed: `verification_status` is set to `verified_pass` (`verified_ok=True`) **only** when applicable compilers/tests execute and pass with zero remaining broken callers (`verified_fail`, `unverified_missing_toolchain`, or `unverified_no_checks` otherwise).

### Loopback Proxy Troubleshooting (`claude-code`)

If `ANTHROPIC_BASE_URL` points to an unreachable local proxy (for example `http://127.0.0.1:<port>`), Athena probes the loopback port first and fails fast in ~1–1.5s with an explicit diagnostic rather than hanging until CLI timeout. Start your local proxy or unset `ANTHROPIC_BASE_URL` (and run `claude /login` or configure an API key).

## Maintainer setup

### GitHub Release & Version Tagging

1. Tag a release commit (for example `git tag v1.4.0 && git push origin v1.4.0`).
2. Create a GitHub Release with release notes generated via `athena release-notes`.

### GitHub Marketplace listing

1. Make sure `action.yml` is at the repository root and the repository is public.
2. Tag a release (for example `v1.4.0`) and move a major tag (`v1`) to it.
3. On the release page choose *Publish this Action to the GitHub Marketplace*,
   pick a category, and accept the Marketplace developer agreement.
