<!-- mcp-name: io.github.aaryanrwt/athena -->

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/banner-v4.png" alt="Athena: Local-First Git and AST Intelligence" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Stop Claude Code and Cursor from silently breaking callers or deleting tests to fake a green build.</em>
</p>

<p align="center">
  <strong>English</strong> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.zh-CN.md">简体中文</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.hi.md">हिन्दी</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.es.md">Español</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.fr.md">Français</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.ar.md">العربية</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.pt.md">Português</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.ru.md">Русский</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.ja.md">日本語</a> |
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/i18n/README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#how-it-works"><img alt="Athena: Local-First, Python and Rust, MCP Server with 18 Tools, AST and Graph across 14 Languages, Verified Fixes with 0 False Greens" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/athena-mcp/"><img alt="PyPI" src="https://img.shields.io/pypi/v/athena-mcp?style=flat-square&color=111827&label=pypi" /></a>
  <a href="https://pepy.tech/projects/athena-mcp"><img alt="PyPI Downloads" src="https://static.pepy.tech/personalized-badge/athena-mcp?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads" /></a>
  <a href="https://github.com/marketplace/actions/athena-breaking-change-audit"><img alt="GitHub Marketplace" src="https://img.shields.io/badge/marketplace-athena--action-111827?style=flat-square&logo=githubactions&logoColor=white" /></a>
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/activity.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/blob/main/LICENSE"><img alt="License" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/badges/xerj.svg" height="20" /></a>
  <a href="https://glama.ai/mcp/servers/aaryanrwt/athena"><img alt="Athena MCP server quality and maintenance score on Glama" src="https://glama.ai/mcp/servers/aaryanrwt/athena/badges/score.svg" height="20" /></a>
</p>

<p align="center">
  <a href="#installation"><strong>Install</strong></a> &nbsp;·&nbsp;
  <a href="#quick-start"><strong>Quick Start</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/cli-examples.md"><strong>CLI Reference</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/aaryanrwt/athena/blob/main/docs/integrations.md"><strong>Integrations</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/aaryanrwt/athena/blob/main/CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## Demo

<p align="center">
  <img src="https://raw.githubusercontent.com/aaryanrwt/athena/main/assets/athena-cli-demo.gif" alt="Athena CLI 50-second live demo: breaking rename detected, fixed deterministically, and verified fail-closed" width="100%" />
</p>

<p align="center">
  <sub>50-second live CLI walkthrough: breaking rename detected, fixed deterministically, and verified fail-closed.</sub>
</p>

## Table of Contents

