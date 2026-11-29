<p align="center">
  <img src="assets/banner.png" alt="Athena: Local-First Git & AST Intelligence" width="100%" />
</p>

<h1 align="center">Athena</h1>

<p align="center">
  <em>Your git diff says it is safe. Athena checks the callers.</em>
</p>

<p align="center">
  <a href="#how-it-works">
    <img alt="Athena Telemetry: Local-First Core + Universal AI Repair, Python 3.13-3.15 + Rust, stdio 18 MCP Tools, Tree-sitter + Graph across 14 Languages, Closed-Loop Verify-Fix" src="assets/athena-pills-white.svg" width="100%" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml"><img alt="CI" src="https://github.com/aaryanrwt/athena/actions/workflows/athena-audit.yml/badge.svg?branch=main" /></a>
  <a href="https://github.com/aaryanrwt/athena/releases"><img alt="Release" src="assets/badges/release.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/stargazers"><img alt="GitHub Stars" src="assets/badges/stars.svg" /></a>
  <a href="https://github.com/aaryanrwt/athena/commits/main"><img alt="Last Commit" src="assets/badges/activity.svg" /></a>
  <a href="LICENSE"><img alt="License" src="assets/badges/license.svg" /></a>
  <br />
  <a href="https://m8ven.ai/mcp/aaryanrwt/athena?s=readme"><img alt="M8ven Score" src="https://m8ven.ai/badge/mcp/aaryanrwt/athena" height="20" /></a>
  <a href="https://hub.xerj.org/contributors/aaryanrwt"><img alt="XERJ Corpus Hub contributor" src="https://hub.xerj.org/contributors/aaryanrwt/badge.svg" height="20" /></a>
</p>

Athena is a local CLI and MCP server that catches breaking API changes across your codebase, generates safe mechanical fixes, and helps you—or your AI coding agent—repair broken callers and verify the result against real compilers and tests. Everything runs locally on your machine with no cloud uploads or vector databases.

---

## Install

Requires Python 3.13+ and Git.

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
pip install -e ".[ast]"   # includes optional Tree-sitter grammars across 14 languages
# or: pip install -e .    # lightweight regex/structural fallback without Tree-sitter
```

---

## Quick Start

**Standalone deterministic workflow (no LLM needed):**

```bash
# 1. Inspect repo map or search the local code graph
athena map .
athena graph . --query "auth"

# 2. Catch breaking API changes and affected callers before committing
athena check --staged
athena breaking-changes . --base main --target HEAD

# 3. Preview or apply safe deterministic fixes and find impacted tests
athena fix . --base main --target HEAD --format diff
athena affected-tests . --base main --target HEAD

# 4. Run compilers, typecheckers, impacted tests, and AST re-audit
athena verify-fix . --base main --target WORKING_TREE
```

**Athena + AI closed-loop repair (MCP agents, CLI tools, or any compatible model):**

Choose any local Ollama model, hosted OpenAI-compatible/Anthropic model, or agent CLI compatible with your hardware and provider (or use `--provider auto` for discovery):

```bash
# Option A: Hand bounded caller slices to your active MCP agent (Claude Code, Codex, Cursor, Hermes, Pi)
athena repair . --base main --target WORKING_TREE --provider handoff

# Option B: Closed-loop repair -> verify-fix -> bit-exact rollback (local Ollama or OpenAI-compatible HTTP endpoint)
athena repair . --base main --target WORKING_TREE --provider ollama --model <your-model> --apply
athena repair . --base main --target WORKING_TREE --provider openai-compat --base-url <endpoint-url> --model <your-model> --apply
```

---

## How It Works

```mermaid
flowchart LR
    Map["1. Map & Graph\n(14 Languages, Exports & Call Sites)"] --> Catch["2. Catch Breaks\n(AST + Callers + Tests)"]
    Catch --> Patch["3. Fix & Repair\n(Safe Codemods + Bounded AI)"]
    Patch --> Verify["4. Verify & Rollback\n(Compilers, Tests & Bit-Exact Restore)"]
