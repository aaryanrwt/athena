---
name: athena-audit
description: One-step Athena review of the current changes - potential breaking changes, broken callers (blast radius), and impacted tests - before you commit or push.
argument-hint: "[base-ref] [target-ref] (default: HEAD WORKING_TREE)"
disable-model-invocation: true
---

# Athena audit: breaking changes and blast radius

Run a read-only Athena review of the current change set and report what could break. Do not edit any files.

Arguments: `$ARGUMENTS`

1. **Pick the range.** The first argument is the base ref and the second is the target ref. With no arguments, compare `HEAD` against `WORKING_TREE` (uncommitted edits). If the user asks for the staged changes only, run `athena check --staged` (step 4) instead.
2. **Find breaking changes.** Call the Athena MCP tool `detect_potential_breaking_changes` with `repo_path` set to the repository root (the current project directory), `base_ref`, `target_ref`, and `detail="summary"`. Page through details with `inspect_analysis_view` only when the summary is not enough.
3. **Find impacted tests.** Call `predict_affected_tests` with the same `repo_path`, `base_ref`, and `target_ref`.
4. **CLI fallback.** If the Athena MCP tools are not available, run the CLI instead, for example `athena breaking-changes . --base <base> --target <target>`, `athena affected-tests . --base <base> --target <target>`, or `athena check --staged`. If `athena` is not on `PATH`, use `uvx --from athena-mcp athena ...`.
5. **Report.** Give:
   - a verdict: **block** when any hard breaking change exists, **review** for advisories only, **clear** when nothing was found;
   - a table of each changed symbol, the kind of change, its broken or at-risk callers (file and line), and the confidence;
   - the impacted tests to run;
   - the analysis coverage, and state plainly when `completeness` is not `complete`. Never claim an empty result is complete when coverage is partial.
6. **Next steps.** Suggest `athena fix` / `generate_fix_plan` (dry run first) for mechanical fixes and `athena repair` / `prepare_ai_repair_tasks` for semantic ones. Do not apply them unless the user asks.
