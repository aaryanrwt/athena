<p align="center">
  <img src="assets/banner-v4.png" alt="Athena: Local-First Git and AST Intelligence" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Your git diff says it is safe. Athena checks the callers.</em>
</p>

<p align="center">
  <strong>English</strong> |
  <a href="docs/i18n/README.zh-CN.md">简体中文</a> |
  <a href="docs/i18n/README.hi.md">हिन्दी</a> |
  <a href="docs/i18n/README.es.md">Español</a> |
  <a href="docs/i18n/README.fr.md">Français</a> |
  <a href="docs/i18n/README.ar.md">العربية</a> |
  <a href="docs/i18n/README.pt.md">Português</a> |
  <a href="docs/i18n/README.ru.md">Русский</a> |
  <a href="docs/i18n/README.ja.md">日本語</a> |
  <a href="docs/i18n/README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#how-it-works"><img alt="Athena: Local-First, Python and Rust, MCP Server with 18 Tools, AST and Graph across 14 Languages, Verified Fixes with 0 False Greens" src="assets/athena-pills-v2.svg" width="100%" /></a>
</p>

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="assets/badges/ci.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="assets/badges/activity.svg" /></a>
  <a href="LICENSE"><img alt="License" src="assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven MCP Score" src="assets/badges/m8ven.svg" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="assets/badges/xerj.svg" height="20" /></a>
</p>

<p align="center">
  <a href="#installation"><strong>Install</strong></a> &nbsp;·&nbsp;
  <a href="#quick-start"><strong>Quick Start</strong></a> &nbsp;·&nbsp;
  <a href="docs/cli-examples.md"><strong>CLI Reference</strong></a> &nbsp;·&nbsp;
  <a href="docs/integrations.md"><strong>Integrations</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## Demo

<p align="center">
  <img src="assets/athena-cli-demo.gif" alt="Athena CLI 50-second live demo: breaking rename detected, fixed deterministically, and verified fail-closed" width="100%" />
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
- [Benchmarks](#benchmarks)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Star History](#star-history)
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

**Athena** is a local-first CLI and MCP server that catches every broken caller before merge, applies provably safe fixes, and verifies against your real compilers and tests. Everything runs on your machine with zero cloud uploads and no vector databases.

- **Catch every broken caller** across 14 languages (0 crashes across 160 real `NVIDIA/SkillEvaluator` commits and 120 OpenAI, Microsoft, and Anthropic commits).
- **Run only the tests that matter** ranked by changed symbols and callers (98.55% top-20 recall across 156 `NVIDIA/SkillEvaluator` test-modifying commits).
- **Auto-fix only what is provably safe** for mechanical refactors (0 false safe edits across 374 audited commits).
- **Stop AI agents from cheating tests** with AST-level assertion guards that block deleted asserts and skip markers.
- **Never trust a fake green check** with fail-closed verification across 13 live language toolchains (0 false greens).
- **Roll back cleanly on any failure** with 100% bit-exact restoration preserving line endings, BOMs, and dirty trees.

## Built for AI Coding Agents

AI coding tools edit files fast, miss callers in files they never opened, and sometimes weaken tests just to report a passing run. Athena acts as a local, deterministic guardrail between your agent and your main branch.

- **Workspace-jailed MCP server:** 18 tools, 6 resources, and 4 workflow prompts over `stdio` or loopback HTTP, with `--allowed-root` path jailing and true zero-write `--read-only` mode.
- **Bounded semantic repair:** `athena repair` hands only affected caller slices, the full definition diff, and read-only candidate context to your active MCP client (`--provider handoff`), local Ollama models, or any OpenAI-compatible endpoint.
- **Fail-closed safety loop:** Every AI edit is checked for syntax errors and test-assertion weakening, verified against real compilers and tests, and rolled back bit-for-bit if verification fails.

```bash
# Connect to Cursor, Claude Desktop, or VS Code
athena init-mcp cursor

# Run a strict read-only, workspace-jailed MCP server (zero .athena/ disk writes)
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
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
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"
```

The `[ast]` extra installs Tree-sitter grammars for all 14 languages. Use `pip install -e .` for a lightweight install with a structural fallback parser. Run `athena doctor .` to confirm your environment.

## Quick Start

```bash
# Map the repository and query the code graph
athena map .
athena graph . --query "auth"

# Detect breaking changes and affected callers
athena check --staged
athena breaking-changes . --base main --target HEAD

# Preview deterministic fixes and find impacted tests
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# Verify with compilers, type checkers, and impacted tests
athena verify-fix . --base main --target WORKING_TREE
```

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

GitHub Actions:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.2
```

Docker, pre-commit hooks, optional Rust acceleration, and provider configuration are covered in [docs/integrations.md](docs/integrations.md).

## Benchmarks

**Real-world before and after (`openai/openai-agents-python@0d4a52b56`)**

- **The change:** Removing `usage_delta` left **13 broken call sites** across 4 files (`src/agents/run.py`, `src/agents/run_internal/agent_runner_helpers.py`, `src/agents/run_internal/run_loop.py`, and `tests/test_usage.py`).
- **Without Athena:** A quick diff review misses downstream callers until CI or production fails.
- **With Athena:** `athena breaking-changes` pinpointed all 13 callers with exact file and line numbers, `athena repair` cleared all 13 of 13 broken AST call sites, and fail-closed `athena verify-fix` caught the remaining behavioral test mismatch and restored every byte bit-for-bit.

**Deterministic core (measured on real open-source commit history)**

| Benchmark | Result | What it verifies |
| :--- | :--- | :--- |
| **Fresh enterprise audit (v1.4.2)** | **160 commits (`NVIDIA/SkillEvaluator`)** | 0 crashes, 99.56% avg AST parse coverage, 0 false safe edits, 98.55% (408/414) top-20 test recall; closed-loop AI repair verified 5/8 (62.5%) overall and 5/6 (83.3%) on clean-baseline cases with 100% bit-exact rollback. |
| **Big-tech audit (v1.4.1)** | **120 commits** | OpenAI, Microsoft, and Anthropic repositories: 0 crashes, 0 false safe edits, 82.5% top-20 recall. |
| **Multi-language replay** | **74 commits · 14 languages** | 15 open-source repositories audited: 0 false edits across 94 commits, 79.56% max recall. |
| **Ground-truth suite** | **19 / 19 (100%)** | Precision and recall accuracy suite: every breaking-change and caller scenario passed. |
| **False green verifications** | **0 false greens** | Strictly fail-closed: missing toolchains and disabled checks never pass. |
| **Live toolchain checks** | **13 / 14 languages** | Real local compilers and test runners: Python, Go, Rust, TS, JS, C#, Java, C/C++ and more. |
| **Rollback integrity** | **100% bit-exact** | 18/18 audit runs and 128/128 failed AI runs restored, with SHA-256 identical bytes, CRLF, and BOM preserved. |

Full AI repair model benchmarks (Pass@1 and Pass@3 across 50 unfiltered and 12 curated commits), unfiltered failure analysis, reproduction methodology, and system limitations are documented in [docs/evaluation.md](docs/evaluation.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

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

## Star History

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="assets/star-history.svg" width="100%" /></a>
</p>

## License

Released under the [Apache 2.0 License](LICENSE). Maintained by [Aaryan Rawat](https://github.com/aaryanrwt).

<p align="center">
  <sub>Built with Python, Rust, and Tree-sitter · <a href="#athena">Back to top</a></sub>
</p>
