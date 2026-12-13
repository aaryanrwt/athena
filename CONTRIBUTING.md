# Contributing to Athena (`athena-mcp`)

Thank you for your interest in contributing to **Athena** — our local-first, evidence-backed Git & AST change-intelligence MCP server!

Whether you are reporting an AST edge case, improving caller blast-radius precision, adding language support, or fixing documentation drift, your contributions are welcome.

---

## Development Setup

### Prerequisites
- **Python**: `>= 3.9` (verified across Python `3.9`, `3.10`, `3.11`, `3.12`, `3.13`, `3.14`, and `3.15`)
- **Git**: `>= 2.30`
- *(Optional)* **Rust / Cargo** (`rustc` / `cargo`): to build local PyO3 accelerations (`python scripts/build_rust_accel.py`); pure-Python fallback runs automatically without Rust.
- *(Optional)* **Ollama**: Local Ollama server at `http://127.0.0.1:11434` (any locally installed model compatible with your hardware) for Mode B tests.

### Clone & Install

```bash
git clone https://github.com/aaryanrwt/athena.git
cd athena
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate

pip install -e ".[dev]"
```

---

## Running the Test Suite

Always run the deterministic test suite before opening a Pull Request:

```bash
# Run the default offline unit, protocol, and real-world AST/Git suite
python -m pytest -v -m "not ollama"

# Cross-verify Rust extensions against pure-Python fallback
pytest tests/test_rust_parity.py -q
FAST_ANYTHING_DISABLE=1 pytest tests/test_rust_parity.py -q

# Opt in to the live local Ollama integration test
# Linux/macOS: ATHENA_RUN_OLLAMA_TESTS=1 python -m pytest -v -m ollama
# PowerShell: $env:ATHENA_RUN_OLLAMA_TESTS = "1"; python -m pytest -v -m ollama

# Run the 19-scenario precision/recall quality benchmark
python tests/evaluation/run_quality_benchmark.py
```

---

## Core Design Principles

When contributing changes to `src/athena/`, please preserve Athena's core invariants:

1. **Deterministic-First (Mode A)**: Every analysis feature must work 100% offline with 0ms LLM dependency. Local Ollama enhancement (Mode B) is strictly optional and must gracefully fall back to deterministic output (Mode C) on timeout or malformed JSON.
2. **Ground-Truth Evidence**: Every reported `ChangeStory` and `BreakingChangeFinding` must attach verified `EvidenceRecord` citations (40-char commit SHA, file path, exact base/target line spans, and diff hunk excerpt).
3. **Sandbox-Safe**: Analysis must never mutate the target repository or execute repository code. Release tools may write only to an explicitly requested, validated output path and must disclose that capability through MCP annotations.
4. **Regression Test Coverage**: Every bug fix or new AST contract rule should include a deterministic regression test in `tests/test_real_world_edge_cases.py`.

---

## System Limitations & Where Contributors Can Help

Athena is maintained on consumer hardware without paid subscriptions to every commercial agent CLI or cloud API. We keep our documentation strictly honest about what is live-verified vs. what needs community verification:

1. **Unverified External Agent CLI Adapters (Need Active Subscribers):**
   - Adapters for `claude-code`, `codex`, `cursor`, `hermes`, `pi`, and direct `anthropic` HTTP currently have **unit, stub, and preflight test coverage only** (not live end-to-end verification).
   - If you hold an active subscription or local CLI setup for any of these tools, running `athena repair --provider <name> --apply` on a real repository branch and opening an issue or PR with live test findings is one of the highest-impact contributions you can make.
2. **Missing Local Toolchains & Cross-Platform Coverage:**
   - Live verification currently covers `13 of 14` languages (`Python`, `Go`, `Rust`, `TypeScript`, `JavaScript`, `C#`, `Java`, `Kotlin`, `PHP`, `C`, `C++`, `Ruby`, `Scala`). **Swift** (`swift build` / `swift test`) and **PHPUnit** / **RSpec** runners fail closed cleanly as `unverified_missing_toolchain` where not installed. Contributors on macOS or Linux with Swift/PHPUnit/RSpec toolchains can help validate live pass/fail coverage.
3. **Hardware & Local Model Constraints:**
   - Local Ollama testing is constrained by consumer GPU memory (requiring bounded context windows such as `ATHENA_OLLAMA_NUM_CTX=4096`). Contributors with larger GPUs or Apple Silicon unified memory can benchmark larger context windows and report latency/accuracy findings.
4. **Multi-File Repair Scope & Language Edge Cases:**
   - Improving safe multi-file candidate promotion (for module splits and cross-package refactors) and expanding deterministic mechanical codemods across all 14 languages without weakening AST assertion guards.

---

## Pull Request Process

1. Fork the repository and create a feature or bugfix branch from `main` (e.g. `fix/ast-kwonly-defaults` or `feat/rust-contract-scanner`).
2. Add or update unit/regression tests in `tests/` covering your change.
3. Ensure `python -m pytest` passes with zero failures.
4. Open a Pull Request clearly describing:
   - The problem or edge case (with a minimal before/after code reproduction if applicable).
   - How the fix or feature works.
   - Verification steps and test output.

By contributing to Athena, you agree that your contributions will be licensed under the [Apache-2.0 License](LICENSE).

---

## Maintainer & Owner

- **Aaryan Rawat** — [aaryan28rwt@gmail.com](mailto:aaryan28rwt@gmail.com) ([`@aaryanrwt`](https://github.com/aaryanrwt))
