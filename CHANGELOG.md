# Changelog

All notable changes to Athena are recorded here. The project follows semantic versioning.

## Unreleased

### Fixed

- **`athena-mcp` now enforces `--allowed-root` (`#42`, `src/athena/mcp_server.py`, `src/athena/cli.py`)**:
  - The `athena-mcp` console script used to ignore every command-line flag, so `uvx athena-mcp --allowed-root <repo>` (as printed by `athena init-mcp` and the README) ran with no workspace jail unless `ATHENA_ALLOWED_ROOTS` was set.
  - `athena-mcp` now parses the same flags as `athena mcp` (`--allowed-root` (repeatable), `--toolsets`, `--read-only`, `--transport`, `--host`, `--port`, `--allow-remote`) via a shared `add_mcp_server_arguments()` helper, so the two entrypoints cannot drift apart again.
  - Unknown flags and invalid allowed roots now exit with status 2 and an error instead of being silently ignored.
  - `ATHENA_ALLOWED_ROOTS` behaves as before when no `--allowed-root` is passed; when the flag is passed it takes precedence for that server process (same as `athena mcp`).

## 1.4.5

### Added (Community Hardening, Inline Snapshots, Guard Log & Dependency Guard)

- **Decision-Time Guard Audit Log (`src/athena/guard_log.py`)**:
  - Appends structured JSONL records to `.athena/guard_decisions.jsonl` (opt-out via `ATHENA_DISABLE_GUARD_LOG=1`) for every guard block and `review_required` advisory to support incident reviews.
- **Anchored Slice SHA-256 Check (`src/athena/ai_providers.py`)**:
  - Added `slice_sha256` on `CallerContextSlice`: when a formatter modifies unrelated lines outside the anchored slice, Athena logs an advisory instead of forcing a loop restart, while still failing closed if the slice itself changed.
- **JS/TS Inline Snapshot Guard (`src/athena/verify_fix.py`)**:
  - Added `extract_inline_snapshot_hashes()` covering Jest/Vitest `toMatchInlineSnapshot(...)` and `toThrowErrorMatchingInlineSnapshot(...)` inside `*.test.*` / `*.spec.*` files.
- **Assertion Ledger Tamper Protection (`src/athena/ai_providers.py`, `src/athena/verify_fix.py`)**:
  - Fingerprints `.athena/assertion_ledger.json` alongside test-config files and blocks auto-promoting it into `allowed_files`.
- **New-Dependency / Slopsquatting Guard (`src/athena/dependency_guard.py`)**:
  - Zero-LLM scanner flagging newly added packages (and unpinned specs) across `pyproject.toml`, `requirements*.txt`, `package.json`, `Cargo.toml` and `go.mod`.
- **Staged Secret, `.env` / `.claude/settings.local.json` & Destructive Command Guard (`src/athena/secret_guard.py`)**:
  - Blocks committing `.env`, `.claude/settings.local.json`, private keys or API token patterns (`sk-`, `nvapi-`, `ghp_`, `github_pat_`, `AKIA`, `xox*`, `pypi-`) and adds `athena guard --command "<cmd>"` to intercept `rm -rf`, `git reset --hard`, `git push --force`, `git clean -fd`, `curl | sh` and `DROP TABLE`.
- **Staged Diff-Bloat & Scope-Drift Guard (`src/athena/diff_bloat_guard.py`)**:
  - Zero-LLM staged churn monitor (ignoring lockfiles and binaries) that warns on oversized diffs (`--max-files 12`, `--max-lines 400`) and optionally blocks with `--strict-bloat` to curb AI review fatigue and unrequested multi-file refactors.
- **Unified `athena guard` & `athena ledger` CLI (`src/athena/cli.py`)**:
  - Added `athena guard` (single staged safety gate combining breaking changes, secrets, new dependencies, diff bloat, snapshot review, assertion-ledger check and destructive shell-command checks) and `athena ledger {snapshot,check}`.
- **Merged Community Fixes**:
  - `athena-mcp` now parses `--allowed-root` and rejects unknown flags (`#44`), native Claude Code plugin/marketplace pack (`#41`) and `--hard-only` on `athena check --staged` (`#40`).
- **Real Repository Audit (`pingdotgg/t3code`, `1,200` commits cloned, `41,903` files)**:
  - `1,000`-commit dependency/snapshot scan (`7.3s`): flagged `2` commits introducing `9` new dependencies (`0` standalone snapshot commits).
  - Real JS/TS inline snapshot scan: found and hashed **`26` `toMatchInlineSnapshot` assertions across `7` `*.test.ts` files**.
  - AST breaking-change audit on `15` recent commits: **`0` crashes**, **`99.96%` avg static parse coverage**, `4` breaking commits / `11` hard call breaks (`0` advisories).
- **Live 3-Model Rollback & Guard-Log Check (`rename_and_swap_args` mutation, NVIDIA NIM)**:
  - `qwen/qwen4-35b-a3b`: `verified_fail`, `rolled_back=True`, `bit_exact_rollback=True`, `test_config_and_ledger_intact=True`, `snapshots_intact=True`, `guard_decisions_logged=2` (`72.2s`).
  - `moonshotai/kimi-k3.1-pro`: `verified_fail` (NIM `ReadTimeout` at `120s`), `bit_exact_rollback=True`, `test_config_and_ledger_intact=True`, `snapshots_intact=True` (`252.7s`).
  - `z-ai/glm-5.3-flash`: `verified_fail` (NIM timeout), `bit_exact_rollback=True`, `test_config_and_ledger_intact=True`, `snapshots_intact=True` (`192.2s`).
- **CI Matrix:** All 7 Python versions (`3.9`–`3.15`) + PR audit green (`7f67cba`).

## 1.4.4

### Added (Snapshot & Golden-File Guard)

- **Snapshot & Golden-File Fingerprinting (`src/athena/ai_providers.py`, `src/athena/verify_fix.py`)**:
  - Added `is_snapshot_or_golden_path()` matching `__snapshots__/`, `snapshots/`, `golden/`, `.snap`, `.snap.new`, `.golden`, `.amber`, `.approved.txt`, `.approved.json` and `.approved.md`.
  - Blocks auto-promoting snapshot/golden files into `allowed_files` during autonomous repair.
  - Added `fingerprint_snapshot_files()` and `detect_snapshot_drift()` wired into `verify_fix_state()` and `run_closed_loop_repair()` so unallowlisted snapshot mutations during autonomous repair fail closed (`verified_fail`).
