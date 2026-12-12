<p align="center">
  <img src="assets/banner-v4.png" alt="Athena: Local-First Git and AST Intelligence" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Your git diff says it is safe. Athena checks the callers.</em>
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

## Overview

Athena is a local-first CLI and MCP server that detects breaking API changes before they reach your main branch. It maps every caller affected by a change, applies safe deterministic fixes where the intent is unambiguous, and verifies the result against your real compilers and test suites. For semantic changes that static rules cannot resolve, Athena hands bounded, sandboxed context to an AI model or coding agent and rolls back bit-for-bit if verification fails.

Everything runs on your machine. There are no cloud uploads and no vector databases.

**Key capabilities**

- **Breaking-change detection** across 14 languages using Python `ast` and Tree-sitter, with full caller blast radius.
- **Impacted test selection** ranked by changed symbols and their callers.
- **Deterministic fixes** for mechanical refactors (renames, keyword changes, argument swaps, `None` guards, docstring sync) with zero false edits on real-world replays.
- **AI-assisted repair** through local Ollama models, any OpenAI-compatible HTTP endpoint, or zero-key MCP `handoff`.
- **Fail-closed verification** that reports success only when compilers and tests actually ran and passed.
- **Bit-exact rollback** that preserves line endings, BOMs, and unrelated uncommitted work.

## Table of Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [How It Works](#how-it-works)
- [AI-Assisted Repair](#ai-assisted-repair)
- [MCP and CI Integration](#mcp-and-ci-integration)
- [Benchmarks](#benchmarks)
- [Project Stats](#project-stats)
- [Documentation](#documentation)
- [Star History](#star-history)
- [License](#license)

## Installation

Requires Python 3.13 or later and Git.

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

## AI-Assisted Repair

`athena repair` sends only the affected caller slices, the full definition diff, read-only candidate context (from test imports and sibling files), and any files flagged by compiler or test errors to the model. Edits are restricted to an allowlist of files inside the repository, guarded against syntax errors and AST-level test assertion weakening, and verified before being kept.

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

> **Recommendation:** On machines with limited GPU memory, keep detection and verification local and use `handoff` or a hosted endpoint for complex semantic refactors.

## MCP and CI Integration

Athena exposes 18 MCP tools, 6 resources, and 4 workflow prompts over `stdio` or loopback HTTP.

```bash
# Generate client configuration (cursor, claude-desktop, vscode)
athena init-mcp cursor

# Start a strict read-only, workspace-jailed MCP server (zero .athena/ disk writes)
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only --allowed-root /path/to/workspace
```

GitHub Actions:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.1
```

Docker, pre-commit hooks, optional Rust acceleration, and provider configuration are covered in [docs/integrations.md](docs/integrations.md).

## Benchmarks

All results are measured on real open-source commit history. No results are filtered or simulated.

**Deterministic core (no AI)**

| Metric | Result |
| :--- | :--- |
| Big-tech audit (v1.4.1) | 120 commits across `openai/openai-python`, `microsoft/markitdown`, and `anthropics/anthropic-sdk-python` (0 crashes, 0 false safe edits, 82.50% top-20 test recall) |
| Multi-language historical replay | 74 commits, 15 repositories, 14 languages (0 crashes, 0 false edits across 94 commits, 60.75% top-20 / 79.56% unlimited recall) |
| Ground-truth precision/recall suite | 19 of 19 scenarios passed (100.0%) |
| False green verifications | 0 |
| Live toolchain verification | 13 of 14 languages |
| Rollback integrity | 100% bit-exact (18/18 audit + 128/128 live failed AI runs) |

**AI-assisted repair (reference models used in testing, not required defaults)**

*50 unfiltered Python commits across 11 repositories:*

| Reference model tested | Pass@1 | Pass@3 | Rollback integrity | False greens |
| :--- | :---: | :---: | :---: | :---: |
| `nemotron-3-ultra-550b` (hosted) | 6.0% | 8.0% | 46 of 46 | 0 |
| `qwen3:8b` (local, Ollama) | 4.0% | 8.0% | 46 of 46 | 0 |

*12 curated commits across 5 languages:*

| Reference model tested | Pass@1 | Pass@3 |
| :--- | :---: | :---: |
| `nemotron-3-ultra-550b` (hosted) | 50.0% | 50.0% |
| `laguna-xs-2.1` (hosted) | 16.7% | 33.3% |
| `qwen2.5-coder:7b` (local, Ollama) | 16.7% | 16.7% |

On `openai/openai-agents-python@0d4a52b56`, raising the per-task caller cap (`8 -> 12`) with pre-truncation error location preservation eliminated all 13 of 13 broken AST callers across 4 files (`nvidia/nemotron-3.5-bolt-e4b`), while fail-closed verification caught the remaining behavioral test mismatch and restored all bytes bit-for-bit.

The unfiltered suite is intentionally harder: most upstream breaking commits change several modules and tests together, so no caller-only repair can pass. In every unsuccessful case, verification rejected the change and the repository was restored exactly. Methodology, system limitations, and per-repository results are in [docs/evaluation.md](docs/evaluation.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## Project Stats

<p align="center">
  <img src="assets/stats/about.svg" width="400" alt="Athena v1.4.1 Overview" />
  <img src="assets/stats/summary.svg" width="400" alt="Athena Repository Stats" />
</p>
<p align="center">
  <img src="assets/stats/languages.svg" width="400" alt="Athena Codebase Languages" />
  <img src="assets/stats/weekly.svg" width="400" alt="Athena Weekly Commit Rhythm" />
</p>
<p align="center">
  <sub>Animated OLED purple cards generated from live repository metrics using <a href="https://github.com/pedrocatalao/github-cool-readme">github-cool-readme</a>.</sub>
</p>

## Documentation

- [CLI Reference](docs/cli-examples.md)
- [Evaluation and Methodology](docs/evaluation.md)
- [Integrations: CI, Docker, MCP, AI Providers](docs/integrations.md)
- [Changelog](CHANGELOG.md)
- [Security Policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)

## Star History

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="Athena Star History" src="assets/star-history.svg" width="100%" /></a>
</p>

## License

Released under the [Apache 2.0 License](LICENSE). Maintained by Aaryan Rawat.