```

1. **Map & trace without blind grepping:** `athena map` and `athena graph` index exports and call edges across **14 languages** (`Python`, `TypeScript`, `JavaScript`, `Go`, `Rust`, `C#`, `Java`, `Kotlin`, `Swift`, `PHP`, `C`, `C++`, `Ruby`, and `Scala`) into `.athena/graph.json`, tracking raw vs. compacted tokens locally (`athena gain`).
2. **Catch breaks across callers:** `breaking-changes` and `check --staged` pair Python `ast` and Tree-sitter (`git grep` prefiltered across large repos) to detect removed symbols, new required parameters, unguarded `None` defaults, named-argument shifts, self-recursion bugs, and stale docstrings—reporting dynamic code (`getattr`, `eval`) explicitly as `partial`.
3. **Select impacted tests accurately:** `affected-tests` ranks unit and E2E test files across all 14 languages using changed diff tokens, IDF weighting, 1-hop caller propagation, and source-helper/fixture exclusions.
4. **Fix, repair, and fail closed:**
   - **Standalone (`athena fix` + `athena verify-fix`, zero LLM):** Best for fast offline breaking-change detection & caller tracing across 14 languages, ranked `affected-tests` selection (`60.75%` top-20 / `79.56%` unlimited recall), fail-closed local compiler/test verification (`13/14` live OSS toolchains verified pass/fail, `0` false greens), and zero-false-edit deterministic mechanical refactors—applying verified `safe` patches (such as same-signature 1-to-1 symbol renames like `rails 8c3eac10f` `3/3` cross-package callers without AI, keyword argument renames, 2-arg positional swaps, literal `None` guards, `recursion_fix`, and Sphinx/Google/NumPy `docstring_sync`, with `0/94` false edits across real OSS replays) while routing semantic changes safely to `review_required` drafts (`compat_shim`, `migration_guide`).
   - **`Athena + AI` (`athena repair` / MCP `handoff` + `verify-fix`):** Best for semantic, type, and multi-file contract migrations that static rules cannot guess (new required domain parameters, changed return contracts, removed APIs). Sends compact bounded caller slices (`allowed_files` jailed, syntax & test-cheat guarded) to `handoff`, `ollama`, `claude-code`, `codex`, `hermes`, `pi`, `cursor`, `openai-compat`, or `anthropic` using any compatible model, iterates on real compiler and test failures, and restores raw file bytes bit-for-bit (`100%` rollback integrity) whenever verification does not pass.
   - **Fail-closed compiler & test verification (`athena verify-fix`):** Checks local compilers and impacted tests (`py_compile`/`mypy`/`pyright`/`pytest`, `go vet`/`go test`, `cargo check`/`cargo test`, `tsc`/`node --check`, `dotnet build`/`dotnet test`, `javac`/`mvn`, `kotlinc`, `swift build`, `php -l`/`phpunit`, `clang++`/`ctest`, `ruby -c`, `scalac`/`sbt`) and reports `verified_pass` **only** when checks actually ran and passed (`verified_fail`, `unverified_missing_toolchain`, or `unverified_no_checks` otherwise), preserving CRLF, UTF-8 BOM, and unrelated dirty edits on rollback.

| Command | Role |
| :--- | :--- |
| `athena map .` / `athena graph . --query "..."` | Compact architectural overview and subgraph queries |
| `athena breaking-changes . --base main --target HEAD` | Multi-language AST diff audit and caller blast radius |
| `athena affected-tests . --base main --target HEAD` | Ranked test impact selection across changed symbols & callers |
| `athena fix . --base main --target HEAD` | Preview (`--format diff`) or apply deterministic `safe` patches |
| `athena repair . --base main --target WORKING_TREE` | Closed-loop mechanical + bounded AI repair with rollback |
| `athena verify-fix . --base main --target WORKING_TREE` | Re-audit AST callers, local compilers, and impacted tests |
| `athena check --staged` / `athena semver-check` | Pre-commit and CI release gates (`json`, `sarif`, `--html`) |
| `athena doctor .` | Check Python, Git, MCP SDK, Tree-sitter, Rust kernels, AI providers, and toolchains |

All 21 CLI subcommands and example payloads are in [docs/cli-examples.md](docs/cli-examples.md).

---

## MCP & CI Integration

Athena exposes `18` MCP tools, `6` resources/templates, and `4` workflow prompts over `stdio` or loopback `streamable-http`:

```bash
# Generate MCP client config (after cloning this repo & installing with pip install -e ".[ast]")
athena init-mcp cursor   # or: claude-desktop, vscode (and use athena mcp for Claude Code / Codex / Hermes / Pi)

# Start a read-only, toolset-scoped MCP stdio server
athena mcp --toolsets git,graph,analysis,testing,evidence --read-only
```

GitHub Actions composite action (posts one updated summary comment per PR):

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    fetch-depth: 0
- uses: aaryanrwt/athena@v1.4.0
```

Optional Rust PyO3 kernels can be built locally with `python scripts/build_rust_accel.py` (`FAST_ANYTHING_DISABLE=1` reverts to pure Python). See [docs/integrations.md](docs/integrations.md) for Docker, pre-commit, loopback proxy checks, and AI provider setup.

---

## Verification & Benchmarks

All numbers below come directly from recorded replays on real open-source repositories, isolated rollback checks, live compiler/test verification, live AI closed-loop runs, CLI checks, and the offline pytest matrix:

- **14-Language Live Toolchain & Real-OSS Verification (`13 / 14` Live Pass/Fail + Fail-Closed Checks):** Live `verify-fix` verified `verified_pass` on clean edits and `verified_fail` on injected breaks across **`13 / 14`** installed toolchains on real OSS repositories: **Python** (`pallets/click`, `py_compile`+`mypy`+`pytest`), **Go** (`spf13/cobra`, `go vet`+`go test`), **Rust** (`tokio-rs/tokio`, `cargo check`+`cargo test`), **TypeScript** (`developit/mitt`, `tsc --noEmit`), **JavaScript** (`expressjs/express`, `node --check`+`mocha`), **C#** (`FluentValidation`, `dotnet build`+`dotnet test`), **Java** (`apache/commons-lang`, `mvn test-compile`+`test`), **C** (`DaveGamble/cJSON`, `cmake`+`ctest`), **C++** (`abseil/abseil-cpp`, `g++ -fsyntax-only`), **PHP** (`laravel/framework`, `php -l`), **Ruby** (`rails/rails`, `ruby -c`), **Kotlin** (`square/okhttp` standalone `DerHeader.kt`, `kotlinc`), and **Scala** (`typelevel/cats` standalone `ScalaVersionSpecificSyntax.scala`, `scalac`). **Swift** (`apple/swift-nio`) and missing **PHPUnit** / **RSpec** runners failed closed cleanly as `unverified_missing_toolchain`.
- **Time-Machine Standalone Replay (`74` General + `20` Mechanical-Refactor Real Commits):**
  - Across **`74`** historical breaking commits (`15` repos, `14` languages), standalone Athena delivered **`0` crashes**, **`540` targeted patches emitted**, **`0` false edits**, **`0` false greens** (`62` `verified_fail`, `11` `unverified_missing_toolchain`, `1` compatible `tokio` pass), and `affected-tests` recall of **`60.75%`** top-20 (`43/56`; **`79.56%`** `50/56` unlimited).
  - Across **`20`** mined mechanical-refactor commits (`12` OSS repos): **`0` false edits** (`0/94` combined across both real corpora). On true 1-to-1 same-signature renames such as `rails 8c3eac10f` (`IndexedRow.max_ord -> max_slot`), standalone `athena fix --apply` repaired **`3/3` (`100%`)** cross-package call sites with zero AI calls, while the remaining `19/20` commits altered parameter/return types or receivers and cleanly routed to `review_required` / `Athena + AI`.
- **Rollback Integrity Audit (`18 / 18` Bit-Exact + `34 / 34` + `92 / 92` Live AI Rollbacks):** Across `6` enterprise repositories x `3` failure/CRLF/BOM/dirty-tree properties, failed repairs restored exact `git status`/`git diff` bytes **`18 / 18` (`100%`)**, and all failed live AI runs restored cleanly bit-for-bit (`34 / 34` on the 12-commit multi-language suite and `92 / 92` across the 50-commit Python OSS suite).
- **Live `Athena + AI` Closed-Loop Benchmarks (`12`-Commit Cross-Language + `50`-Commit Unfiltered OSS Suite):**
  - **12-Commit Green-Baseline Cross-Language Benchmark (`48` Runs, `5` Languages):** Across `12` semantic/type/contract breaking commits in `click`, `itsdangerous`, `chi`, `bytes`, `commons-lang`, and `cJSON` (verified `verified_pass` on parent, `verified_fail` on break) using compatible local or hosted models: **`nvidia/nemotron-3-ultra-550b-a55b`** **`6 / 12` (`50.0%`) Pass@1 / Pass@3** (`5/6` exact upstream files, `6/6` rollbacks), **`poolside/laguna-xs-2.1`** **`2 / 12` (`16.7%`) Pass@1 -> `4 / 12` (`33.3%`) Pass@3** (`8/8` rollbacks), **`qwen2.5-coder:7b`** **`2 / 12` (`16.7%`) Pass@1 / Pass@3** (`10/10` rollbacks), and **`nvidia/nemotron-3.5-super-vl-120b-a12b`** (pre-`8192`-token fix) **`1 / 12` (`8.3%`) / `2 / 12` (`16.7%`)** (`10/10` rollbacks).
  - **50-Commit Unfiltered Real-History Python OSS Benchmark (`100` Runs Across `11` Repositories):** Evaluated after adding full `base -> target` definition/sibling diffs and dynamic compiler/test error-location slice injection (`click`, `werkzeug`, `pyjwt`, `rich`, `tenacity`, `itsdangerous`, `cachetools`, `marshmallow`, `boltons`, `pydantic-settings`, `structlog`, `50` double-gated commits): **`nvidia/nemotron-3-ultra-550b-a55b`** (`ATHENA_AI_ENABLE_THINKING=false`, `0` errors) achieved **`3 / 50` (`6.0%`) Pass@1 / `4 / 50` (`8.0%`) Pass@3** (`3/50` strict caller-only, solving multi-caller `werkzeug 40d4b4971` at iteration 2 via dynamic error feedback) with **`46 / 46` (`100%`)** bit-exact rollbacks; local **`qwen3:8b`** (`num_ctx=4096`) achieved **`2 / 50` (`4.0%`) Pass@1 / `4 / 50` (`8.0%`) Pass@3** (`3/50` strict caller-only, `46 / 46` bit-exact rollbacks, `1` `ReadTimeout`; `5 / 50` `10.0%` union). Because ~85% of raw upstream breaking commits split modules or change assertions across unapplied tests/files, automated `verify-fix` rejected partial rewrites with `0` false greens and `100%` bit-exact rollbacks.
  - *Observed network/adapter notes:* Groq (`api.groq.com`) returned `HTTP 403` from the test network (exercising Athena's `401`/`403`/`404` fast-fail rollback); NIM `glm-5.3-flash`, `kimi-k3.1-pro`, and `minimax-m3.1-flash` hit `ReadTimeout` on full repair prompts; `claude-code` unreachable-proxy preflight failed fast (`1.28s`), and `codex`/`hermes`/`pi`/`cursor` remain stub-verified (`Popen` JSON mocks).
- **Full CLI & 3-Mode Offline Pytest Matrix (`0` failures):** **`21 / 21`** active CLI commands plus `install`-removed gate (`22/22` checks) passed; offline pytest (`-m "not ollama"`) passed **`222 passed, 1 deselected`** in default Tree-sitter+Rust mode (`376.03s`), **`222 passed, 1 deselected`** under `FAST_ANYTHING_DISABLE=1` (`346.61s`), and **`219 passed, 3 skipped, 1 deselected`** under `ATHENA_TREESITTER_DISABLE=1` (`355.44s`), plus **`35 passed`** offline-Ollama CI parity check (`httpx.get` disabled).

Detailed per-repository tables, before/after baselines, and methodology live in [docs/evaluation.md](docs/evaluation.md).

---

## Documentation

- [CLI Examples](docs/cli-examples.md) · [Evaluation & Benchmarks](docs/evaluation.md) · [CI, Docker, MCP & AI Providers](docs/integrations.md)
- [Changelog](CHANGELOG.md) · [Security Policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Agent Skill](skills/athena/SKILL.md)

## Star History

<p align="center">
  <a href="https://github.com/aaryanrwt/athena/stargazers">
    <img alt="Athena Star History" src="assets/star-history.svg" width="100%" />
  </a>
</p>

**Maintainer:** Aaryan Rawat ([`aaryan28rwt@gmail.com`](mailto:aaryan28rwt@gmail.com)) · Apache-2.0 License ([LICENSE](LICENSE))