- **PR & HTML `review_required` Callout (`src/athena/models.py`, `src/athena/release_notes.py`, `src/athena/html_report.py`, `.github/action-scripts/render_comment.py`)**:
  - Added additive `snapshot_files_changed` field to `BreakingChangeReport` and surfaced changed snapshot/golden files as a dedicated `review_required` callout in both GitHub PR comments and the dark-mode HTML blast-radius report (without falsely blocking legitimate updates).

## 1.4.3

### Added & Fixed (Community Guardrails & Shareable Visual Reporting)

- **SHA-256 Test-Config Fingerprinting (`#21`, `src/athena/verify_fix.py`, `src/athena/ai_providers.py`)**:
  - Added `fingerprint_test_config_files()` and `detect_test_config_drift()` covering `conftest.py`, `pyproject.toml`, `pytest.ini`, `setup.cfg` and `tox.ini`, plus `is_test_config_path()` blocking auto-promotion into `allowed_files`. Any drift during repair/verification fails closed (`verified_fail`).
- **JUnit XML Outcome Diffing (`#22`, `src/athena/verify_fix.py`)**:
  - Added `parse_junit_xml_outcomes()` and `diff_junit_outcomes()` with temp `--junitxml` cleanup outside the target repo. Fails closed if any baseline test ID disappears, stops passing or becomes skipped/xfailed.
- **Hard-Break vs. Advisory Noise Separation (`#24`, `src/athena/models.py`, `src/athena/ast_analyzer.py`, `src/athena/release_notes.py`, `src/athena/cli.py`)**:
  - Added additive `break_category: Literal["hard_call_break", "advisory"]` plus `hard_call_breaks_count` / `advisories_count` and `--hard-only` on `athena breaking-changes` and `athena report`.
- **Dark-Mode Zero-JS HTML Blast-Radius Report & Mermaid PR Comment (`src/athena/html_report.py`, `.github/action-scripts/render_comment.py`)**:
  - Upgraded `athena report --html` with a 5-card KPI strip, CSS-only filter tabs (`All` / `Hard Call Breaks` / `Advisories`), hover-highlighted inline SVG blast-radius map with escaped tooltips and strict zero-script CSP (`default-src 'none'; style-src 'unsafe-inline'`).
  - Upgraded GitHub Action sticky PR comment to render a native Mermaid `flowchart LR` blast-radius diagram, hard-break vs. advisory counts and collapsed advisory/impacted-test tables.
- **Also included from merged community PRs**:
  - SHA-256 context-slice freshness invariant (`#36`), Claude Code `PreToolUse` hook + `--with-hook` (`#34`) and Zed MCP preset (`#32`).
- **Real Repository Audits (`docs/evaluation.md`)**:
  - Audited `60` consecutive first-parent commits on `PrefectHQ/fastmcp` (`1,205` commits cloned, `2,711` files): `0` crashes, `100.0%` avg AST parse coverage, `12` breaking commits / `487` findings (`485` `hard_call_break`, `2` `advisory`), up to `237` callers traced in one commit.
  - Audited `120` consecutive first-parent commits on `pallets/click` (`1,540` commits cloned, auto-detected `testpaths = ["tests"]`): `0` crashes, `100.0%` avg AST parse coverage, `19` breaking commits / `118` findings (`77` `hard_call_break`, `41` `advisory` — `34.75%` noise separated), `4/6` (`66.67%`) top-20 `src+test` co-change recall.
- **Pytest Config Test Discovery (`src/athena/test_selector.py`)**:
  - Added stdlib-only `load_pytest_ini_options()` (Python 3.9–3.15 compatible) reading `testpaths` and `python_files` from `pytest.ini`, `pyproject.toml` (`[tool.pytest.ini_options]`) and `setup.cfg` before falling back to heuristics.

## 1.4.2

### Added & Fixed (Closed-Loop AI Repair & Community Guardrails)

- **Smoke-Test & `unittest` Assertion Preservation Guard (`src/athena/ai_providers.py`)**:
  - Extended `_validate_test_file_edit_preserves_assertions()` to reject test-file edits that delete 0-assert smoke tests (`def test_*` / `async def test_*` function count drop) or drop `unittest` `self.assert*` method calls.
- **`**kwargs` Passthrough Detection & Confidence Downgrade (`src/athena/ast_analyzer.py`, `src/athena/verify_fix.py`)**:
  - Added Rule #6 in `detect_python_dynamic_calls()` emitting `pattern_kind="kwargs_passthrough"` whenever a call forwards `**kwargs` into a breaking-changed symbol.
  - Updated `verify_fix_state()` to downgrade `verified_pass` confidence (`high -> medium`, `medium -> low`) with an explicit `review_required` warning when `kwargs_passthrough` exists on an active breaking finding.
- **AST Enclosing-Function Slicing & Resilient Edit Re-Anchoring (`src/athena/ai_providers.py`)**:
  - Upgraded `_read_bounded_slice()` for Python files with `_enclosing_py_block_bounds()` so caller context expands to the enclosing `FunctionDef`/`AsyncFunctionDef` (up to `64` lines) instead of cutting mid-function.
  - Upgraded `_validate_and_convert_ai_edits()` with resilient line-offset re-anchoring (`+-15` line window, full-file unique exact match fallback for `>=12`-char snippets, and indent-preserving single-line snap).
- **Iteration 2+ Fresh Disk Slice Refresh, `pytest` Symbol Resolution & Larger Caller Capacity (`src/athena/ai_providers.py`, `src/athena/verify_fix.py`, `src/athena/test_selector.py`)**:
  - Added `refresh_existing=True` in `augment_repair_tasks_with_error_slices()` wired into `run_closed_loop_repair()` on iteration 2+ so models never receive stale pre-edit disk snippets from iteration 1.
  - Added AST fallback in `extract_error_file_locations()` to resolve `pytest` `FAILED path/to/test.py::test_fn` summaries directly to the failing test function line when tracebacks omit line numbers, and prepended error slices to `target_callers`.
  - Raised per-task `prioritized_callers` cap (`12 -> 20`), exposed `max_test_files` on `run_closed_loop_repair()`, added `HTTP 410` to fatal provider fast-abort tokens, and fixed `_is_test_file_for_selection()` so production `src/*_spec.py` modules are not misclassified as pytest files.
