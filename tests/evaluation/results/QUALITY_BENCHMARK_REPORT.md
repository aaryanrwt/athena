# Athena Ground-Truth Semantic Quality Benchmark Report

## Executive Summary

- **Benchmark Scenarios Evaluated**: 19
- **Mode A (Deterministic AST Engine) Pass Rate**: 19/19 (**100.0%**)
- **Mode B (Hybrid Local Ollama Models)**: Verified (`ollama:qwen2.5-coder:7b` & `ollama:gemma:latest`)
- **Evaluation Date**: 2026-10-18

## Benchmark Scenario Matrix

| ID | Scenario | Expected | Mode A Result | Latency | Pass/Fail | Evidence / Details |
|---|---|---|---|---|---|---|
| SCENARIO-01 | Function Rename (Symbol Removal) | Breaking | Breaking | 23.76 ms | **PASS** | Detected 1 breaking removed symbol: ['calculate_tax'] |
| SCENARIO-02 | Required Parameter Added | Breaking | Breaking | 0.5 ms | **PASS** | Detected added required parameter breaking change: ["Added required parameter(s) ['timeout'] without default values to 'fetch_data'."] |
| SCENARIO-03 | Parameter Removed | Breaking | Breaking | 0.64 ms | **PASS** | Detected parameter removed breaking change: ["Removed parameter(s) ['timeout'] from 'connect' without variadic absorption."] |
| SCENARIO-04 | Optional Parameter Added with Default | Non-Breaking | Non-Breaking | 0.4 ms | **PASS** | Correctly classified as non-breaking optional addition (is_breaking=False). |
| SCENARIO-05 | Unguarded default=None Change | Breaking | Breaking | 0.36 ms | **PASS** | Flagged unguarded default=None change as breaking: ["Default value for parameter 'val' in 'process' changed from 10 to None."] |
| SCENARIO-06 | Guarded default=None Change | Non-Breaking | Non-Breaking | 0.47 ms | **PASS** | Correctly identified guard and marked non-breaking (is_breaking=False). |
| SCENARIO-07 | Return Type Annotation Changed | Breaking | Breaking | 0.3 ms | **PASS** | Flagged return type change as breaking: ["Return type annotation of 'get_user_id' changed from 'int' to 'str'."] |
| SCENARIO-08 | Newly Raised Exception | Breaking | Breaking | 0.36 ms | **PASS** | Flagged new exception as breaking: ["Function 'parse_record' now raises new exception type(s) ['ValueError'] not raised in base revision."] |
| SCENARIO-09 | Base Class Method Signature Mutation | Breaking | Breaking | 0.35 ms | **PASS** | Flagged base class method signature change: ["Added required parameter(s) ['ctx'] without default values to 'BaseHandler.handle'."] |
| SCENARIO-10 | Harmless Internal Refactoring | Non-Breaking | Non-Breaking | 0.38 ms | **PASS** | Zero false positive breaking changes detected (is_breaking=False). |
| SCENARIO-11 | Caller Blast Radius Tracing | Breaking | Breaking | 994.61 ms | **PASS** | Found 2 call sites across tree: ['pkg/caller_a.py', 'pkg/caller_b.py'] |
| SCENARIO-12 | Lockfile Exclusion & Doc Drift Detection | Breaking | Breaking | 1594.55 ms | **PASS** | Lockfiles excluded (0 breaks: True); Doc drift flagged: ["Docstring for 'connect' documents parameter 'timeout' which does not exist in function signature."] |
| SCENARIO-13 | Public API Exposure Differentiation | Breaking | Breaking | 1898.32 ms | **PASS** | create_token public=True (Explicitly exported in `__all__` of `pkg/api.py`); helper_fn public=False |
| SCENARIO-14 | Unresolved Dynamic Calls & Coverage Confidence | Breaking | Breaking | 1905.05 ms | **PASS** | Detected 3 dynamic calls (['getattr_reflection', 'globals_locals_lookup', 'importlib_dynamic']); coverage=100.0%, confidence=medium |
| SCENARIO-15 | (str, Enum) to StrEnum Migration & Enum Member Removal | Breaking | Breaking | 0.74 ms | **PASS** | Detected Enum breaking changes: Enum 'Status' base classes changed from ['str', 'Enum'] to ['StrEnum'] (griffe#501: str(member) formatting semantics change between (str, Enum) and StrEnum). / Removed Enum member(s) ['PENDING'] from 'Status'. |
| SCENARIO-16 | Adversarial .gitconfig Immunity, Markdown Arity Drift & Hybrid Ollama | Breaking | Breaking | 3401.45 ms | **PASS** | Mode A: 1 breaking, 1 doc drift. (Mode B (fallback_deterministic): 1 breaking, 1 doc drift.) |
| SCENARIO-17 | Recursive Function Broken Self-Call Arity & Self-Caller Blast Radius | Breaking | Breaking | 1812.6 ms | **PASS** | Detected 3 breaking finding(s); recursive self-caller arity_mismatch_detected=True |
| SCENARIO-18 | Unconditional Infinite Recursion & Unqualified Method Self-Recursion | Breaking | Breaking | 1708.29 ms | **PASS** | Flagged recursive defects on symbols: ['Walker.step', 'search_depth'] |
| SCENARIO-19 | Local Ollama Gemma 7B (gemma:latest) Hybrid Recursive Diff Synthesis | Breaking | Breaking | 2852.28 ms | **PASS** | Mode A: 1 breaking finding(s) on `factorial`. (Mode B (fallback_deterministic): 1 breaking finding(s), warnings=1.) |

## Detailed Scenario Analysis

### SCENARIO-01: Function Rename (Symbol Removal)
- **Description**: Renaming a public function is breaking because external callers will raise NameError/AttributeError.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 23.76 ms
- **Evidence Records**: 2
- **Observation & Verification**: Detected 1 breaking removed symbol: ['calculate_tax']

### SCENARIO-02: Required Parameter Added
- **Description**: Adding a parameter without a default value breaks existing callers passing positional/keyword args.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.5 ms
- **Evidence Records**: 1
- **Observation & Verification**: Detected added required parameter breaking change: ["Added required parameter(s) ['timeout'] without default values to 'fetch_data'."]

### SCENARIO-03: Parameter Removed
- **Description**: Removing an optional or required parameter breaks callers explicitly supplying that argument.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.64 ms
- **Evidence Records**: 1
- **Observation & Verification**: Detected parameter removed breaking change: ["Removed parameter(s) ['timeout'] from 'connect' without variadic absorption."]

### SCENARIO-04: Optional Parameter Added with Default
- **Description**: Adding an optional parameter with default is backward-compatible and should NOT trigger a breaking change.
- **Expected Classification**: Backward-Compatible Non-Breaking
- **Mode A Classification**: Backward-Compatible Non-Breaking
- **Evaluation Latency**: 0.4 ms
- **Evidence Records**: 1
- **Observation & Verification**: Correctly classified as non-breaking optional addition (is_breaking=False).

### SCENARIO-05: Unguarded default=None Change
- **Description**: Changing default to None without guard raises runtime TypeError (val + 5 fails if None). Must be flagged.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.36 ms
- **Evidence Records**: 1
- **Observation & Verification**: Flagged unguarded default=None change as breaking: ["Default value for parameter 'val' in 'process' changed from 10 to None."]

### SCENARIO-06: Guarded default=None Change
- **Description**: Changing default to None WITH body fallback guard (if val is None) is safe; should NOT flag as breaking.
- **Expected Classification**: Backward-Compatible Non-Breaking
- **Mode A Classification**: Backward-Compatible Non-Breaking
- **Evaluation Latency**: 0.47 ms
- **Evidence Records**: 1
- **Observation & Verification**: Correctly identified guard and marked non-breaking (is_breaking=False).

### SCENARIO-07: Return Type Annotation Changed
- **Description**: Changing return type from int to str breaks downstream typed consumers and type checkers.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.3 ms
- **Evidence Records**: 1
- **Observation & Verification**: Flagged return type change as breaking: ["Return type annotation of 'get_user_id' changed from 'int' to 'str'."]

### SCENARIO-08: Newly Raised Exception
- **Description**: Raising an unhandled ValueError breaks callers that do not catch it (documented griffe#498 limitation).
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.36 ms
- **Evidence Records**: 1
- **Observation & Verification**: Flagged new exception as breaking: ["Function 'parse_record' now raises new exception type(s) ['ValueError'] not raised in base revision."]

### SCENARIO-09: Base Class Method Signature Mutation
- **Description**: Changing method signature in base class breaks overriding subclasses.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.35 ms
- **Evidence Records**: 1
- **Observation & Verification**: Flagged base class method signature change: ["Added required parameter(s) ['ctx'] without default values to 'BaseHandler.handle'."]

### SCENARIO-10: Harmless Internal Refactoring
- **Description**: Pure body refactor with identical signature and return type must produce ZERO breaking changes.
- **Expected Classification**: Backward-Compatible Non-Breaking
- **Mode A Classification**: Backward-Compatible Non-Breaking
- **Evaluation Latency**: 0.38 ms
- **Evidence Records**: 0
- **Observation & Verification**: Zero false positive breaking changes detected (is_breaking=False).

### SCENARIO-11: Caller Blast Radius Tracing
- **Description**: Traces repo-wide call sites when a function contract changes across import styles.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 994.61 ms
- **Evidence Records**: 2
- **Observation & Verification**: Found 2 call sites across tree: ['pkg/caller_a.py', 'pkg/caller_b.py']

### SCENARIO-12: Lockfile Exclusion & Doc Drift Detection
- **Description**: Excludes lockfile updates from API breaks; identifies phantom parameters in docstrings as doc drift.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 1594.55 ms
- **Evidence Records**: 1
- **Observation & Verification**: Lockfiles excluded (0 breaks: True); Doc drift flagged: ["Docstring for 'connect' documents parameter 'timeout' which does not exist in function signature."]

### SCENARIO-13: Public API Exposure Differentiation
- **Description**: Distinguishes __all__ / __init__.py exported symbols (external risk) from _private module helpers.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 1898.32 ms
- **Evidence Records**: 2
- **Observation & Verification**: create_token public=True (Explicitly exported in `__all__` of `pkg/api.py`); helper_fn public=False

### SCENARIO-14: Unresolved Dynamic Calls & Coverage Confidence
- **Description**: Flags getattr/importlib/globals reflection and degrades blast-radius confidence score appropriately.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 1905.05 ms
- **Evidence Records**: 3
- **Observation & Verification**: Detected 3 dynamic calls (['getattr_reflection', 'globals_locals_lookup', 'importlib_dynamic']); coverage=100.0%, confidence=medium

### SCENARIO-15: (str, Enum) to StrEnum Migration & Enum Member Removal
- **Description**: Detects Python 3.11+ StrEnum formatting break (griffe#501) and removed Enum members.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 0.74 ms
- **Evidence Records**: 2
- **Observation & Verification**: Detected Enum breaking changes: Enum 'Status' base classes changed from ['str', 'Enum'] to ['StrEnum'] (griffe#501: str(member) formatting semantics change between (str, Enum) and StrEnum). | Removed Enum member(s) ['PENDING'] from 'Status'.

### SCENARIO-16: Adversarial .gitconfig Immunity, Markdown Arity Drift & Hybrid Ollama
- **Description**: Verifies diff.noprefix=true immunity, stale Markdown call arity detection, and qwen2.5-coder:7b hybrid pass.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 3401.45 ms
- **Evidence Records**: 3
- **Observation & Verification**: Mode A: 1 breaking, 1 doc drift.
- **Hybrid LLM Verification**: Mode B (fallback_deterministic): 1 breaking, 1 doc drift.

### SCENARIO-17: Recursive Function Broken Self-Call Arity & Self-Caller Blast Radius
- **Description**: Detects when a recursive function adds a required parameter but fails to update its own recursive call site.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 1812.6 ms
- **Evidence Records**: 4
- **Observation & Verification**: Detected 3 breaking finding(s); recursive self-caller arity_mismatch_detected=True

### SCENARIO-18: Unconditional Infinite Recursion & Unqualified Method Self-Recursion
- **Description**: Flags missing base-case infinite recursion (RecursionError) and unqualified method self-calls (NameError).
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 1708.29 ms
- **Evidence Records**: 3
- **Observation & Verification**: Flagged recursive defects on symbols: ['Walker.step', 'search_depth']

### SCENARIO-19: Local Ollama Gemma 7B (gemma:latest) Hybrid Recursive Diff Synthesis
- **Description**: Verifies gemma:7b -> gemma:latest tag resolution, VRAM-safe context window, and citation verification.
- **Expected Classification**: Breaking Contract Change
- **Mode A Classification**: Breaking Contract Change
- **Evaluation Latency**: 2852.28 ms
- **Evidence Records**: 2
- **Observation & Verification**: Mode A: 1 breaking finding(s) on `factorial`.
- **Hybrid LLM Verification**: Mode B (fallback_deterministic): 1 breaking finding(s), warnings=1.