- [Overview](#overview)
- [Built for AI Coding Agents](#built-for-ai-coding-agents)
- [Why Not Just Use Another Tool?](#why-not-just-use-another-tool)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [How It Works](#how-it-works)
- [CI Integration](#ci-integration)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## Overview

You rename one function. Your `git diff` is two lines. Three files away, production breaks.

```diff
# shop/pricing.py (looks harmless in code review)
- def get_price(item: str, qty: int) -> float:
+ def fetch_price(item: str, qty: int) -> float:
```

```text
# shop/cart.py (never opened, broken at runtime)
ImportError: cannot import name 'get_price' from 'shop.pricing'
```

**Athena** is a local-first MCP server and CLI guardrail for AI coding agents (Claude Code, Cursor, Claude Desktop, and VS Code). When an agent or teammate edits a function, Athena traces every broken caller across 14 languages, blocks test-weakening edits, verifies against your real compilers and tests, and rolls back bit-for-bit on any failure. Everything runs locally with zero cloud uploads and no vector databases.

- **Stop agents from cheating tests:** AST-level assertion guards reject deleted asserts, deleted 0-assert smoke tests, dropped `unittest` `self.assert*` calls, and injected `skip`/`xfail` markers.
- **Catch every broken caller:** Static AST caller tracing across 14 languages (0 crashes across 160 real `NVIDIA/SkillEvaluator` commits and 120 OpenAI, Microsoft, and Anthropic commits), plus `**kwargs` and YAML/Jinja reference warnings.
- **Run only the tests that matter:** Ranked impacted-test selection (98.55% top-20 recall across 156 `NVIDIA/SkillEvaluator` test-modifying commits).
- **Auto-fix only what is provably safe:** Deterministic codemods for safe renames and keyword-only migrations (0 false safe edits across 374 audited commits), with bounded AI repair for semantic refactors.
- **Never trust a fake green check:** Strictly fail-closed verification across 13 live language toolchains (0 false greens; missing toolchains or disabled checks never pass).
- **Roll back cleanly on any failure:** 100% bit-exact restoration preserving line endings, BOMs, and dirty working trees.

**Real-world catches (verified on public open-source repos):**

- **`openai/openai-agents-python@0d4a52b56`:** Removing `usage_delta` left **13 broken call sites across 4 files** (`run.py`, `agent_runner_helpers.py`, `run_loop.py`, `test_usage.py`). Athena pinpointed all 13 callers, cleared 13/13 AST call sites, caught a remaining behavioral test failure via `verify-fix`, and rolled every byte back cleanly.
- **`NVIDIA/SkillEvaluator` (160 consecutive commits):** **0 crashes**, **99.56%** avg AST parse coverage, **0 false safe edits**, **98.55% (408/414)** top-20 impacted-test recall, and **5/6 (83.3%)** clean-baseline closed-loop AI repairs verified green with **100%** bit-exact rollback on failures. See [docs/evaluation.md](docs/evaluation.md).

## Built for AI Coding Agents

Drop Athena into Claude Desktop, Cursor, or Claude Code in 10 seconds with `uvx` (zero cloning, zero API keys):

```json
{
  "mcpServers": {
    "athena": {
      "command": "uvx",
      "args": ["athena-mcp", "--allowed-root", "/path/to/your/repo"]
    }
  }
}
```

- **Workspace-jailed MCP server:** 18 tools, 6 resources, and 4 workflow prompts over `stdio` or loopback HTTP, with `--allowed-root` path jailing and true zero-write `--read-only` mode.
- **Bounded semantic repair:** `athena repair` hands enclosing-function caller slices, the full definition diff, and read-only candidate context to your active MCP client (`--provider handoff`), local Ollama models, or any OpenAI-compatible endpoint.
- **Fail-closed safety loop:** Every AI edit is checked for syntax errors and test-assertion weakening, verified against real compilers and tests, and rolled back bit-for-bit if verification fails.

**Claude Code plugin:** install the MCP server, the `git commit`/`git push` `PreToolUse` guard, and the `/athena:athena-audit` skill in one step ([details](docs/integrations.md#claude-code-plugin-one-command-install)):

```text
/plugin marketplace add aaryanrwt/athena
/plugin install athena@athena
```

```bash
# Auto-generate MCP config for Cursor, Claude Desktop, or VS Code
athena init-mcp cursor

# Run a strict read-only, workspace-jailed MCP server (zero .athena/ disk writes)
athena-mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

<details>
<summary><strong>AI Repair CLI Commands &amp; Provider Options</strong></summary>

```bash
# Hand bounded context to any active MCP client (zero extra API keys)
athena repair . --base main --target WORKING_TREE --provider handoff

# Any local model through Ollama
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-local-model> --apply

# Any OpenAI-compatible HTTP endpoint
athena repair . --base main --target WORKING_TREE --provider openai-compat \
  --base-url <endpoint-url> --model <your-model> --apply
```

Live-verified providers: `handoff`, `ollama`, and `openai-compat` (use `--provider auto` to detect what is available). Athena does not require any specific model; pass `--model` or set `ATHENA_AI_MODEL` / `ATHENA_OLLAMA_MODEL` for whichever model fits your hardware. Experimental CLI adapters (`claude-code`, `codex`, `cursor`, `hermes`, `pi`) and direct `anthropic` HTTP are mock/preflight-tested only and need community contributors with active subscriptions to verify live (see [CONTRIBUTING.md](CONTRIBUTING.md)).

On machines with limited GPU memory, keep detection and verification local and use `handoff` or a hosted endpoint for complex semantic refactors.

</details>

## Why Not Just Use Another Tool?

| Why not just... | What it misses | What Athena adds |
| :--- | :--- | :--- |
| **Run the full test suite?** | Only catches breaks your tests happen to cover. Untested callers ship broken, and full suites are slow. | Maps every caller statically (tested or not) and runs only the impacted tests. |
| **Rely on `mypy`, `pyright`, or `tsc`?** | One language at a time. Misses dynamic code and YAML/Jinja references. Does not select tests, fix, or roll back. | Uses your type checker as one verification step inside a 14-language detect, fix, verify loop. |
| **Use griffe?** | Python only. Diffs public API signatures but does not trace callers inside your repo or repair them. | Traces in-repo callers across 14 languages, then fixes and verifies them. |
| **Use ast-grep or a codemod?** | You must already know what broke and write the pattern yourself. No verification afterward. | Detects what broke from the Git diff, generates the patch, and verifies it. |
| **Use my IDE's rename refactor?** | Only works if the rename happens in your editor. No help when a teammate or AI agent already pushed the change. | Audits any diff from any source, in the terminal, in CI, or over MCP. |
| **Use semantic-release?** | Picks a version from commit messages. Trusts the message and never inspects the code. | `athena semver-check` derives the required bump from the actual AST changes. |
| **Let my AI agent fix it?** | Agents miss files they never opened and sometimes weaken tests to report success. | Bounded context, AST assertion guards, real compiler and test verification, and bit-exact rollback. |

## Installation

Requires Python 3.9 or later (verified across Python 3.9 to 3.15) and Git.

```bash
# Recommended: install from PyPI with Tree-sitter AST grammars for all 14 languages
pip install "athena-mcp[ast]"

# Lightweight install (pure Python structural fallback parser)
pip install athena-mcp

# Zero-install MCP server via uvx (requires uv: https://docs.astral.sh/uv/)
uvx athena-mcp --allowed-root /path/to/your/repo
```

**One-command staged safety gate (`v1.4.5`):**

```bash
# Checks breaking changes, secrets (.env/.claude/settings.local.json),
# new dependencies, inline snapshots, assertion ledger, and diff bloat
athena guard .

# Intercept destructive shell commands in PreToolUse hooks
athena guard . --command "git push --force origin main"
```

**One-click MCP install:**
[Cursor](https://cursor.com/en/install-mcp?name=athena&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJhdGhlbmEtbWNwIl19) ·
[VS Code](https://insiders.vscode.dev/redirect/mcp/install?name=athena&config=%7B%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22athena-mcp%22%5D%7D) ·
Claude Code: `claude plugin install athena --marketplace aaryanrwt/athena`

Run `athena doctor .` to confirm your environment. For local development from source: `git clone https://github.com/aaryanrwt/athena.git && cd athena && pip install -e ".[ast,dev]"`.

## Quick Start

Run these commands from the root of a Git repository after [installing the CLI](#installation).
The `uvx` MCP setup above launches the server on demand; it does not put `athena` on your PATH.
To try the repository map without a separate CLI installation, run
`uvx --from athena-mcp athena map .` from the repository root.

```bash
# Map the repository and query the code graph
athena map .
athena graph . --query "auth"

# Detect breaking changes, affected callers, and generate a dark-mode zero-JS HTML blast-radius map
athena check --staged
athena check --staged --hard-only  # Ignore advisories such as new validation exceptions
athena breaking-changes . --base main --target HEAD --hard-only
athena report . --html --base main --target HEAD --output blast-radius.html

# Preview deterministic fixes and find impacted tests
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# Run the unified staged guardrail (breaking changes, new dependencies, snapshots & assertion ledger)
athena guard .
athena ledger snapshot .

# Verify with compilers, type checkers, and impacted tests
athena verify-fix . --base main --target WORKING_TREE
```

## Visual Blast-Radius Report (HTML)

Generate a single-file, dark-mode report with zero JavaScript and zero external CDNs:

```bash
athena report . --html --base main --target HEAD --output blast-radius.html
# Optional: hide behavioral/decorator advisories and show only hard call-site breaks
athena report . --html --base main --target HEAD --hard-only --output hard-breaks.html
```

What it shows:
- **5-card KPI strip:** Hard Call Breaks, Advisories, Affected Callers, Impacted Files, and Parse Coverage.
- **Inline SVG Blast-Radius Map:** Changed symbols mapped to every impacted caller file, with hover tooltips (`file:line` and call counts).
- **CSS-only filter tabs:** Switch between `All`, `Hard Call Breaks`, and `Advisories` offline in any browser under a strict `default-src 'none'; style-src 'unsafe-inline'` CSP.

## How It Works

```mermaid
flowchart LR
    Map["Map and Graph"] --> Detect["Detect Breaking Changes"]
    Detect --> Fix["Fix or Repair"]
    Fix --> Verify["Verify or Roll Back"]
```

<details>
<summary><strong>Pipeline Details, Supported Languages (14), and Core Commands</strong></summary>

1. **Map.** `athena map` and `athena graph` index exports and call sites into a local graph at `.athena/graph.json`.
2. **Detect.** `athena breaking-changes` identifies removed symbols, new required parameters, changed defaults, and argument shifts, then traces every affected caller (including stale imports of removed Python symbols). Dynamic code paths such as `getattr`, `eval`, and non-Python YAML/Jinja template references (`.yml`, `.yaml`, `.j2`, `.jinja`, `.jinja2`) are reported as partial rather than silently ignored.
3. **Fix.** `athena fix` applies patches only when they are provably safe (for example, 1-to-1 renames only when parameter names, order, kinds, and defaults match). Semantic or signature-changing refactors are routed to review or to AI-assisted repair, and if a mechanical patch fails verification it rolls back and hands the findings to AI instead of stopping with zero tasks.
4. **Verify.** `athena verify-fix` runs the relevant toolchain (for example `pytest`, `mypy`, `go test`, `cargo test`, `tsc`, `dotnet test`, `mvn test`) and returns `verified_pass` only when checks ran and passed. Missing toolchains or disabled checks (including `--no-tests` when only syntax checks ran for an active breaking change) fail closed as `unverified_missing_toolchain` or `unverified_checks_disabled`, and `verified_pass` confidence is automatically downgraded when non-Python template or config references exist for a changed symbol.

**Supported languages:** Python, TypeScript, JavaScript, Go, Rust, C#, Java, Kotlin, Swift, PHP, C, C++, Ruby, and Scala.

| Command | Purpose |
| :--- | :--- |
| `athena map` / `athena graph` | Architectural overview and code graph queries |
| `athena breaking-changes` | AST diff audit with caller blast radius |
| `athena affected-tests` | Ranked impacted test selection |
| `athena fix` | Preview or apply deterministic safe patches |
| `athena repair` | Closed-loop deterministic and AI repair with rollback |
| `athena verify-fix` | Compiler, type checker, test, and AST re-audit |
| `athena check` / `athena semver-check` | Pre-commit and CI release gates (JSON, SARIF, HTML) |
| `athena doctor` | Environment and toolchain diagnostics |

The full reference for all 21 subcommands is in [docs/cli-examples.md](docs/cli-examples.md).

</details>

## CI Integration

GitHub Actions (live on [GitHub Marketplace](https://github.com/marketplace/actions/athena-breaking-change-audit)):

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.5
```

Docker, pre-commit hooks, optional Rust acceleration, and provider configuration are covered in [docs/integrations.md](docs/integrations.md).

## Documentation

- [CLI Reference](docs/cli-examples.md)
- [Evaluation and Methodology](docs/evaluation.md)
- [Integrations: CI, Docker, MCP, AI Providers](docs/integrations.md)
- [Changelog](CHANGELOG.md)
- [Security Policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)

## Contributing

Athena is Apache-2.0 and developed in the open. Bug reports, new language fixtures, documentation fixes, and live verification of experimental AI providers are all welcome.

- Read [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow, test commands, and current system limitations.
- Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
- Open an issue with a minimal reproduction, or send a pull request that includes a regression test.

## Contributors

Thank you to everyone who has contributed code, fixes, translations, tests, and feedback to Athena.

<p align="center">
  <a href="https://github.com/aaryanrwt"><img src="https://avatars.githubusercontent.com/u/288249738?v=4&s=96" width="60" height="60" alt="@aaryanrwt" /></a>
  <a href="https://github.com/atom2558"><img src="https://avatars.githubusercontent.com/u/172835377?v=4&s=96" width="60" height="60" alt="@atom2558" /></a>
  <a href="https://github.com/alok-404"><img src="https://avatars.githubusercontent.com/u/301439027?v=4&s=96" width="60" height="60" alt="@alok-404" /></a>
  <a href="https://github.com/Gh0stlyKn1ght"><img src="https://avatars.githubusercontent.com/u/26194374?v=4&s=96" width="60" height="60" alt="@Gh0stlyKn1ght" /></a>
  <a href="https://github.com/Moaz-Khur"><img src="https://avatars.githubusercontent.com/u/368934845?v=4&s=96" width="60" height="60" alt="@Moaz-Khur" /></a>
  <a href="https://github.com/limeefun"><img src="https://avatars.githubusercontent.com/u/132744350?v=4&s=96" width="60" height="60" alt="@limeefun" /></a>
  <a href="https://github.com/anjalisrgi"><img src="https://avatars.githubusercontent.com/u/161213844?v=4&s=96" width="60" height="60" alt="@anjalisrgi" /></a>
  <a href="https://github.com/Anshtanwar8882"><img src="https://avatars.githubusercontent.com/u/182049157?v=4&s=96" width="60" height="60" alt="@Anshtanwar8882" /></a>
  <a href="https://github.com/luckey8031"><img src="https://avatars.githubusercontent.com/u/362657962?v=4&s=96" width="60" height="60" alt="@luckey8031" /></a>
  <a href="https://github.com/loaff123"><img src="https://avatars.githubusercontent.com/u/133622825?v=4&s=96" width="60" height="60" alt="@loaff123" /></a>
  <a href="https://github.com/lw-liuwang"><img src="https://avatars.githubusercontent.com/u/90660621?v=4&s=96" width="60" height="60" alt="@lw-liuwang" /></a>
  <a href="https://github.com/etolip"><img src="https://avatars.githubusercontent.com/u/101134946?v=4&s=96" width="60" height="60" alt="@etolip" /></a>
  <a href="https://github.com/hcyinnn"><img src="https://github.com/hcyinnn.png?size=96" width="60" height="60" alt="@hcyinnn" /></a>
  <a href="https://github.com/sribalan98"><img src="https://github.com/sribalan98.png?size=96" width="60" height="60" alt="@sribalan98" /></a>
</p>

<p align="center">
  <sub>
    <a href="https://github.com/aaryanrwt">@aaryanrwt</a> ·
    <a href="https://github.com/atom2558">@atom2558</a> ·
    <a href="https://github.com/alok-404">@alok-404</a> ·
    <a href="https://github.com/Gh0stlyKn1ght">@Gh0stlyKn1ght</a> ·
    <a href="https://github.com/Moaz-Khur">@Moaz-Khur</a> ·
    <a href="https://github.com/limeefun">@limeefun</a> ·
    <a href="https://github.com/anjalisrgi">@anjalisrgi</a> ·
    <a href="https://github.com/Anshtanwar8882">@Anshtanwar8882</a> ·
    <a href="https://github.com/luckey8031">@luckey8031</a> ·
    <a href="https://github.com/loaff123">@loaff123</a> ·
    <a href="https://github.com/lw-liuwang">@lw-liuwang</a> ·
    <a href="https://github.com/etolip">@etolip</a> ·
    <a href="https://github.com/hcyinnn">@hcyinnn</a> ·
    <a href="https://github.com/sribalan98">@sribalan98</a>
  </sub>
</p>

## License

Released under the [Apache 2.0 License](LICENSE). Maintained by [Aaryan Rawat](https://github.com/aaryanrwt).

<p align="center">
  <sub>Built with Python, Rust, and Tree-sitter · <a href="#athena">Back to top</a></sub>
</p>