- **160-Commit `NVIDIA/SkillEvaluator` Audit & Iterative Live AI Auto-Repair Verification (`docs/evaluation.md`, `tests/test_v140_codemods_and_ai_repair.py`)**:
  - Audited **`160` consecutive Python-modifying commits** on `NVIDIA/SkillEvaluator` (`0` crashes, `99.56%` average static AST parse coverage, `40` breaking commits / `112` findings, `0` false safe edits, **`98.55%` (`408/414`) top-20 impacted-test recall**).
  - Ran iterative closed-loop AI auto-repair across `8` non-mechanical breaking API mutations on real `NVIDIA/SkillEvaluator` production modules with real Python 3.12 `pytest` verification: frontier reference model (`moonshotai/kimi-k3.1-pro`) improved from **`3/8` (`37.5%`, Pass@1 `12.5%`)** in Round 1 to **`5/8` (`62.5%`, Pass@1 `37.5%`)** overall and **`5/6` (`83.3%`)** on clean-baseline cases after the `v1.4.2` loop & selector fixes (`118/118` broken callers cleared, `100%` SHA-256 bit-exact rollback on failures). Local `8B` Ollama (`qwen3:8b`) verified `100%` bit-exact rollback (`0/2` on multi-file mutations due to line-quoting mismatches).
  - Added 4 regression tests in `tests/test_v140_codemods_and_ai_repair.py`.

## 1.4.1

### Added & Fixed (Community-Driven Upgrades)

- **Strictly Fail-Closed Verification When Checks Are Disabled (`src/athena/verify_fix.py`)**:
  - Added `unverified_checks_disabled` to `VerifyFixReport.verification_status`. Passing both `--no-typecheck` and `--no-tests` now returns `verified_ok=False` and `verification_confidence="none"` with an explicit `unverified_reasons` entry instead of silently returning `verified_pass`.
- **Read-Only Candidate Context vs. Promoted Editable Allowlist (`src/athena/ai_providers.py`)**:
  - Added `AIRepairTask.candidate_context` (`_collect_readonly_candidate_context`) to surface bounded read-only slices from modules imported by impacted tests and same-package sibling files referencing the changed symbol, strictly excluded from `allowed_files` unless promoted by the AST caller graph or a failing compiler/test traceback.
- **AST-Level Test Call-Site vs. Assertion Preservation Guard (`src/athena/ai_providers.py`)**:
  - Added `_validate_test_file_edit_preserves_assertions()` for Python test files so models can safely update broken call-site arguments/imports inside promoted test files while strictly rejecting edits that drop `assert` or `pytest.raises`/`assertRaises` counts, inject `skip`/`xfail` markers, or introduce trivial `assert True`/`assert False` cheats.
- **Pre-Truncation Error Location Preservation & Higher Multi-Caller Capacity (`src/athena/verify_fix.py`, `src/athena/ai_providers.py`)**:
  - Added `CommandCheckResult.error_locations` populated BEFORE 2,500-char `truncate_head_tail` excerpt clipping so mid-log traceback file paths are preserved into `feedback_for_ai` under `Additional failing locations:`.
  - Raised default `max_extra_slices` (`4 -> 6`) and per-task `prioritized_callers` cap (`8 -> 12`) to prevent caller starvation on multi-caller breaks.
- **Model-Agnostic Provider & Documentation Honesty (`src/athena/ai_providers.py`, `src/athena/cli.py`, `README.md`, `CONTRIBUTING.md`, `docs/integrations.md`)**:
  - Removed hardcoded model defaults/suggestions (`gpt-4o-mini`, `claude-sonnet-4-5`, `qwen2.5-coder:7b` in CLI help) so users explicitly choose any compatible local or hosted model via `--model`, `ATHENA_AI_MODEL`, or `ATHENA_OLLAMA_MODEL`.
  - Moved experimental/unverified external agent CLI adapters (`claude-code`, `codex`, `cursor`, `hermes`, `pi`) and direct `anthropic` HTTP into `CONTRIBUTING.md` under **System Limitations & Where Contributors Can Help**, advertising only live-verified providers (`handoff`, `ollama`, `openai-compat`) in `README.md`.
- **Big-Tech 120-Commit Evaluation & New Unit Tests (`tests/test_v140_codemods_and_ai_repair.py`)**:
  - Audited **`120` real commits** across 3 big-tech repositories (`openai/openai-python` `40`, `microsoft/markitdown` `40`, `anthropics/anthropic-sdk-python` `40`): **`0 / 120` crashes**, **`34` breaking findings**, **`0` false safe edits**, and **`82.50%` (`132 / 160`) top-20 impacted-test recall** across `59` test-modifying commits.
  - Verified **`19 / 19` (`100.0%`)** on `tests/evaluation/run_quality_benchmark.py`.
  - Live-tested `openai/openai-agents-python@0d4a52b56` (`usage_delta` removed, `13` broken callers): raising the caller cap (`8 -> 12`) with pre-truncation error locations enabled `nvidia/nemotron-3.5-bolt-e4b` to eliminate **`13 / 13` (`100%`) broken AST callers** across `4` files while `verify-fix` caught the remaining behavioral test mismatch and restored every file bit-for-bit (`100%` SHA-256 rollback).
  - Added 4 unit tests covering `unverified_checks_disabled`, read-only `candidate_context` isolation, AST test-assertion preservation, and pre-truncation `error_locations`.
- **MCP Security & Codemod Hardening (`src/athena/security.py`, `src/athena/mcp_server.py`, `src/athena/graph_store.py`, `src/athena/token_ledger.py`, `src/athena/evidence_store.py`, `src/athena/remediation.py`, `src/athena/cli.py`)**:
  - Added repeatable `--allowed-root` CLI option on `athena mcp` and `ATHENA_ALLOWED_ROOTS` env enforcement in `validate_repo_path()` (`REPO_PATH_OUTSIDE_ALLOWED_ROOTS`) so MCP clients cannot inspect directories outside the configured workspace boundary.
  - Enforced true zero-write `--read-only` mode (`ATHENA_READ_ONLY=1`), preventing `.athena/` graph caches, token ledger writes, and disk evidence persistence inside target directories.
  - Added safe deterministic mechanical rewriting for Python positional-to-keyword-only parameter migrations (e.g., `calculate_tax(total, 0.2)` -> `calculate_tax(total, rate=0.2)`).
  - Added `render_fix_plan_diff()` to merge multiple non-overlapping edits per file into one unified diff and explicitly label `review_required` `TODO_VALUE` placeholder drafts as `# [REVIEW REQUIRED - NOT APPLIED: ...]`.
- **Cross-File Move Detection, Project Venv Auto-Detection & Test Selector Precision (`src/athena/ast_analyzer.py`, `src/athena/verify_fix.py`, `src/athena/test_selector.py`, `src/athena/ai_providers.py`)**:
  - Added cross-file symbol move detection in `run_structural_code_analysis()`: when a symbol is removed from `old_file` and added in `new_file` in the same diff, callers already importing `new_file` are excluded from broken caller counts (eliminating false-red `verify-fix` verdicts on moved code while still catching stale callers importing `old_file`).
  - Added `_resolve_repo_python()` in `verify_fix.py` to prefer `ATHENA_TARGET_PYTHON` or a project-local `.venv`/`venv` interpreter over Athena's own `sys.executable`, and tail-weighted failed command excerpts (`head_ratio=0.30`) so pytest failure summaries stay visible on large tracebacks.
  - Filtered ubiquitous-identifier-only noise (`>35%` test document frequency) out of `predict_affected_tests`.
  - Enabled keyless loopback `openai-compat` endpoints (`127.0.0.1`, `localhost`, `::1`) without requiring a dummy API key.
- **Rename Signature Safety, Mechanical-to-AI Fallback, `--no-tests` Fail-Closed & Template/Import Coverage (`src/athena/remediation.py`, `src/athena/verify_fix.py`, `src/athena/ai_providers.py`, `src/athena/ast_analyzer.py`, `src/athena/models.py`)**:
  - Downgraded 1-to-1 symbol rename patches (`caller_update` and `compat_shim`) from `safe` to `review_required` whenever parameter names, order, kinds, or defaults differ (preventing silent argument-swap corruption such as `calculate_discount(price, percent)` -> `apply_discount(rate, price)`).
  - Updated `run_closed_loop_repair()` so that when mechanical codemods are applied and fail verification, Athena rolls back the mechanical edits and rebuilds `ai_repair_tasks` with `skip_mechanically_handled=False` (augmented with failure feedback) to hand to `handoff` or the AI repair loop instead of returning 0 tasks.
  - Closed the `--no-tests` syntax-only false green: when tests are disabled (`--no-tests`) and only syntax checks (`py_compile`, `node --check`, `php -l`, `ruby -c`) ran for an active breaking change, `verify_fix_state()` now fails closed as `unverified_checks_disabled` (`verified_ok=False`, `confidence="none"`).
  - Added Python `from ... import <removed_symbol>` detection in `_scan_callers_and_tests_and_docs()` so broken imports and filter registrations (e.g., `taskmanager.py`) are reported as broken callers, plus `.yml`/`.yaml`/`.j2`/`.jinja`/`.jinja2` template/config reference scanning (`pattern_kind="template_or_config_reference"`) that automatically downgrades `verified_pass` confidence with an explicit warning when non-Python references exist for changed symbols.
- **Full Python 3.9 to 3.15 Support for Athena CLI & MCP Server (`src/athena/_mcp_compat.py`, `src/athena/mcp_server.py`, `src/athena/ast_analyzer.py`, `src/athena/remediation.py`, `src/athena/ollama_engine.py`, `pyproject.toml`, `.github/workflows/athena-audit.yml`)**:
  - Added a standards-compliant built-in JSON-RPC 2.0 MCP server and async stdio client fallback (`src/athena/_mcp_compat.py`) supporting `stdio` and `streamable-http` transports, all `18` tools, `5` static resources + `1` URI template, and `4` workflow prompts natively on Python `3.9` (where the PyPI `mcp` package is unavailable) while continuing to use the official `mcp` SDK on Python `3.10`–`3.15`.
  - Added Python `3.9`–`3.11` compatibility for `ast.Match` guards, PEP 695 `type Alias = ...` statements in target repositories, Python `3.9` `ast.alias` byte-span import rewrites, `abi3-py310` native kernel loader guards, and `tree-sitter 0.23.2` / `tree-sitter-language-pack 0.9.1` `[ast]` support on Python `3.9`.
  - Added `"think": False` to `synthesize_with_ollama()` in `src/athena/ollama_engine.py` for thinking-capable local Ollama models (`qwen3:8b`).
  - Verified **`239 passed, 0 failed, 0 skipped`** + live `athena mcp` stdio (`18` tools) across all **7 Python versions (`3.9.25`, `3.10.22`, `3.11.18`, `3.12.16`, `3.13.18`, `3.14.11`, `3.15.2`)**, plus live local Ollama `qwen3:8b` history synthesis and end-to-end MCP `run_ai_repair` verification on Python `3.9` and `3.15`.

## 1.4.0

### Added & Fixed

- **Layer 1 — Multi-Language Mechanical Codemods & Tree-Sitter Hardening (`src/athena/remediation.py`, `src/athena/treesitter_parser.py`, `src/athena/git_inspector.py`, `src/athena/ast_analyzer.py`)**:
  - Added exact multi-line Python AST byte-span call rewriting (`_build_py_caller_fixes_for_file`), supporting 1-to-1 symbol renames (including matching `from ... import` updates), keyword argument renames alongside simultaneous optional parameter drops, two-argument positional swaps, and explicit missing-required placeholders (`TODO_REQUIRED_<NAME>`).
  - Added Tree-sitter `ParsedCallSpan` & `extract_multilang_call_spans()` plus `_extract_multilang_call_spans_fallback()` (`ATHENA_TREESITTER_DISABLE=1`) enabling unified-diff `caller_update` patches across all 14 languages (TypeScript/JS, Go, Rust including inner calls inside macros such as `assert_eq!(...)`, Java, C#, Kotlin, Swift, PHP, C/C++, Ruby, and Scala).
  - Hardened `_walk_csharp_java_kotlin_scala`, `_walk_ts_js`, `_walk_ruby_php_swift`, and `_strip_c_comments` so JVM modifiers skip annotations and comments cleanly, nested JVM class/trait symbols preserve `owner_type` & Scala `private[pkg]` maps properly, Scala `new Outer.Inner` `instance_expression` and Ruby `!`/`?` calls are parsed accurately, Java/C# interface methods inherit `public` visibility, CommonJS `exports.<fn>` / `module.exports.<fn>` exports are extracted accurately, and companion multi-symbol renames match cleanly across arity/`!`/`?` buckets.
  - Added insertable forwarding `compat_shim` diffs when safely 1-to-1, non-API repository tooling exclusion (`is_non_api_tooling_file` for `noxfile.py`, `setup.py`, `scripts/`, `benchmarks/`, examples, and tool configs), named-argument change tracking for `swift`/`csharp`/`kotlin`/`php`, PHP `$` receiver normalization, Google/NumPy/Sphinx `docstring_sync`, UTF-8 BOM line-1 matching & CRLF/BOM preservation in `_apply_patches_safely()`, and raw-byte `capture_file_snapshots()` / `restore_file_snapshots()` + shared `write_bytes_safely()` (`src/athena/security.py`).
- **Layer 2 — Universal "Athena + AI" Provider Bridge & Ranked Test Selection (`src/athena/ai_providers.py`, `src/athena/test_selector.py`)**:
  - Added bounded per-caller AI repair task generation (`build_ai_repair_tasks`, `context_radius=15`, `file_imports`, mechanical draft hints, contract `instructions` forwarded to direct prompts), full `base -> target` definition & closely related sibling-header unified diffs (`_build_definition_diff_excerpt`, up to `3200` chars), persistent token-savings telemetry (`repair_tasks`), zero-key MCP `handoff` support, and direct adapters (`invoke_ai_provider_for_task`) for `claude-code`, `codex`, `ollama` (with thinking disabled and configurable `ATHENA_OLLAMA_NUM_CTX` defaulting to `4096`), `hermes`, `pi`, `cursor`, `openai-compat`, `anthropic`, and `auto` discovery.
  - Added `extract_error_file_locations()` + `augment_repair_tasks_with_error_slices()` wired into `run_closed_loop_repair()` on iteration 1 pre-verification feedback and iteration 2+ so compiler/test-flagged repository files (path-jailed inside `repo_root`) are dynamically sliced into `target_callers` and `allowed_files`.
  - Raised OpenAI-compat default `max_tokens` to `8192` (with automatic HTTP `400` fallback to `4096`, `ATHENA_AI_REASONING_EFFORT` / `ATHENA_AI_ENABLE_THINKING` controls with automatic `400` field stripping, and explicit `finish_reason=length` truncation errors), added 3-attempt `429`/`503` backoff + `reasoning_content`/`reasoning` JSON fallback, switched external CLI adapters to `Popen` process-group timeout cleanup (`taskkill /F /T` / `os.killpg`), added `--model` forwarding, JSON `is_error` envelope detection, `<1.5s` unreachable `ANTHROPIC_BASE_URL` proxy fast-fail, `ast.parse` Python `SyntaxError` guard + `assert False` test-cheat guard + tab-indent restoration, and per-iteration rejection feedback propagation.
  - Overhauled `predict_affected_tests` with `O(1)` token intersection, IDF weighting, 1-hop caller stems (automatically evaluated on standalone bounded diffs `<= 40` files, supporting 3-char same-family stems like `use.go -> use_test.go`), non-code extension & fixture directory filtering, and `/src/` helper exclusions across all 14 languages.
- **Layer 3 — Fail-Closed 14-Language Verification & Rollback Loop (`src/athena/verify_fix.py`)**:
  - Expanded compiler, syntax/typecheck, and test planning (`detect_available_toolchains`, `plan_verification_commands`, `verify_fix_state`) across all 14 languages (`python` incl. `mypy` 45s cap & pytest deprecation flag, `go`, `rust`, `typescript`, `javascript` incl. `mocha`, `csharp` incl. `.slnx`/`Directory.Build.props`, `php`, `java`/`kotlin` incl. `mvn` & Gradle, `swift`, `scala` incl. `scalac`/`sbt`, `ruby`, `c`, `c++` incl. `cmake`/`ctest` & `g++ -fsyntax-only`).
  - Added fail-closed `verification_status` (`verified_pass`, `verified_fail`, `unverified_missing_toolchain`, `unverified_no_checks`, `error`) + `verification_confidence` + `unverified_reasons` so missing SDKs never pass falsely, plus `Popen` process-tree timeout cleanup, fatal HTTP `401`/`403`/`404` fast-fail after iteration 1, and guaranteed `try/except` raw-byte snapshot rollback in `run_closed_loop_repair()`.
- **CLI & MCP Surface (`src/athena/cli.py`, `src/athena/mcp_server.py`)**:
  - Added `athena verify-fix` and `athena repair` CLI subcommands plus `ai_providers` and `toolchains` diagnostics in `athena doctor`, removed `athena install` / `agent_installer.py` in favor of cloning the repository and using `athena init-mcp` / `athena mcp`, and cleaned up the `athena ui` splash line (`src/athena/tui.py`).
  - Expanded the MCP server to `18` registered tools (`prepare_ai_repair_tasks`, `verify_fix`, `run_ai_repair`), `5` static resources (`athena://ai/providers`) + `1` URI template (`athena://evidence/{evidence_id}`), and `4` workflow prompts (`guided_breaking_fix`).
- **Verified Real-Repo Benchmarks, Live Toolchains & Test Matrix**:
  - **14-Language Live Toolchain Verification:** **`13 / 14`** installed toolchains verified `verified_pass` on valid OSS code and `verified_fail` on injected breaks (`python`, `go`, `rust`, `typescript`, `javascript`, `csharp`, `java`, `php`, `ruby`, `c`, `cpp`, `kotlin`, `scala`); `swift` (`apple/swift-nio`) and missing **PHPUnit**/**RSpec** runners failed closed (`unverified_missing_toolchain`).
  - **Rollback Integrity Audit:** **`18 / 18` (`100%`)** bit-exact pass across `6` enterprise repos x `3` failure/CRLF/dirty-tree properties (up from `3 / 18`), plus **`34 / 34`** (12-commit AI benchmark) and **`92 / 92`** (50-commit unfiltered AI benchmark) **`100%`** bit-exact rollbacks.
  - **Standalone `athena fix` Real-Repo Corpus (`74` General + `20` Mechanical-Refactor Commits):** **`0` crashes**, **`0` false edits** across all `94` commits (`0` false greens; `62` `verified_fail`, `11` `unverified_missing_toolchain`, `1` live `tokio` pass; top-20 test recall `60.75%` `43/56`, unlimited `79.56%` `50/56`). On same-signature rename `rails 8c3eac10f` (`max_ord -> max_slot`), standalone `athena fix --apply` fixed **`3/3`** cross-package call sites automatically (`100%` caller recall) while routing semantic/type-changing commits safely to `review_required` / `Athena + AI`.
  - **48-Run Live `Athena + AI` Real-Commit Benchmark (`4` Reference Models x `12` Green-Baseline Semantic Commits, `5` Languages):** NIM `nvidia/nemotron-3-ultra-550b-a55b` **`6/12` (`50.0%`) Pass@1** across Python, Go, Rust, Java, and C (`5/6` exact upstream files); NIM `poolside/laguna-xs-2.1` **`2/12` (`16.7%`) Pass@1 / `4/12` (`33.3%`) Pass@3**; local Ollama `qwen2.5-coder:7b` **`2/12` (`16.7%`) Pass@1** (`0` provider errors); NIM `nvidia/nemotron-3.5-super-vl-120b-a12b` (pre-`8192` fix) **`1/12` (`8.3%`) Pass@1 / `2/12` (`16.7%`) Pass@3** (`8/12` truncated at `4096`); Groq returned `HTTP 403` from the test network; NIM `glm-5.3-flash`/`kimi-k3.1-pro`/`minimax-m3.1-flash` hit `ReadTimeout` on repair prompts.
  - **100-Run Scaled `50`-Commit Unfiltered Python OSS Benchmark (`11` Repositories):** `nvidia/nemotron-3-ultra-550b-a55b` (`ATHENA_AI_ENABLE_THINKING=false`, `0` errors) **`3/50` (`6.0%`) Pass@1 / `4/50` (`8.0%`) Pass@3** (`3/50` strict caller-only, solving 3-caller `werkzeug@40d4b4971` at iteration 2 via dynamic error feedback, `46/46` bit-exact rollbacks); local Ollama `qwen3:8b` (`num_ctx=4096`) **`2/50` (`4.0%`) Pass@1 / `4/50` (`8.0%`) Pass@3** (`3/50` strict caller-only, `46/46` bit-exact rollbacks, `1` `ReadTimeout`; `5/50` `10.0%` union).
  - **CLI & 3-Mode Offline Pytest Matrix (`0` failures):** **`21 / 21`** active CLI commands + `install`-removed gate (`22/22` checks) passed; offline pytest (`-m "not ollama"`) passed **`222 passed, 1 deselected`** (TS+Rust ON, `376.03s`), **`222 passed, 1 deselected`** (`FAST_ANYTHING_DISABLE=1`, `346.61s`), and **`219 passed, 3 skipped, 1 deselected`** (`ATHENA_TREESITTER_DISABLE=1`, `355.44s`), plus **`35 passed`** offline-Ollama CI parity check (`144.28s`).

## 1.3.3

### Added & Fixed

- **Tree-sitter Multi-Language AST Parsing, Precision Rules & Monorepo Coverage (`src/athena/treesitter_parser.py`, `src/athena/ast_analyzer.py`, `src/athena/git_inspector.py`, `pyproject.toml`)**:
  - Added optional `tree-sitter>=0.25.0` + `tree-sitter-language-pack>=1.0.0` backend (`pip install -e ".[ast]"`) covering 14 non-Python languages (TypeScript/TSX, JavaScript, Go, Rust, C, C++ [including `.h` headers], C#, Java, Kotlin, Scala, Ruby, PHP, Swift) with automatic hardened structural fallback (`ATHENA_TREESITTER_DISABLE=1`).
  - Eliminated key false-positive classes caught on enterprise codebases: order-insensitive modifier canonicalization (`async override` vs `override async`), C/C++ export macro preprocessing (`MLX_API`, `ABSL_DLL`, `GRPCAPI`, `__declspec`, `__attribute__`), enclosing-class visibility inheritance (`internal static class` / nested classes), order-independent overload pairing (`_pair_multilang_overloads`) + `#N` overload arity gating, trailing optional parameter compatibility across PHP/TS/C++/Swift/Kotlin, PEP 585 Python annotation equivalence (`Dict`/`List`/`Set`/`Tuple` == `dict`/`list`/`set`/`tuple`), Java `@Nullable` normalization & anonymous inner class skipping, C++ `/internal/`/`/detail/` directory + `namespace ...internal...` scoping & single-line template names, Swift post-name parameter slicing past `@available(*, deprecated)` / `@_disfavoredOverload` / `@inlinable`, generic magic/builtin method guards (`__construct`, `equals`, `hashCode`, `toString`, `get`, `copy`, `main`, `free`, `list`), bare-vs-attribute receiver qualification, and segment-exact Python import matching.
  - Replaced 500-file truncation with single-call stdin `git grep -I -l -F -f -` prefiltering (`git_grep_matching_files`), lifting parse coverage on `openai/openai-python` (`37.6% -> 99.9%`, `2,557/2,560`), `microsoft/semantic-kernel` (`22.8% -> 100.0%`, `3,682/3,682`), and `meta-llama/llama-stack` (`69.6% -> 100.0%`, `1,286/1,286`), while handling non-UTF-8 encodings (`decode_bytes_safely`) and skipping CRLF-only diffs cleanly.
- **Swift & Scala Code Graph + Test Selection (`src/athena/graph_store.py`)**:
  - Added `.swift` and `.scala` extraction and test suffixes to `CodeGraph` and `predict_affected_tests` while keeping compiled Rust PyO3 parity identical (`apple/swift-nio` grew from `88 -> 10,904` nodes and `5 -> 229` impacted tests with exact SHA-256 Rust-vs-Python parity).
- **Deterministic Auto-Fix Engine (`athena fix`, `generate_fix_plan`, `src/athena/remediation.py`)**:
  - Generates deterministic remediation plans with unified diffs tagged `safe` (`recursion_fix`, literal `none_guard`, 1-to-1 Python keyword `caller_update`, `docstring_sync`) vs `review_required` (`compat_shim`, `migration_guide`), supporting dry-run default, `--format diff`, and atomic conflict/stale-line guarded `--apply`.
- **Persistent Token-Savings Ledger & Context Protection (`athena gain`, `get_token_savings_report`, `athena://gain/summary`, `src/athena/token_ledger.py`, `src/athena/evidence_store.py`, `src/athena/agent_installer.py`)**:
  - Added append-only local ledger (`~/.athena/gain.jsonl` / `$ATHENA_GAIN_LOG`) with literal path filtering (`Path.resolve()`), `truncate_head_tail()` / `never_worse_payload()` guards, NUL-byte/flag-hardened agent hooks, `15` registered MCP tools (`mcp_server.py`), and `>=3.13` validation + Tree-sitter/ledger checks in `athena doctor`.
- **Verified Benchmark & Test Results**:
  - Re-ran the **5-Company `1,050+`-Commit Enterprise Check**: all `16/16` precision & coverage assertions passed with `99.4%–100.0%` file coverage.
  - Executed a fresh **10-Language / 1,000-Commit Individual Diff Audit & Full-Feature Suite** (`playwright`, `tokio`, `guava`, `client-go`, `pydantic`, `abseil-cpp`, `dotnet/extensions`, `okhttp`, `swift-nio`, `laravel`, `100` consecutive first-parent commits each): **`0` crashes**, `99.72%–100.0%` avg parse coverage, breaking commits tightened **`59 -> 41`** (`443 -> 347` findings), `10/10` Rust-vs-Python graph SHA-256 parity, live `fix --apply`, `15/15` MCP checks, and **`44,226,980 / 44,250,647` tokens saved (`99.95%` reduction)**.
  - Passed full 3-mode offline pytest suite: **`195 passed, 1 deselected`** in Tree-sitter+Rust ON (`221.75s`), `ATHENA_TREESITTER_DISABLE=1` (`254.76s`), and `FAST_ANYTHING_DISABLE=1` (`362.33s`).

## 1.3.2

### Added & Fixed

- **MCP Resources, URI Templates & Guided Workflow Prompts (`src/athena/mcp_server.py`)**:
  - Exposed read-only MCP Resources (`athena://server/capabilities`, `athena://repo/map`, `athena://evidence/recent`) and URI Template (`athena://evidence/{evidence_id}`) across MCP `1.x` (`1.26+`) and `2.x` servers.
  - Added three built-in workflow prompts (`pre_merge_audit`, `release_readiness_review`, `codebase_onboarding`) plus human-friendly `title` metadata on all 13 MCP tools and structured recovery hints (`retryable`, `remediation_action`, `error_kind`) on errors.
- **Scoped Toolsets, Read-Only Mode & Local `streamable-http` Transport (`athena mcp`, `src/athena/mcp_server.py`)**:
  - Added `--toolsets` (`git,graph,analysis,release,debt,testing,evidence,meta` or `all`) and `--read-only` to `athena mcp` / `create_mcp_server(...)`, restricting exposed tools cleanly at startup.
  - Added `--transport {stdio,streamable-http}`, `--host`, `--port`, and `--allow-remote` with loopback binding enforced by default (`127.0.0.1` / `localhost` / `::1`) to block accidental remote exposure.
- **Cross-Process Disk-Backed `EvidenceStore` (`src/athena/evidence_store.py`, `cli.py`)**:
  - Persists `ev_<sha256>` evidence bundles atomically to `~/.athena/evidence` (or `$ATHENA_EVIDENCE_DIR`) with regex path-traversal validation and bounded LRU disk pruning, enabling separate CLI `athena view <ev_id> --facet ...` calls after `--detail summary`.
  - Added `--detail {complete,summary}` to `athena analyze`, `athena breaking-changes`, and `athena graph`, and forwarded `detail` through `analyze_change_graph` and `verify_breaking_and_doc_drift`.
- **Bounded Pagination, Strict Input Validation & `athena doctor` (`debt_tracker.py`, `test_selector.py`, `repo_map.py`, `cli.py`)**:
  - Added `--offset` and `--limit` (`has_more`, `partial`) pagination across `scan_shortcut_debt`, `predict_affected_tests`, `athena debt`, `athena affected-tests`, and their MCP tools.
  - Applied uniform error recovery classification (`_attach_error_recovery()`) across report-returning MCP tools (`inspect_repository`, `analyze_git_history`, `generate_release_notes`, `detect_potential_breaking_changes`) and strict `INVALID_OFFSET` / `INVALID_LIMIT` validation in `EvidenceStore.inspect_view()`.
  - Fixed multi-megabyte diff-hunk timeout & slow regex/walker scaling (`src/athena/git_inspector.py`, `src/athena/ast_analyzer.py`): bounded pre-redaction hunk slicing in `_parse_unified_diff_by_file` and added precompiled doc-drift/dynamic-call regex guards with fast substring checks plus `O(1)` `commit_by_file` indexing, eliminating `>300s` timeouts on `meta-llama/llama-stack` (`48.44s` pure Python / `37.57s` hybrid Rust) and achieving `6.02x–17.92x` breaking-change speedups vs `v1.3.1` across five `1,050+`-commit repositories (`google/go-github`, `ml-explore/mlx`, `openai/openai-python`, `meta-llama/llama-stack`, `microsoft/semantic-kernel`).
  - Fixed `build_repo_map` to reject non-positive `max_chars` (`INVALID_MAX_CHARS`) and fixed `cli.py` exit codes on `map`, `debt`, and `affected-tests`.
  - Added `athena doctor [repo_path]` for live Python, Git, MCP SDK, Rust kernel (`fast-anything`), evidence store, symbol cache, and repository diagnostics.
  - **Python 3.13+ Runtime Floor (`pyproject.toml`, `.github/workflows/athena-audit.yml`, `Dockerfile`, `action.yml`)**: Dropped Python 3.12 from packaging, CI matrix (`3.13`, `3.14`, `3.15`), Docker base image (`python:3.13-slim`), and GitHub Action defaults (`3.13`).

## 1.3.1

### Added & Fixed

- **`WORKING_TREE` Stat-First TOCTOU Drift Detection (`src/athena/git_inspector.py`, `release_notes.py`)**: Records `(st_mtime_ns, st_size)` when reading `WORKING_TREE` blobs and re-stats touched files before returning, emitting an explicit drift warning if files changed mid-flight.
- **Unit-Shift Heuristic on `behavior_changed` (`src/athena/ast_analyzer.py`)**: Flags possible unit-scaling shifts (e.g., milliseconds vs. seconds on `timeout`/`delay`/`ttl` parameters) when parameter types remain compatible.
- **Multi-Hop TS/JS Barrel Re-Exports (`src/athena/graph_store.py`)**: Resolves `export { ... } from '...'` and `export * from '...'` plus directory `index` stems so consumer -> barrel -> target edges connect in `CodeGraph`.
- **PHP/Laravel Dynamic Magic `ResidualUnknown` Tracking (`src/athena/graph_store.py`)**: Flags `__callStatic`, `__call`, `->bind(`, `->singleton(`, and `app()->make(` as `ResidualUnknownRecord(kind="dynamic_dispatch")` so Laravel/PHP graphs accurately report `completeness="partial"`.
- **Predictive Test Selection (`src/athena/test_selector.py`, `athena affected-tests`, `predict_affected_tests`)**: Maps diffed files and AST symbols to impacted pytest, Playwright (`.spec.ts`/`.e2e.ts`), and unit test suites.
- **CUDA & TeX Language Support (`src/athena/graph_store.py`)**: Added `.cu`/`.cuh` (`__global__`/`__device__`/`__host__` kernels) and `.tex` (`\section`/`\newcommand`) structural extraction.
- **Hybrid Rust PyO3 Acceleration & Batched Git Blob Reads (`src/athena/_fast_kernels.py`, `.fast/ports/`, `scripts/build_rust_accel.py`)**:
  - Replaced per-file `git cat-file -s` + `git show` calls with batched binary `git cat-file --batch-check` + `cat-file --batch` (`read_blobs_at_revision`), cutting `athena` (`v1.0.0..v1.3.1`) breaking-change analysis **4.02x** (`12,737 ms -> 3,170 ms`).
  - Accelerated `redact_secrets` (`41x`, `776/776`), `score_graph_trigrams` (`8.8x`, `330/330`), `compute_community_assignments` (`3.5x`, `206/206`), and `extract_structural_symbols_raw` (`1.9x`, `800/800`) via verified Rust crates generated with `EL4CTEO/fast-anything`, with automatic pure-Python fallback (`FAST_ANYTHING_DISABLE=1`).
  - Audited across 3 tech-company repositories over `1,000–1,472` commits each (`NVIDIA/cuvs`, `google/flatbuffers`, `microsoft/playwright-python`) in [`tests/test_rust_parity.py`](tests/test_rust_parity.py) and live A/B runs: **14/14 parity checks identical** (`0` bugs / `0` regressions), up to **`26.73x`** faster graph builds.

## 1.3.0

### Added

- **Persistent, Incremental Code Knowledge Graph (`athena graph`, `query_code_graph`)**: Zero-LLM AST + bounded structural code graph (`.athena/graph.json`) with SHA-256 incremental file caching, deterministic community clustering, trigram+IDF + hub-guarded BFS querying (`token_budget=2000`), non-blocking `GraphSnapshotManager` atomic reload, and default test/utility down-weighting in `god_nodes`.
- **Cryptographic Content-Addressed Evidence & Residual Unknowns (`src/athena/evidence_store.py`)**: Canonical `ev_<sha256>` IDs, durable `ResidualUnknownRecord` (`unk_<sha256>`) tracking for dynamic dispatch (`getattr`/`eval`/oversized/partial parses), strict `resolve_completeness` (never defaults to `complete`), `detail="summary" | "complete"` retained-evidence paging (`inspect_analysis_view`, `athena view`), and `discover_tools` progressive catalog metadata.
- **Zero-Search Codebase Map & `shortcut:` Debt Ledger (`athena map`, `get_repo_map`, `athena debt`, `scan_debt`)**: `<=2000`-char prompt-injection-sanitized architectural export map and AST-bound `shortcut: <limit>, <when to upgrade>` debt scanner.
- **Transactional Cross-Agent Installer (`athena install`, `src/athena/agent_installer.py`)**: SHA-256-backed transactional setup with readback verification for `hermes`, `openclaw`, `claude-code`, `codex`, `cursor`, and `pi` (session-scoped hooks, UTF-8 safe stdin, no inline `node -e`).
- **Python 3.15 Support & v1.3.0 Benchmark/Mutation Harness**: Verified on Python 3.15.2 with `tests/evaluation/run_v13_benchmark.py`.

## 1.2.0

### Added

- `athena ui` launches an interactive Studio Terminal UI with retro modular block typography, warm terracotta/coral palette, live Git status indicators, and one-click actions.
- Automatic interactive TTY detection: running `athena` in an interactive terminal opens Athena Studio UI, while non-interactive piped execution seamlessly routes to the MCP JSON-RPC stdio server.
- `athena init-mcp {claude-desktop,cursor,vscode}` prints ready MCP client configuration JSON; `--write --path <file>` writes it and never overwrites an existing file without `--force`.
- `athena breaking-changes --format sarif` emits SARIF 2.1.0 with repository-relative paths and evidence-backed results.
- `athena check --staged` deterministically analyzes staged changes against HEAD and exits non-zero when potential breaking changes are found (pre-commit friendly; no refs, index, or files are modified).
- `athena report --html` renders a single-file static HTML breaking-change report (all content redacted and escaped, no scripts or external assets).
- `athena semver-check --base --target --declared {major,minor,patch}` computes the required bump and exits 1 when the declared bump is too small (exit 2 on analysis errors).
- Opt-in incremental parsed-symbol cache keyed by file content hash: `--cache-dir <dir>` or `ATHENA_CACHE_DIR`. Corrupt, mismatched, or oversized entries are treated as misses; keys are fixed-format hex digests so paths cannot traverse.
- Fixed Pydantic validation error in `SymbolSignatureChange` when recursive functions produce `behavior_changed` defects.
- `pytest-timeout` added to dev dependencies; the stdio MCP round-trip test now has a timeout.

## Unreleased

### Security

- Disabled Git text-conversion helpers, external diff execution, interactive credential prompts, and implicit lazy object fetching during analysis.
- Added recursive report redaction for credentials found in AST signatures, evidence, caller snippets, JSON responses, and generated Markdown.
- Added safe release-output creation, atomic approved overwrites, hard-link protection, and Git metadata path blocking.
- Corrected MCP annotations for optional file writes and optional Ollama network access.
- Redacted credentials embedded in service URLs and exception messages before MCP or Ollama failures are serialized.
- Pinned GitHub Actions to immutable reviewed commits and added dependency auditing plus a CycloneDX SBOM artifact.

### Reliability

- Isolated committed revision analysis from dirty or newer working-tree files.
- Converted required Git extraction and tree-enumeration failures into structured errors.
- Restored MCP 1.26 compatibility while supporting MCP 2.x.
- Made live Ollama tests explicitly opt-in and expanded CI across Python 3.12, 3.13, and 3.14.

### Credit

Athena was created and is maintained by **Aaryan Rawat**.

The October 2026 security audit and remediation was contributed by **[Gh0stlyKn1ght](https://github.com/Gh0stlyKn1ght)**.

## 1.1.0

- Added multi-language structural analysis, recursive-call analysis, evidence-backed release notes, and the v1.1 evaluation corpus.
