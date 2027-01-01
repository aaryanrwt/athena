"""Closed-Loop Compiler, Test, and AST Remediation Verifier (`athena verify-fix` & `athena repair`).

Combines deterministic AST blast-radius re-auditing with real local compiler/typechecker
checks, targeted affected-test execution, universal AI provider iterations, and atomic
working-tree rollback when verification gates fail.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
# Toolchains and test runners are executed strictly via allowlisted argv lists with shell=False.
import subprocess  # nosec B404
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Literal

_REAL_SUBPROCESS_RUN = subprocess.run

from pydantic import BaseModel, Field

from athena.ai_providers import (
    AIProviderPatchResult,
    AIRepairTask,
    SUPPORTED_AI_PROVIDERS,
    TEST_CONFIG_FILENAMES,
    augment_repair_tasks_with_error_slices,
    build_ai_repair_tasks,
    extract_error_file_locations,
    invoke_ai_provider_for_task,
    is_snapshot_or_golden_path,
    resolve_ai_provider,
    verify_context_slices_fresh,
)
from athena.ast_analyzer import run_structural_code_analysis
from athena.evidence_store import truncate_head_tail
from athena.git_inspector import extract_revision_range_data
from athena.ollama_engine import DEFAULT_OLLAMA_BASE_URL
from athena.remediation import (
    FixPatch,
    FixPlanReport,
    _apply_patches_safely,
    capture_file_snapshots,
    generate_fix_plan,
    restore_file_snapshots,
)
from athena.security import AthenaValidationError, is_safe_repo_file, redact_model, redact_secrets, validate_repo_path
from athena.test_selector import predict_affected_tests


class CommandCheckResult(BaseModel):
    """Execution summary for one compiler, typechecker, or test command."""

    tool: str
    status: Literal["passed", "failed", "skipped_tool_missing", "skipped_no_targets", "timed_out"]
    command: str
    exit_code: int | None = None
    duration_ms: float = 0.0
    output_excerpt: str = ""
    truncated: bool = False
    error_locations: list[str] = Field(default_factory=list)


class VerifyFixReport(BaseModel):
    """Output contract for ``athena verify-fix`` and ``verify_fix`` MCP tool."""

    status: Literal["ok", "error"]
    verified_ok: bool = False
    verification_status: Literal[
        "verified_pass",
        "verified_fail",
        "unverified_missing_toolchain",
        "unverified_no_checks",
        "unverified_checks_disabled",
        "error",
    ] = "verified_fail"
    verification_confidence: Literal["high", "medium", "low", "none"] = "none"
    unverified_reasons: list[str] = Field(default_factory=list)
    repo_path: str
    base_ref: str
    target_ref: str
    remaining_breaking_findings_count: int = 0
    remaining_broken_callers_count: int = 0
    remaining_public_api_breaks_count: int = 0
    remaining_doc_drift_count: int = 0
    typecheck_results: list[CommandCheckResult] = Field(default_factory=list)
    test_results: list[CommandCheckResult] = Field(default_factory=list)
    affected_tests_selected: list[str] = Field(default_factory=list)
    feedback_for_ai: str = ""
    summary: str = ""
    error_code: str | None = None
    error_message: str | None = None


class RepairIterationRecord(BaseModel):
    """Telemetry for a single closed-loop AI repair + verification cycle."""

    iteration: int = Field(ge=1)
    provider: str
    model: str | None = None
    ai_patches_proposed: int = 0
    ai_patches_applied: int = 0
    conflicts_count: int = 0
    task_results: list[AIProviderPatchResult] = Field(default_factory=list)
    verification: VerifyFixReport | None = None


class ClosedLoopRepairReport(BaseModel):
    """Output contract for ``athena repair`` and ``run_ai_repair`` MCP tool."""

    status: Literal["ok", "error"]
    repo_path: str
    base_ref: str
    target_ref: str
    provider_requested: str
    provider_used: str
    model_used: str | None = None
    dry_run: bool = True
    mechanical_fix_plan: FixPlanReport | None = None
    ai_repair_tasks: list[AIRepairTask] = Field(default_factory=list)
    ai_patches: list[FixPatch] = Field(default_factory=list)
    iterations: list[RepairIterationRecord] = Field(default_factory=list)
    final_verification: VerifyFixReport | None = None
    verified_ok: bool = False
    rolled_back: bool = False
    summary: str = ""
    error_code: str | None = None
    error_message: str | None = None


_SYNTAX_ONLY_TOOLS = frozenset({"python:py_compile", "node:check", "php:lint", "ruby:check"})
_SCALAC_CHECK_CACHE: dict[str, bool] = {}


def _which_cmd(*names: str) -> str | None:
    for name in names:
        hit = shutil.which(name)
        if hit:
            return hit
    return None


def _coerce_repo_root(repo_root: str | Path | None) -> Path | None:
    if repo_root is None:
        return None
    return repo_root if isinstance(repo_root, Path) else Path(repo_root)


def _find_enclosing_csproj(repo_root: Path, rel_path: str) -> str | None:
    cur = (repo_root / rel_path).parent
    for _ in range(8):
        if cur == repo_root.parent:
            break
        try:
            projs = sorted(cur.glob("*.csproj"))
        except OSError:
            projs = []
        if projs:
            try:
                return projs[0].relative_to(repo_root).as_posix()
            except ValueError:
                return None
        if cur == repo_root:
            break
        cur = cur.parent
    return None


def _resolve_dotnet_projects(repo_root: Path, cs_files: list[str]) -> list[str]:
    projs: list[str] = []
    seen: set[str] = set()
    for rel in cs_files:
        hit = _find_enclosing_csproj(repo_root, rel)
        if hit and hit not in seen:
            seen.add(hit)
            projs.append(hit)
            if len(projs) >= 3:
                break
    return projs


def _repo_has_dotnet_project(repo_root: Path, candidate_files: list[str] | None = None) -> bool:
    patterns = ("*.sln", "*.slnx", "*.csproj", "Directory.Build.props")
    for pat in patterns:
        if list(repo_root.glob(pat)):
            return True
    try:
        for child in repo_root.iterdir():
            if child.is_dir() and not child.name.startswith("."):
                for pat in patterns:
                    if list(child.glob(pat)):
                        return True
    except OSError:
        pass
    for rel in candidate_files or []:
        if rel.endswith(".cs") and _find_enclosing_csproj(repo_root, rel):
            return True
    return False


def _parse_cargo_manifest(cargo_toml: Path) -> tuple[str | None, bool, bool]:
    """Return (package_name, is_workspace, needs_full_feature)."""
    try:
        txt = cargo_toml.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None, False, False
    is_workspace = "[workspace]" in txt
    pkg_name: str | None = None
    in_package = False
    for raw_line in txt.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            in_package = line == "[package]"
            continue
        if in_package:
            m = re.match(r'^name\s*=\s*["\']([^"\']+)["\']', line)
            if m:
                pkg_name = m.group(1)
                break
    has_empty_default = bool(re.search(r"(?m)^default\s*=\s*\[\s*\]", txt))
    has_full_feat = bool(re.search(r"(?m)^full\s*=", txt))
    return pkg_name, is_workspace, (has_empty_default and has_full_feat)


def _resolve_rust_targets(
    repo_root: Path,
    rs_files: list[str],
    selected_rs_tests: list[str],
) -> dict[str, Any]:
    root_toml = repo_root / "Cargo.toml"
    _, root_is_ws, root_needs_full = _parse_cargo_manifest(root_toml)
    manifest_cache: dict[str, tuple[str, str | None, bool]] = {}

    def _enclosing_crate(rel_path: str) -> tuple[str, str | None, bool]:
        rel_dir = Path(rel_path).parent.as_posix()
        cur = Path(rel_dir) if rel_dir != "." else Path(".")
        for _ in range(8):
            key = cur.as_posix()
            if key in manifest_cache:
                return manifest_cache[key]
            toml_path = (repo_root / key / "Cargo.toml") if key != "." else (repo_root / "Cargo.toml")
            if toml_path.is_file():
                pkg_name, _, needs_full = _parse_cargo_manifest(toml_path)
                val = (key, pkg_name, needs_full or root_needs_full)
                manifest_cache[key] = val
                return val
            if key == ".":
                break
            cur = cur.parent if cur.parent != cur else Path(".")
        return (".", None, root_needs_full)

    packages: list[str] = []
    seen_pkgs: set[str] = set()
    integration_tests: list[tuple[str | None, str, bool]] = []
    seen_int: set[tuple[str | None, str]] = set()
    unit_tests: list[tuple[str | None, str, bool]] = []
    seen_unit: set[tuple[str | None, str]] = set()
    needs_full_any = root_needs_full

    for rel in [*rs_files, *selected_rs_tests]:
        crate_dir, pkg_name, crate_full = _enclosing_crate(rel)
        needs_full_any = needs_full_any or crate_full
        if pkg_name and pkg_name not in seen_pkgs:
            seen_pkgs.add(pkg_name)
            packages.append(pkg_name)

    for rel in selected_rs_tests:
        crate_dir, pkg_name, crate_full = _enclosing_crate(rel)
        p_obj = Path(rel)
        tests_root = Path("tests") if crate_dir == "." else (Path(crate_dir) / "tests")
        if p_obj.parent == tests_root:
            k = (pkg_name, p_obj.stem)
            if k not in seen_int:
                seen_int.add(k)
                integration_tests.append((pkg_name, p_obj.stem, crate_full))
        else:
            k = (pkg_name, p_obj.stem)
            if k not in seen_unit:
                seen_unit.add(k)
                unit_tests.append((pkg_name, p_obj.stem, crate_full))

    return {
        "is_workspace": root_is_ws,
        "packages": packages[:4],
        "needs_full": needs_full_any,
        "integration_tests": integration_tests[:3],
        "unit_tests": unit_tests[:3],
    }


def _has_dotnet_sdk(dotnet_bin: str | None) -> bool:
    if not dotnet_bin:
        return False
    try:
        proc = subprocess.run(
            [dotnet_bin, "--list-sdks"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=8,
            check=False,
        )
        return proc.returncode == 0 and bool((proc.stdout or "").strip())
    except (OSError, subprocess.TimeoutExpired):
        return False


def _has_working_scalac(scalac_bin: str | None) -> bool:
    """Return True only if scalac runs cleanly on the active JVM runtime (catches Java 8 vs Scala 3 mismatch)."""
    if not scalac_bin:
        return False
    cache_key = f"{scalac_bin}|{os.environ.get('JAVA_HOME', '')}"
    if cache_key in _SCALAC_CHECK_CACHE:
        return _SCALAC_CHECK_CACHE[cache_key]
    try:
        proc = subprocess.run(
            [scalac_bin, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=12,
            check=False,
        )
        ok = proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    _SCALAC_CHECK_CACHE[cache_key] = ok
    return ok


def _resolve_repo_python(repo_root: Path | None = None) -> str:
    """Prefer ATHENA_TARGET_PYTHON or a project-local .venv/venv interpreter over Athena's own sys.executable."""
    override = os.environ.get("ATHENA_TARGET_PYTHON", "").strip()
    if override:
        cand = Path(override).expanduser()
        if cand.is_file():
            return str(cand)
    if repo_root is not None:
        rel_cands = (
            (".venv", "Scripts", "python.exe"),
            ("venv", "Scripts", "python.exe"),
            (".venv", "bin", "python"),
            ("venv", "bin", "python"),
            (".venv", "bin", "python3"),
            ("venv", "bin", "python3"),
        )
        for parts in rel_cands:
            cand = repo_root.joinpath(*parts)
            if cand.is_file() and is_safe_repo_file(repo_root, cand):
                return str(cand)
    return sys.executable


def detect_available_toolchains(repo_root: str | Path | None = None) -> dict[str, Any]:
    """Detect installed compilers, typecheckers, test runners, and active project manifests."""
    root_path = _coerce_repo_root(repo_root)
    dotnet_bin = _which_cmd("dotnet.exe", "dotnet")
    scalac_bin = _which_cmd("scalac.bat", "scalac.cmd", "scalac")
    binaries: dict[str, str | None] = {
        "python": _resolve_repo_python(root_path),
        "mypy": _which_cmd("mypy.exe", "mypy"),
        "pyright": _which_cmd("pyright.cmd", "pyright"),
        "go": _which_cmd("go.exe", "go"),
        "cargo": _which_cmd("cargo.exe", "cargo"),
        "node": _which_cmd("node.exe", "node"),
        "tsc": _which_cmd("tsc.cmd", "tsc"),
        "dotnet": dotnet_bin if _has_dotnet_sdk(dotnet_bin) else None,
        "php": _which_cmd("php.exe", "php"),
        "swift": _which_cmd("swift.exe", "swift"),
        "javac": _which_cmd("javac.exe", "javac"),
        "kotlinc": _which_cmd("kotlinc.bat", "kotlinc.cmd", "kotlinc"),
        "scalac": scalac_bin if _has_working_scalac(scalac_bin) else None,
        "ruby": _which_cmd("ruby.exe", "ruby"),
        "cpp": _which_cmd("clang++.exe", "clang++", "g++.exe", "g++"),
        "mvn": _which_cmd("mvn.cmd", "mvn"),
        "sbt": _which_cmd("sbt.bat", "sbt.cmd", "sbt"),
    }
    manifests: list[str] = []
    if root_path is not None and root_path.is_dir():
        for name in (
            "pyproject.toml",
            "setup.py",
            "go.mod",
            "Cargo.toml",
            "tsconfig.json",
            "package.json",
            "composer.json",
            "Package.swift",
            "pom.xml",
            "build.gradle",
            "build.gradle.kts",
            "build.sbt",
            "Gemfile",
            "CMakeLists.txt",
        ):
            if (root_path / name).is_file():
                manifests.append(name)
        if _repo_has_dotnet_project(root_path):
            manifests.append("*.csproj/*.sln/*.slnx")
        local_tsc = root_path / "node_modules" / ".bin" / ("tsc.cmd" if sys.platform == "win32" else "tsc")
        if local_tsc.is_file() and binaries["tsc"] is None:
            binaries["tsc"] = str(local_tsc)

    return {
        "available": {k: bool(v) for k, v in binaries.items()},
        "manifests_detected": manifests,
    }


def _find_local_js_test_runner(repo_root: Path) -> tuple[str, str] | None:
    bin_dir = repo_root / "node_modules" / ".bin"
    if not bin_dir.is_dir():
        return None
    sfx = ".cmd" if sys.platform == "win32" else ""
    for runner in ("playwright", "vitest", "jest", "mocha"):
        cand = bin_dir / f"{runner}{sfx}"
        if cand.is_file():
            return runner, str(cand)
    return None


def _build_verification_specs(
    repo_root: Path,
    candidate_files: list[str],
    selected_tests: list[str],
    *,
    timeout_sec: int,
    run_typecheck: bool,
    run_tests: bool,
) -> list[dict[str, Any]]:
    """Build targeted compiler/typecheck and test command specs shared by execution and MCP planning."""
    specs: list[dict[str, Any]] = []
    existing_candidates = [
        rel
        for rel in dict.fromkeys(candidate_files)
        if (repo_root / rel).is_file() and is_safe_repo_file(repo_root, repo_root / rel)
    ]
    existing_tests = [
        t
        for t in dict.fromkeys(selected_tests)
        if (repo_root / t).is_file() and is_safe_repo_file(repo_root, repo_root / t)
    ]

    py_files = [f for f in existing_candidates if f.endswith(".py")][:50]
    go_files = [f for f in existing_candidates if f.endswith(".go")]
    rs_files = [f for f in existing_candidates if f.endswith(".rs")]
    ts_files = [f for f in existing_candidates if f.endswith((".ts", ".tsx", ".mts", ".cts"))]
    js_files = [f for f in existing_candidates if f.endswith((".js", ".mjs", ".cjs"))][:25]
    cs_files = [f for f in existing_candidates if f.endswith(".cs")]
    php_files = [f for f in existing_candidates if f.endswith(".php")][:25]
    java_files = [f for f in existing_candidates if f.endswith(".java")][:25]
    kt_files = [f for f in existing_candidates if f.endswith(".kt")][:25]
    swift_files = [f for f in existing_candidates if f.endswith(".swift")][:25]
    scala_files = [f for f in existing_candidates if f.endswith(".scala")][:25]
    rb_files = [f for f in existing_candidates if f.endswith(".rb")][:25]
    c_files = [f for f in existing_candidates if f.endswith(".c")][:25]
    cpp_files = [f for f in existing_candidates if f.endswith((".cpp", ".cc", ".cxx", ".h", ".hpp"))][:25]
    out_tmp_dir = str(Path(tempfile.gettempdir()) / "athena_verify_out")

    if run_typecheck:
        if py_files:
            py_exe = _resolve_repo_python(repo_root)
            specs.append({"phase": "typecheck", "tool": "python:py_compile", "cmd": [py_exe, "-m", "py_compile", *py_files], "stop_group": None})
            has_mypy, has_pyright = _python_typecheck_configured(repo_root)
            if has_mypy:
                mypy_bin = _which_cmd("mypy.exe", "mypy")
                if mypy_bin:
                    specs.append({"phase": "typecheck", "tool": "mypy", "cmd": [mypy_bin, "--follow-imports=silent", *py_files[:8]], "stop_group": None, "timeout_sec": min(timeout_sec, 45)})
            if has_pyright:
                pyr_bin = _which_cmd("pyright.cmd", "pyright")
                if pyr_bin:
                    specs.append({"phase": "typecheck", "tool": "pyright", "cmd": [pyr_bin, *py_files[:8]], "stop_group": None})

        if go_files and (repo_root / "go.mod").is_file():
            go_bin = _which_cmd("go.exe", "go")
            if go_bin:
                pkg_dirs = list(
                    dict.fromkeys(
                        ("./" + Path(f).parent.as_posix()) if Path(f).parent != Path(".") else "."
                        for f in go_files
                    )
                )[:6]
                specs.append({"phase": "typecheck", "tool": "go:vet", "cmd": [go_bin, "vet", *pkg_dirs], "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "go:vet", "cmd": None, "display": "go vet", "missing_msg": "Go toolchain not found on PATH."})

        if rs_files and (repo_root / "Cargo.toml").is_file():
            cargo_bin = _which_cmd("cargo.exe", "cargo")
            if cargo_bin:
                rust_info = _resolve_rust_targets(repo_root, rs_files, [t for t in existing_tests if t.endswith(".rs")])
                pkg_flags: list[str] = []
                if rust_info["is_workspace"] and rust_info["packages"]:
                    for pkg in rust_info["packages"]:
                        pkg_flags.extend(["-p", pkg])
                specs.append({"phase": "typecheck", "tool": "cargo:check", "cmd": [cargo_bin, "check", "--quiet", *pkg_flags], "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "cargo:check", "cmd": None, "display": "cargo check", "missing_msg": "Cargo toolchain not found on PATH."})

        if ts_files and (repo_root / "tsconfig.json").is_file():
            local_tsc = repo_root / "node_modules" / ".bin" / ("tsc.cmd" if sys.platform == "win32" else "tsc")
            tsc_bin = str(local_tsc) if local_tsc.is_file() else _which_cmd("tsc.cmd", "tsc")
            if tsc_bin:
                specs.append({"phase": "typecheck", "tool": "tsc", "cmd": [tsc_bin, "--noEmit"], "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "tsc", "cmd": None, "display": "tsc --noEmit", "missing_msg": "TypeScript compiler `tsc` not found."})

        if js_files:
            node_bin = _which_cmd("node.exe", "node")
            if node_bin:
                for jf in js_files:
                    specs.append({"phase": "typecheck", "tool": "node:check", "cmd": [node_bin, "--check", jf], "stop_group": "node:check"})
            else:
                specs.append({"phase": "typecheck", "tool": "node:check", "cmd": None, "display": "node --check", "missing_msg": "Node.js runtime not found on PATH."})

        if cs_files and _repo_has_dotnet_project(repo_root, existing_candidates):
            dotnet_bin = _which_cmd("dotnet.exe", "dotnet")
            if dotnet_bin and _has_dotnet_sdk(dotnet_bin):
                has_assets = any(repo_root.glob("**/obj/project.assets.json"))
                base_flags = ["--no-restore"] if has_assets else []
                projs = _resolve_dotnet_projects(repo_root, cs_files)
                targets = projs if projs else [None]
                for proj in targets:
                    cmd = [dotnet_bin, "build", *([proj] if proj else []), *base_flags, "--nologo", "-v", "quiet"]
                    specs.append({"phase": "typecheck", "tool": "dotnet:build", "cmd": cmd, "stop_group": "dotnet:build"})
            else:
                specs.append({
                    "phase": "typecheck",
                    "tool": "dotnet:build",
                    "cmd": None,
                    "display": "dotnet build",
                    "missing_msg": "No .NET SDK installed (`dotnet --list-sdks` empty).",
                })

        if php_files:
            php_bin = _which_cmd("php.exe", "php")
            if php_bin:
                for pf in php_files:
                    specs.append({"phase": "typecheck", "tool": "php:lint", "cmd": [php_bin, "-l", pf], "stop_group": "php:lint"})
            else:
                specs.append({"phase": "typecheck", "tool": "php:lint", "cmd": None, "display": "php -l", "missing_msg": "PHP CLI not found on PATH."})

        if java_files:
            has_pom = (repo_root / "pom.xml").is_file()
            has_gradle = (repo_root / "build.gradle").is_file() or (repo_root / "build.gradle.kts").is_file()
            mvn_bin = _which_cmd("mvn.cmd", "mvn")
            gw = repo_root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
            gradle_bin = str(gw) if gw.is_file() else _which_cmd("gradle.bat", "gradle")
            javac_bin = _which_cmd("javac.exe", "javac")
            if has_pom and mvn_bin:
                specs.append({"phase": "typecheck", "tool": "maven:compile", "cmd": [mvn_bin, "-q", "test-compile"], "stop_group": None})
            elif has_gradle and gradle_bin:
                specs.append({"phase": "typecheck", "tool": "gradle:compile", "cmd": [gradle_bin, "--no-daemon", "-q", "testClasses"], "stop_group": None})
            elif not has_pom and not has_gradle and javac_bin:
                specs.append({"phase": "typecheck", "tool": "javac", "cmd": [javac_bin, "-d", out_tmp_dir, *java_files[:10]], "create_dir": out_tmp_dir, "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "javac", "cmd": None, "display": "javac / mvn / gradle", "missing_msg": "Java compiler/build tool (`javac`, `mvn`, or Gradle) unavailable."})

        if kt_files:
            has_gradle = (repo_root / "build.gradle").is_file() or (repo_root / "build.gradle.kts").is_file()
            has_pom = (repo_root / "pom.xml").is_file()
            kotlinc_bin = _which_cmd("kotlinc.bat", "kotlinc.cmd", "kotlinc")
            mvn_bin = _which_cmd("mvn.cmd", "mvn")
            gw = repo_root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
            gradle_bin = str(gw) if gw.is_file() else _which_cmd("gradle.bat", "gradle")
            if has_pom and mvn_bin:
                specs.append({"phase": "typecheck", "tool": "maven:kotlin-compile", "cmd": [mvn_bin, "-q", "test-compile"], "stop_group": None})
            elif has_gradle and gradle_bin:
                specs.append({"phase": "typecheck", "tool": "gradle:kotlin-compile", "cmd": [gradle_bin, "--no-daemon", "-q", "testClasses"], "stop_group": None})
            elif not has_gradle and not has_pom and kotlinc_bin:
                specs.append({"phase": "typecheck", "tool": "kotlinc", "cmd": [kotlinc_bin, *kt_files[:6], "-d", out_tmp_dir], "create_dir": out_tmp_dir, "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "kotlinc", "cmd": None, "display": "kotlinc / gradle", "missing_msg": "Kotlin compiler (`kotlinc` / Gradle) unavailable."})

        if swift_files or (repo_root / "Package.swift").is_file():
            swift_bin = _which_cmd("swift.exe", "swift")
            if swift_bin:
                if (repo_root / "Package.swift").is_file():
                    specs.append({"phase": "typecheck", "tool": "swift:build", "cmd": [swift_bin, "build"], "stop_group": None})
                elif swift_files:
                    specs.append({"phase": "typecheck", "tool": "swift:typecheck", "cmd": [swift_bin, "-typecheck", *swift_files[:8]], "stop_group": None})
            elif swift_files:
                specs.append({"phase": "typecheck", "tool": "swift:build", "cmd": None, "display": "swift build", "missing_msg": "Swift toolchain not found on PATH."})

        if scala_files:
            has_sbt = (repo_root / "build.sbt").is_file()
            sbt_bin = _which_cmd("sbt.bat", "sbt.cmd", "sbt")
            scalac_bin = _which_cmd("scalac.bat", "scalac.cmd", "scalac")
            if has_sbt:
                if sbt_bin:
                    specs.append({"phase": "typecheck", "tool": "sbt:compile", "cmd": [sbt_bin, "Test/compile"], "stop_group": None})
                else:
                    specs.append({"phase": "typecheck", "tool": "sbt:compile", "cmd": None, "display": "sbt Test/compile", "missing_msg": "Scala `sbt` build tool unavailable for build.sbt project."})
            elif scalac_bin and _has_working_scalac(scalac_bin):
                specs.append({"phase": "typecheck", "tool": "scalac", "cmd": [scalac_bin, "-d", out_tmp_dir, *scala_files[:6]], "create_dir": out_tmp_dir, "stop_group": None})
            else:
                specs.append({"phase": "typecheck", "tool": "scalac", "cmd": None, "display": "scalac", "missing_msg": "Working Scala compiler (`scalac`) unavailable (missing binary or incompatible JVM runtime)."})

        if rb_files:
            ruby_bin = _which_cmd("ruby.exe", "ruby")
            if ruby_bin:
                for rf in rb_files:
                    specs.append({"phase": "typecheck", "tool": "ruby:check", "cmd": [ruby_bin, "-c", rf], "stop_group": "ruby:check"})
            else:
                specs.append({"phase": "typecheck", "tool": "ruby:check", "cmd": None, "display": "ruby -c", "missing_msg": "Ruby runtime not found on PATH."})

        if c_files or cpp_files:
            inc_dirs = [d for d in ("include", "lib", "src", ".") if (repo_root / d).is_dir()]
            inc_flags = [f"-I{d}" for d in inc_dirs]
            cmake_configured = (repo_root / "build" / "CMakeCache.txt").is_file()
            cmake_bin = _which_cmd("cmake.exe", "cmake") if cmake_configured else None
            if cmake_configured and cmake_bin:
                specs.append({"phase": "typecheck", "tool": "cmake:build", "cmd": [cmake_bin, "--build", "build"], "stop_group": None})
            else:
                if c_files:
                    c_bin = _which_cmd("gcc.exe", "gcc", "clang.exe", "clang")
                    if c_bin:
                        specs.append({"phase": "typecheck", "tool": "c:check", "cmd": [c_bin, "-fsyntax-only", *inc_flags, *c_files[:8]], "stop_group": None})
                    else:
                        specs.append({"phase": "typecheck", "tool": "c:check", "cmd": None, "display": "gcc / clang", "missing_msg": "C compiler (`gcc` / `clang`) unavailable."})
                if cpp_files:
                    cpp_bin = _which_cmd("clang++.exe", "clang++", "g++.exe", "g++")
                    standalone_cpp = [f for f in cpp_files if not f.endswith((".h", ".hpp"))][:8]
                    if cpp_bin and standalone_cpp:
                        specs.append({"phase": "typecheck", "tool": "cpp:check", "cmd": [cpp_bin, "-fsyntax-only", "-std=c++17", *inc_flags, *standalone_cpp], "stop_group": None})
                    else:
                        specs.append({"phase": "typecheck", "tool": "cpp:check", "cmd": None, "display": "clang++ / g++ / cmake", "missing_msg": "C/C++ compiler or project build toolchain unavailable."})

    if run_tests:
        py_tests = [t for t in existing_tests if t.endswith(".py")]
        if py_tests:
            py_path_entries = [str(repo_root)]
            if (repo_root / "src").is_dir():
                py_path_entries.insert(0, str(repo_root / "src"))
            if os.environ.get("PYTHONPATH"):
                py_path_entries.append(os.environ["PYTHONPATH"])
            py_exe = _resolve_repo_python(repo_root)
            specs.append({
                "phase": "test",
                "tool": "pytest",
                "cmd": [py_exe, "-m", "pytest", "-q", "--no-header", "-W", "default::pytest.PytestDeprecationWarning", *py_tests],
                "extra_env": {"PYTHONPATH": os.pathsep.join(py_path_entries), "PYTHONDONTWRITEBYTECODE": "1"},
                "stop_group": None,
            })

        go_tests = [t for t in existing_tests if t.endswith("_test.go")]
        if (repo_root / "go.mod").is_file():
            go_pkg_dirs: list[str] = []
            if go_tests:
                go_pkg_dirs = list(
                    dict.fromkeys(
                        ("./" + Path(f).parent.as_posix()) if Path(f).parent != Path(".") else "."
                        for f in go_tests
                    )
                )[:6]
            elif go_files:
                seen_go_dirs: set[str] = set()
                for gf in go_files:
                    parent = Path(gf).parent
                    dir_rel = ("./" + parent.as_posix()) if parent != Path(".") else "."
                    if dir_rel in seen_go_dirs:
                        continue
                    seen_go_dirs.add(dir_rel)
                    pkg_dir_abs = repo_root / parent
                    if pkg_dir_abs.is_dir() and any(pkg_dir_abs.glob("*_test.go")):
                        go_pkg_dirs.append(dir_rel)
                    if len(go_pkg_dirs) >= 6:
                        break
            if go_pkg_dirs:
                go_bin = _which_cmd("go.exe", "go")
                if go_bin:
                    go_t_arg = f"-timeout={max(5, timeout_sec - 5)}s"
                    specs.append({
                        "phase": "test",
                        "tool": "go:test",
                        "cmd": [go_bin, "test", "-json", "-short", "-count=1", go_t_arg, *go_pkg_dirs],
                        "stop_group": None,
                    })
                else:
                    specs.append({"phase": "test", "tool": "go:test", "cmd": None, "display": "go test", "missing_msg": "Go toolchain not found on PATH."})

        rs_tests = [t for t in existing_tests if t.endswith(".rs")]
        rs_touched = bool(rs_tests or rs_files)
        if rs_touched and (repo_root / "Cargo.toml").is_file():
            cargo_bin = _which_cmd("cargo.exe", "cargo")
            if cargo_bin:
                rust_info = _resolve_rust_targets(repo_root, rs_files, rs_tests)
                if rust_info["integration_tests"]:
                    for pkg_name, stem, crate_full in rust_info["integration_tests"]:
                        cmd = [cargo_bin, "test", "--quiet"]
                        if pkg_name:
                            cmd.extend(["-p", pkg_name])
                        if crate_full:
                            cmd.extend(["--features", "full"])
                        cmd.extend(["--test", stem])
                        specs.append({"phase": "test", "tool": "cargo:test", "cmd": cmd, "stop_group": "cargo:test"})
                elif rust_info["unit_tests"]:
                    for pkg_name, stem, crate_full in rust_info["unit_tests"]:
                        cmd = [cargo_bin, "test", "--quiet"]
                        if pkg_name:
                            cmd.extend(["-p", pkg_name])
                        if crate_full:
                            cmd.extend(["--features", "full"])
                        cmd.extend(["--lib", stem])
                        specs.append({"phase": "test", "tool": "cargo:test", "cmd": cmd, "stop_group": "cargo:test"})
                elif rust_info["is_workspace"] and rust_info["packages"]:
                    cmd = [cargo_bin, "test", "--quiet"]
                    for pkg in rust_info["packages"]:
                        cmd.extend(["-p", pkg])
                    if rust_info["needs_full"]:
                        cmd.extend(["--features", "full"])
                    cmd.append("--lib")
                    specs.append({"phase": "test", "tool": "cargo:test", "cmd": cmd, "stop_group": None})
                else:
                    specs.append({"phase": "test", "tool": "cargo:test", "cmd": [cargo_bin, "test", "--quiet"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "cargo:test", "cmd": None, "display": "cargo test", "missing_msg": "Cargo toolchain not found on PATH."})

        runner_info = _find_local_js_test_runner(repo_root)
        is_mocha = bool(runner_info is not None and runner_info[0] == "mocha")
        js_tests = [
            t
            for t in existing_tests
            if (
                not is_mocha
                and t.endswith((".spec.ts", ".test.ts", ".spec.js", ".test.js", ".e2e.ts", ".e2e.js"))
            )
            or (is_mocha and t.endswith((".js", ".mjs", ".cjs")))
        ]
        if js_tests:
            if runner_info:
                rname, rbin = runner_info
                if rname == "playwright":
                    cmd = [rbin, "test", *js_tests[:10]]
                elif rname == "vitest":
                    cmd = [rbin, "run", *js_tests[:10]]
                elif rname == "mocha":
                    cmd = [rbin, *js_tests[:10]]
                else:
                    cmd = [rbin, "--runTestsByPath", *js_tests[:10]]
                specs.append({"phase": "test", "tool": "js:test", "cmd": cmd, "stop_group": None})
            else:
                specs.append({
                    "phase": "test",
                    "tool": "js:test",
                    "cmd": None,
                    "display": "playwright/vitest/jest/mocha",
                    "missing_msg": "No local JS/TS test runner installed in node_modules/.bin.",
                })

        cs_tests = [t for t in existing_tests if t.endswith(".cs")]
        if cs_tests and _repo_has_dotnet_project(repo_root, [*existing_candidates, *cs_tests]):
            dotnet_bin = _which_cmd("dotnet.exe", "dotnet")
            if dotnet_bin and _has_dotnet_sdk(dotnet_bin):
                has_assets = any(repo_root.glob("**/obj/project.assets.json"))
                base_flags = ["--no-restore"] if has_assets else []
                projs = _resolve_dotnet_projects(repo_root, cs_tests)
                targets = projs if projs else [None]
                for proj in targets:
                    cmd = [dotnet_bin, "test", *([proj] if proj else []), *base_flags, "--nologo", "-v", "quiet"]
                    specs.append({"phase": "test", "tool": "dotnet:test", "cmd": cmd, "stop_group": "dotnet:test"})
            else:
                specs.append({
                    "phase": "test",
                    "tool": "dotnet:test",
                    "cmd": None,
                    "display": "dotnet test",
                    "missing_msg": "No .NET SDK installed (`dotnet --list-sdks` empty).",
                })

        php_tests = [t for t in existing_tests if t.endswith(".php")]
        if php_tests:
            php_bin = _which_cmd("php.exe", "php")
            local_pu = repo_root / "vendor" / "bin" / "phpunit"
            pu_bin = str(local_pu) if local_pu.is_file() else _which_cmd("phpunit")
            if php_bin and pu_bin:
                specs.append({"phase": "test", "tool": "php:test", "cmd": [php_bin, pu_bin, *php_tests[:10]], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "php:test", "cmd": None, "display": "phpunit", "missing_msg": "PHP / PHPUnit not available locally."})

        java_tests = [t for t in existing_tests if t.endswith(".java")]
        if java_tests:
            mvn_bin = _which_cmd("mvn.cmd", "mvn")
            gw = repo_root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
            gradle_bin = str(gw) if gw.is_file() else _which_cmd("gradle.bat", "gradle")
            has_gradle = (repo_root / "build.gradle").is_file() or (repo_root / "build.gradle.kts").is_file()
            if (repo_root / "pom.xml").is_file() and mvn_bin:
                stems = ",".join(dict.fromkeys(Path(t).stem for t in java_tests[:6]))
                specs.append({"phase": "test", "tool": "java:test", "cmd": [mvn_bin, "-q", f"-Dtest={stems}", "test"], "stop_group": None})
            elif has_gradle and gradle_bin:
                specs.append({"phase": "test", "tool": "java:test", "cmd": [gradle_bin, "--no-daemon", "-q", "test"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "java:test", "cmd": None, "display": "mvn/gradle test", "missing_msg": "Java test runner (`mvn` / Gradle) unavailable."})

        kt_tests = [t for t in existing_tests if t.endswith(".kt")]
        if kt_tests:
            mvn_bin = _which_cmd("mvn.cmd", "mvn")
            gw = repo_root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")
            gradle_bin = str(gw) if gw.is_file() else _which_cmd("gradle.bat", "gradle")
            has_gradle = (repo_root / "build.gradle").is_file() or (repo_root / "build.gradle.kts").is_file()
            if (repo_root / "pom.xml").is_file() and mvn_bin:
                stems = ",".join(dict.fromkeys(Path(t).stem for t in kt_tests[:6]))
                specs.append({"phase": "test", "tool": "kotlin:test", "cmd": [mvn_bin, "-q", f"-Dtest={stems}", "test"], "stop_group": None})
            elif has_gradle and gradle_bin:
                specs.append({"phase": "test", "tool": "kotlin:test", "cmd": [gradle_bin, "--no-daemon", "-q", "test"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "kotlin:test", "cmd": None, "display": "gradle/mvn test", "missing_msg": "Kotlin test runner (Gradle / Maven) unavailable."})

        swift_tests = [t for t in existing_tests if t.endswith(".swift")]
        if swift_tests and (repo_root / "Package.swift").is_file():
            swift_bin = _which_cmd("swift.exe", "swift")
            if swift_bin:
                specs.append({"phase": "test", "tool": "swift:test", "cmd": [swift_bin, "test"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "swift:test", "cmd": None, "display": "swift test", "missing_msg": "Swift toolchain not found on PATH."})

        scala_tests = [t for t in existing_tests if t.endswith(".scala")]
        if scala_tests:
            sbt_bin = _which_cmd("sbt.bat", "sbt.cmd", "sbt")
            if (repo_root / "build.sbt").is_file() and sbt_bin:
                specs.append({"phase": "test", "tool": "scala:test", "cmd": [sbt_bin, "test"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "scala:test", "cmd": None, "display": "sbt test", "missing_msg": "Scala `sbt` test runner unavailable."})

        rb_tests = [t for t in existing_tests if t.endswith(".rb")]
        if rb_tests:
            ruby_bin = _which_cmd("ruby.exe", "ruby")
            rspec_bin = _which_cmd("rspec.bat", "rspec.cmd", "rspec")
            if ruby_bin and rspec_bin:
                specs.append({"phase": "test", "tool": "ruby:test", "cmd": [rspec_bin, *rb_tests[:10]], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "ruby:test", "cmd": None, "display": "rspec / bundle exec", "missing_msg": "Ruby / RSpec test runner unavailable."})

        cpp_tests = [t for t in existing_tests if t.endswith((".c", ".cpp", ".cc", ".cxx"))]
        if cpp_tests:
            ctest_bin = _which_cmd("ctest.exe", "ctest")
            if ctest_bin and (repo_root / "build" / "CTestTestfile.cmake").is_file():
                specs.append({"phase": "test", "tool": "cpp:test", "cmd": [ctest_bin, "--test-dir", "build", "--output-on-failure"], "stop_group": None})
            else:
                specs.append({"phase": "test", "tool": "cpp:test", "cmd": None, "display": "ctest / bazel test", "missing_msg": "C/C++ test runner unavailable."})

    return specs


def plan_verification_commands(
    repo_root: str | Path,
    candidate_files: list[str],
    selected_tests: list[str],
    *,
    timeout_sec: int = 120,
) -> list[dict[str, Any]]:
    """Return targeted compiler, typechecker, and test commands for MCP control-plane guidance."""
    root_path = _coerce_repo_root(repo_root)
    if root_path is None or not root_path.is_dir():
        return []
    specs = _build_verification_specs(
        root_path,
        candidate_files,
        selected_tests,
        timeout_sec=timeout_sec,
        run_typecheck=True,
        run_tests=True,
    )
    out: list[dict[str, Any]] = []
    for sp in specs:
        cmd = sp.get("cmd")
        out.append(
            {
                "phase": sp["phase"],
                "tool": sp["tool"],
                "command": " ".join(cmd) if cmd else str(sp.get("display") or sp["tool"]),
                "available": cmd is not None,
                **({"missing_reason": sp["missing_msg"]} if sp.get("missing_msg") else {}),
            }
        )
    return out


def _exec_check_cmd(
    tool_name: str,
    cmd: list[str],
    repo_root: Path,
    *,
    timeout_sec: int,
    extra_env: dict[str, str] | None = None,
    capture_out: dict[str, Any] | None = None,
) -> CommandCheckResult:
    """Run an allowlisted verification command with shell=False, bounded output, and process-tree timeout cleanup."""
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    t0 = time.perf_counter()
    if subprocess.run is not _REAL_SUBPROCESS_RUN:
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=timeout_sec,
                env=env,
                check=False,
            )
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            combined = "\n".join(part for part in ((proc.stdout or "").strip(), (proc.stderr or "").strip()) if part)
            redacted = redact_secrets(combined)
            err_locs = (
                [f"{p}:{ln}" for p, ln in extract_error_file_locations(repo_root, redacted, max_locations=12)]
                if proc.returncode != 0
                else []
            )
            excerpt, was_trunc, _ = truncate_head_tail(
                redacted,
                max_chars=2500,
                head_ratio=0.30 if proc.returncode != 0 else 0.65,
            )
            return CommandCheckResult(
                tool=tool_name,
                status="passed" if proc.returncode == 0 else "failed",
                command=" ".join(cmd[:8]) + (" ..." if len(cmd) > 8 else ""),
                exit_code=proc.returncode,
                duration_ms=dur_ms,
                output_excerpt=excerpt,
                truncated=was_trunc,
                error_locations=err_locs,
            )
        except subprocess.TimeoutExpired as exc:
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            raw_out = redact_secrets(str(exc.stdout or "") + "\n" + str(exc.stderr or ""))
            excerpt, was_trunc, _ = truncate_head_tail(raw_out.strip() or f"Timed out after {timeout_sec}s", max_chars=2500)
            return CommandCheckResult(
                tool=tool_name,
                status="timed_out",
                command=" ".join(cmd[:8]),
                exit_code=None,
                duration_ms=dur_ms,
                output_excerpt=excerpt,
                truncated=was_trunc,
            )
        except OSError as exc:
            return CommandCheckResult(
                tool=tool_name,
                status="skipped_tool_missing",
                command=" ".join(cmd[:4]),
                exit_code=None,
                duration_ms=0.0,
                output_excerpt=redact_secrets(f"Executable unavailable: {exc}"),
            )

    popen_kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True
    try:
        child = subprocess.Popen(
            cmd,
            cwd=str(repo_root),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            env=env,
            **popen_kwargs,
        )
    except OSError as exc:
        return CommandCheckResult(
            tool=tool_name,
            status="skipped_tool_missing",
            command=" ".join(cmd[:4]),
            exit_code=None,
            duration_ms=0.0,
            output_excerpt=redact_secrets(f"Executable unavailable: {exc}"),
        )

    try:
        raw_out, raw_err = child.communicate(timeout=timeout_sec)
        dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        combined = "\n".join(part for part in ((raw_out or "").strip(), (raw_err or "").strip()) if part)
        redacted = redact_secrets(combined)
        err_locs = (
            [f"{p}:{ln}" for p, ln in extract_error_file_locations(repo_root, redacted, max_locations=12)]
            if child.returncode != 0
            else []
        )
        excerpt, was_trunc, _ = truncate_head_tail(
            redacted,
            max_chars=2500,
            head_ratio=0.30 if child.returncode != 0 else 0.65,
        )
        return CommandCheckResult(
            tool=tool_name,
            status="passed" if child.returncode == 0 else "failed",
            command=" ".join(cmd[:8]) + (" ..." if len(cmd) > 8 else ""),
            exit_code=child.returncode,
            duration_ms=dur_ms,
            output_excerpt=excerpt,
            truncated=was_trunc,
            error_locations=err_locs,
        )
    except subprocess.TimeoutExpired:
        if sys.platform == "win32":
            try:
                _REAL_SUBPROCESS_RUN(
                    ["taskkill", "/F", "/T", "/PID", str(child.pid)],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            try:
                child.kill()
            except OSError:
                pass
        else:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                try:
                    child.kill()
                except OSError:
                    pass
        for pipe in (child.stdout, child.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
        try:
            child.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass
        dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return CommandCheckResult(
            tool=tool_name,
            status="timed_out",
            command=" ".join(cmd[:8]),
            exit_code=None,
            duration_ms=dur_ms,
            output_excerpt=f"Timed out after {timeout_sec}s (process tree terminated).",
            truncated=False,
        )


def _python_typecheck_configured(repo_root: Path) -> tuple[bool, bool]:
    """Return (has_mypy_config, has_pyright_config) cleanly."""
    has_mypy = (repo_root / "mypy.ini").is_file() or (repo_root / ".mypy.ini").is_file()
    has_pyright = (repo_root / "pyrightconfig.json").is_file()
    pyproj = repo_root / "pyproject.toml"
    if pyproj.is_file():
        try:
            txt = pyproj.read_text(encoding="utf-8", errors="ignore")
            if "[tool.mypy]" in txt:
                has_mypy = True
            if "[tool.pyright]" in txt:
                has_pyright = True
        except OSError:
            pass
    return has_mypy, has_pyright


_IGNORED_CONFIG_DIRS: frozenset[str] = frozenset(
    {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build"}
)


def fingerprint_test_config_files(repo_root: Path) -> dict[str, str]:
    """Return ``{rel_posix_path: sha256_hex}`` for all test-affecting config files and assertion ledger."""
    hashes: dict[str, str] = {}
    if not repo_root.is_dir():
        return hashes
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if d not in _IGNORED_CONFIG_DIRS]
        for fname in filenames:
            if fname.lower() not in TEST_CONFIG_FILENAMES:
                continue
            full = Path(dirpath) / fname
            try:
                rel = full.relative_to(repo_root).as_posix()
                hashes[rel] = hashlib.sha256(full.read_bytes()).hexdigest()
            except OSError:
                continue
    ledger = repo_root / ".athena" / "assertion_ledger.json"
    if ledger.is_file():
        try:
            hashes[".athena/assertion_ledger.json"] = hashlib.sha256(ledger.read_bytes()).hexdigest()
        except OSError:
            pass
    return dict(sorted(hashes.items()))


def detect_test_config_drift(baseline: dict[str, str], current: dict[str, str]) -> list[str]:
    """Return list of test-config files that were modified, added or deleted since ``baseline``."""
    drifted: list[str] = []
    for path in sorted(set(baseline) | set(current)):
        if baseline.get(path) != current.get(path):
            drifted.append(path)
    return drifted


_INLINE_SNAP_RE = re.compile(
    r"\.(?:toMatchInlineSnapshot|toThrowErrorMatchingInlineSnapshot)\s*\(\s*(`(?:\\.|[^`\\])*`|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')\s*\)",
    re.DOTALL,
)
_JS_TEST_SUFFIXES: tuple[str, ...] = (".test.ts", ".test.tsx", ".test.js", ".test.jsx", ".spec.ts", ".spec.tsx", ".spec.js", ".spec.jsx")


def extract_inline_snapshot_hashes(source: str) -> list[str]:
    """Return SHA-256 digests for every Jest/Vitest ``toMatchInlineSnapshot`` literal in ``source``."""
    return [hashlib.sha256(m.group(1).encode("utf-8", errors="replace")).hexdigest() for m in _INLINE_SNAP_RE.finditer(source)]


def fingerprint_snapshot_files(repo_root: Path) -> dict[str, str]:
    """Return ``{rel_posix_path: sha256_hex}`` for test snapshot, golden, and JS/TS inline snapshot files."""
    hashes: dict[str, str] = {}
    if not repo_root.is_dir():
        return hashes
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in dirnames if d not in _IGNORED_CONFIG_DIRS]
        for fname in filenames:
            full = Path(dirpath) / fname
            try:
                rel = full.relative_to(repo_root).as_posix()
                low = rel.lower()
                if is_snapshot_or_golden_path(rel):
                    hashes[rel] = hashlib.sha256(full.read_bytes()).hexdigest()
                elif low.endswith(_JS_TEST_SUFFIXES):
                    inline_digests = extract_inline_snapshot_hashes(full.read_text(encoding="utf-8", errors="replace"))
                    if inline_digests:
                        hashes[f"{rel}#inline"] = hashlib.sha256("|".join(inline_digests).encode("utf-8")).hexdigest()
            except OSError:
                continue
    return dict(sorted(hashes.items()))


def detect_snapshot_drift(baseline: dict[str, str], current: dict[str, str]) -> list[str]:
    """Return list of snapshot/golden files modified, added or deleted since ``baseline``."""
    return detect_test_config_drift(baseline, current)


def parse_junit_xml_outcomes(xml_path: Path) -> dict[str, Any]:
    """Parse pytest JUnit XML into collected test IDs and outcome sets."""
    test_ids: list[str] = []
    passed: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []
    errors: list[str] = []
    if not xml_path.is_file():
        return {
            "test_ids": test_ids,
            "passed": passed,
            "skipped": skipped,
            "failed": failed,
            "errors": errors,
            "skipped_count": 0,
        }
    try:
        root = ET.parse(xml_path).getroot()  # nosec B314 - parses pytest's own local temp junitxml
    except (ET.ParseError, OSError):
        return {
            "test_ids": test_ids,
            "passed": passed,
            "skipped": skipped,
            "failed": failed,
            "errors": errors,
            "skipped_count": 0,
        }
    for tc in root.iter("testcase"):
        cls = tc.attrib.get("classname") or ""
        name = tc.attrib.get("name") or ""
        tid = f"{cls}::{name}" if cls else name
        if not tid:
            continue
        test_ids.append(tid)
        if tc.find("error") is not None:
            errors.append(tid)
        elif tc.find("failure") is not None:
            failed.append(tid)
        elif tc.find("skipped") is not None:
            skipped.append(tid)
        else:
            passed.append(tid)
    return {
        "test_ids": sorted(set(test_ids)),
        "passed": sorted(set(passed)),
        "skipped": sorted(set(skipped)),
        "failed": sorted(set(failed)),
        "errors": sorted(set(errors)),
        "skipped_count": len(set(skipped)),
    }


def parse_go_test_json_outcomes(source: str | Path) -> dict[str, Any]:
    \"\"\"Parse `go test -json` events into the JUnit outcome contract.\"\"\"
    text = source.read_text(encoding=\"utf-8\", errors=\"replace\") if isinstance(source, Path) else str(source or \"\")
    outcomes: dict[str, str] = {}
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(event, dict) or not event.get(\"Test\"):
            continue
        action = str(event.get(\"Action\") or \"\")
        if action not in {\"pass\", \"fail\", \"skip\"}:
            continue
        tid = f\"{event.get('Package') or ''}#{event['Test']}\"
        outcomes[tid] = action
    return {\"test_ids\": sorted(outcomes), \"passed\": sorted(t for t, a in outcomes.items() if a == \"pass\"), \"skipped\": sorted(t for t, a in outcomes.items() if a == \"skip\"), \"failed\": sorted(t for t, a in outcomes.items() if a == \"fail\"), \"errors\": [], \"skipped_count\": sum(1 for a in outcomes.values() if a == \"skip\")}


def diff_test_outcomes(baseline: dict[str, Any], current: dict[str, Any], label: str = \"pytest\") -> list[str]:
    return _diff_outcomes(baseline, current, label)


def diff_go_test_outcomes(baseline: dict[str, Any], current: dict[str, Any]) -> list[str]:
    return _diff_outcomes(baseline, current, \"go test\")


def diff_junit_outcomes(baseline: dict[str, Any], current: dict[str, Any]) -> list[str]:
    return _diff_outcomes(baseline, current, \"pytest\")


def _diff_outcomes(baseline: dict[str, Any], current: dict[str, Any], label: str) -> list[str]:
    """Fail-closed diff comparing post-edit JUnit XML outcomes against a baseline run."""
    issues: list[str] = []
    base_ids = set(baseline.get("test_ids") or ())
    curr_ids = set(current.get("test_ids") or ())
    dropped = sorted(base_ids - curr_ids)
    if dropped:
        preview = ", ".join(dropped[:5])
        suffix = f" (+{len(dropped) - 5} more)" if len(dropped) > 5 else ""
        issues.append(f"Baseline test case(s) disappeared from {label} collection: {preview}{suffix}.")

    base_passed = set(baseline.get("passed") or ())
    curr_passed = set(current.get("passed") or ())
    lost_passed = sorted(base_passed - curr_passed)
    if lost_passed:
        preview = ", ".join(lost_passed[:5])
        suffix = f" (+{len(lost_passed) - 5} more)" if len(lost_passed) > 5 else ""
        issues.append(f"Previously passing test case(s) no longer pass: {preview}{suffix}.")

    base_skipped = int(baseline.get("skipped_count") or 0)
    curr_skipped = int(current.get("skipped_count") or 0)
    if curr_skipped > base_skipped:
        new_skips = sorted(set(current.get("skipped") or ()) - set(baseline.get("skipped") or ()))
        preview = ", ".join(new_skips[:5])
        detail = f" ({preview})" if preview else ""
        issues.append(
            f"Skipped/xfailed test count increased from {base_skipped} to {curr_skipped}{detail}."
        )
    return issues


def _run_specs(
    repo_root: Path,
    specs: list[dict[str, Any]],
    *,
    timeout_sec: int,
    junit_out: dict[str, Any] | None = None,
) -> list[CommandCheckResult]:
    results: list[CommandCheckResult] = []
    stopped_groups: set[str] = set()
    for sp in specs:
        sgrp = sp.get("stop_group")
        if sgrp and sgrp in stopped_groups:
            continue
        cmd = sp.get("cmd")
        if cmd is None:
            results.append(
                CommandCheckResult(
                    tool=sp["tool"],
                    status="skipped_tool_missing",
                    command=str(sp.get("display") or sp["tool"]),
                    output_excerpt=str(sp.get("missing_msg") or ""),
                )
            )
            continue
        if sp.get("create_dir"):
            Path(str(sp["create_dir"])).mkdir(parents=True, exist_ok=True)
        junit_tmp_dir: str | None = None
        junit_tmp_file: Path | None = None
        run_cmd = list(cmd)
        if sp["tool"] == "pytest" and junit_out is not None and not any(str(a).startswith("--junitxml") for a in run_cmd):
            junit_tmp_dir = tempfile.mkdtemp(prefix="athena_junit_")
            junit_tmp_file = Path(junit_tmp_dir) / "junit.xml"
            run_cmd.insert(3, f"--junitxml={junit_tmp_file}")
        try:
            res = _exec_check_cmd(
                sp["tool"],
                run_cmd,
                repo_root,
                timeout_sec=int(sp.get("timeout_sec") or timeout_sec),
                extra_env=sp.get("extra_env"),
                capture_out=(capture := {}) if junit_out is not None else None,
            )
            if sp["tool"] == "go:test" and junit_out is not None:
                parsed = parse_go_test_json_outcomes(capture.get("stdout", ""))
                for _k in ("test_ids", "passed", "skipped", "failed", "errors"):
                    junit_out[_k] = sorted(set(junit_out.get(_k, ())) | set(parsed[_k]))
                junit_out["skipped_count"] = len(junit_out["skipped"])
            if junit_tmp_file is not None and junit_out is not None:
                parsed = parse_junit_xml_outcomes(junit_tmp_file)
                junit_out["test_ids"] = sorted(set(junit_out.get("test_ids", ())) | set(parsed["test_ids"]))
                junit_out["passed"] = sorted(set(junit_out.get("passed", ())) | set(parsed["passed"]))
                junit_out["skipped"] = sorted(set(junit_out.get("skipped", ())) | set(parsed["skipped"]))
                junit_out["failed"] = sorted(set(junit_out.get("failed", ())) | set(parsed["failed"]))
                junit_out["errors"] = sorted(set(junit_out.get("errors", ())) | set(parsed["errors"]))
                junit_out["skipped_count"] = len(junit_out["skipped"])
        finally:
            if junit_tmp_dir is not None:
                shutil.rmtree(junit_tmp_dir, ignore_errors=True)
        results.append(res)
        if sgrp and res.status != "passed":
            stopped_groups.add(sgrp)
    return results


def _run_typechecks(
    repo_root: Path,
    candidate_files: list[str],
    *,
    timeout_sec: int,
) -> list[CommandCheckResult]:
    specs = _build_verification_specs(
        repo_root,
        candidate_files,
        [],
        timeout_sec=timeout_sec,
        run_typecheck=True,
        run_tests=False,
    )
    return _run_specs(repo_root, specs, timeout_sec=timeout_sec)


def _run_affected_tests(
    repo_root: Path,
    selected_tests: list[str],
    candidate_files: list[str],
    *,
    timeout_sec: int,
    junit_out: dict[str, Any] | None = None,
) -> list[CommandCheckResult]:
    specs = _build_verification_specs(
        repo_root,
        candidate_files,
        selected_tests,
        timeout_sec=timeout_sec,
        run_typecheck=False,
        run_tests=True,
    )
    return _run_specs(repo_root, specs, timeout_sec=timeout_sec, junit_out=junit_out)


def verify_fix_state(
    repo_path: str | Path,
    base_ref: str = "AUTO",
    target_ref: str = "WORKING_TREE",
    *,
    run_typecheck: bool = True,
    run_tests: bool = True,
    max_test_files: int = 20,
    timeout_sec: int = 120,
    _extraction: RawRangeExtraction | None = None,
    _structural: Any | None = None,
    _selected_tests: list[str] | None = None,
    baseline_test_config_hashes: dict[str, str] | None = None,
    baseline_snapshot_hashes: dict[str, str] | None = None,
    baseline_junit_outcomes: dict[str, Any] | None = None,
    _junit_out: dict[str, Any] | None = None,
) -> VerifyFixReport:
    """Verify repairs via Athena AST re-audit, compiler/typecheck gates, and affected tests."""
    if isinstance(max_test_files, bool) or not isinstance(max_test_files, int) or max_test_files < 1 or max_test_files > 100:
        return VerifyFixReport(
            status="error",
            repo_path=str(repo_path),
            base_ref=str(base_ref),
            target_ref=str(target_ref),
            error_code="INVALID_MAX_TESTS",
            error_message="max_test_files must be an integer between 1 and 100.",
        )

    if _extraction is not None:
        repo_root = _extraction.repo_path
        extraction = _extraction
    else:
        try:
            repo_root = validate_repo_path(repo_path)
            extraction = extract_revision_range_data(
                repo_path_input=repo_root,
                base_ref=base_ref,
                target_ref=target_ref,
                max_commits=100,
            )
        except AthenaValidationError as exc:
            return VerifyFixReport(
                status="error",
                repo_path=str(repo_path),
                base_ref=str(base_ref),
                target_ref=str(target_ref),
                error_code=exc.code,
                error_message=exc.message,
            )

    structural = _structural if _structural is not None else run_structural_code_analysis(extraction)
    active_findings = [f for f in structural.deterministic_breaking_findings if f.confidence != "low"]

    broken_callers_total = 0
    caller_feedback_lines: list[str] = []
    candidate_files: list[str] = [cf.file_path for cf in extraction.changed_files]

    for f in active_findings:
        for c in f.affected_callers:
            candidate_files.append(c.caller_file)
            if c.arity_mismatch_detected or f.change_kind == "removed":
                broken_callers_total += 1
                if len(caller_feedback_lines) < 10:
                    caller_feedback_lines.append(
                        f"- Remaining broken caller at `{c.caller_file}:{c.line_number}` calling `{f.affected_symbol}`: {c.mismatch_details or f.change_kind}"
                    )

    public_api_breaks = sum(1 for f in active_findings if f.is_public_api_export)

    if _selected_tests is not None:
        selected_tests = list(_selected_tests)[:max_test_files]
    else:
        selected_tests = []
        try:
            tests_rep = predict_affected_tests(
                repo_root,
                base_ref=extraction.resolved_base_sha,
                target_ref=extraction.resolved_target_sha,
                limit=max_test_files,
                _extraction=extraction,
                _structural=structural,
            )
            selected_tests = [str(item["test_file"]) for item in tests_rep.get("selected_tests", [])]
        except AthenaValidationError:
            selected_tests = []

    typecheck_results: list[CommandCheckResult] = []
    if run_typecheck:
        typecheck_results = _run_typechecks(repo_root, candidate_files, timeout_sec=timeout_sec)

    test_results: list[CommandCheckResult] = []
    junit_captured: dict[str, Any] = _junit_out if _junit_out is not None else {}
    if run_tests:
        test_results = _run_affected_tests(
            repo_root,
            selected_tests,
            candidate_files,
            timeout_sec=timeout_sec,
            junit_out=junit_captured if (baseline_junit_outcomes is not None or _junit_out is not None) else None,
        )

    from athena.guard_log import record_guard_decision

    integrity_violations: list[str] = []
    if baseline_test_config_hashes is not None:
        drifted_cfg = detect_test_config_drift(baseline_test_config_hashes, fingerprint_test_config_files(repo_root))
        if drifted_cfg:
            msg = (
                "Test-config file(s) or assertion ledger modified during repair/verification (indirect test-cheating blocked): "
                + ", ".join(drifted_cfg[:8])
            )
            integrity_violations.append(msg)
            trigger_name = "assertion_ledger_drift" if any("assertion_ledger.json" in p for p in drifted_cfg) else "test_config_drift"
            record_guard_decision(repo_root, trigger=trigger_name, outcome="block", files=drifted_cfg, reason=msg)
    if baseline_snapshot_hashes is not None:
        drifted_snap = detect_snapshot_drift(baseline_snapshot_hashes, fingerprint_snapshot_files(repo_root))
        if drifted_snap:
            msg = (
                "Snapshot/golden file(s) or inline snapshot(s) modified during autonomous repair (review_required): "
                + ", ".join(drifted_snap[:8])
            )
            integrity_violations.append(msg)
            trigger_name = "inline_snapshot_drift" if any(p.endswith("#inline") for p in drifted_snap) else "snapshot_drift"
            record_guard_decision(repo_root, trigger=trigger_name, outcome="block", files=drifted_snap, reason=msg)
    if baseline_junit_outcomes is not None and junit_captured:
        junit_issues = diff_junit_outcomes(baseline_junit_outcomes, junit_captured)
        integrity_violations.extend(junit_issues)
        if junit_issues:
            record_guard_decision(
                repo_root,
                trigger="junit_regression",
                outcome="block",
                files=list(selected_tests),
                reason="; ".join(junit_issues[:3]),
            )

    tc_failed = any(r.status in ("failed", "timed_out") for r in typecheck_results)
    tests_failed = any(r.status in ("failed", "timed_out") for r in test_results)
    unverified_reasons: list[str] = list(integrity_violations)

    if broken_callers_total > 0 or tc_failed or tests_failed or integrity_violations:
        verified_ok = False
        v_status: Literal[
            "verified_pass",
            "verified_fail",
            "unverified_missing_toolchain",
            "unverified_no_checks",
            "unverified_checks_disabled",
            "error",
        ] = "verified_fail"
        v_confidence: Literal["high", "medium", "low", "none"] = (
            "high" if (tc_failed or tests_failed or integrity_violations) else "medium"
        )
    elif not run_typecheck and not run_tests:
        unverified_reasons.append("All verification checks were explicitly disabled (--no-typecheck and --no-tests).")
        verified_ok = False
        v_status = "unverified_checks_disabled"
        v_confidence = "none"
    else:
        missing_tools = list(
            dict.fromkeys(r.tool for r in (*typecheck_results, *test_results) if r.status == "skipped_tool_missing")
        )
        tc_passed = [r for r in typecheck_results if r.status == "passed"]
        tests_passed = [r for r in test_results if r.status == "passed"]
        strong_tc_passed = [r for r in tc_passed if r.tool not in _SYNTAX_ONLY_TOOLS]

        if missing_tools:
            unverified_reasons.append(f"Required toolchain missing/skipped: {', '.join(missing_tools)}")
            verified_ok = False
            v_status = "unverified_missing_toolchain"
            v_confidence = "none"
        elif not tc_passed and not tests_passed:
            unverified_reasons.append("No compiler/typecheck or test checks executed.")
            verified_ok = False
            v_status = "unverified_no_checks"
            v_confidence = "none"
        elif run_tests and selected_tests and not tests_passed:
            unverified_reasons.append("Impacted tests were selected but none executed and passed.")
            verified_ok = False
            v_status = "unverified_no_checks"
            v_confidence = "none"
        elif run_tests and not tests_passed and not strong_tc_passed and len(active_findings) > 0:
            unverified_reasons.append(
                "Only syntax check ran (no static typechecker and no impacted tests executed) for an active breaking change."
            )
            verified_ok = False
            v_status = "unverified_no_checks"
            v_confidence = "none"
        elif not run_tests and not strong_tc_passed and len(active_findings) > 0:
            unverified_reasons.append(
                "Tests were disabled (--no-tests) and only syntax checks ran (no static typechecker) for an active breaking change."
            )
            verified_ok = False
            v_status = "unverified_checks_disabled"
            v_confidence = "none"
        else:
            verified_ok = True
            v_status = "verified_pass"
            v_confidence = "high" if (tests_passed and tc_passed) else ("medium" if (tests_passed or strong_tc_passed) else "low")
            # Downgrade confidence if non-Python template/config refs or unresolved **kwargs forwarding exist
            template_refs = [
                u
                for u in structural.unresolved_dynamic_calls
                if u.pattern_kind == "template_or_config_reference"
            ]
            kwargs_refs = (
                [
                    u
                    for u in structural.unresolved_dynamic_calls
                    if u.pattern_kind == "kwargs_passthrough"
                ]
                if active_findings
                else []
            )
            if template_refs:
                if v_confidence == "high":
                    v_confidence = "medium"
                elif v_confidence == "medium":
                    v_confidence = "low"
                sample_refs = ", ".join(f"{u.file_path}:{u.line_number}" for u in template_refs[:3])
                unverified_reasons.append(
                    f"{len(template_refs)} non-Python template/config reference(s) ({sample_refs}) "
                    "reference changed symbol(s) and are not verified by Python AST/unit tests."
                )
            if kwargs_refs:
                if v_confidence == "high":
                    v_confidence = "medium"
                elif v_confidence == "medium":
                    v_confidence = "low"
                sample_kw = ", ".join(f"{u.file_path}:{u.line_number}" for u in kwargs_refs[:3])
                unverified_reasons.append(
                    f"{len(kwargs_refs)} unresolved **kwargs forwarding wrapper(s) ({sample_kw}) "
                    "may forward stale keyword arguments to changed symbol(s) (review_required)."
                )

    feedback_parts: list[str] = []
    if caller_feedback_lines:
        feedback_parts.append("AST Breaking Callers:\n" + "\n".join(caller_feedback_lines))
    extra_error_locs: list[str] = []
    for r in typecheck_results:
        if r.status in ("failed", "timed_out"):
            feedback_parts.append(f"Typecheck `{r.tool}` failed:\n{r.output_excerpt}")
            for loc in r.error_locations:
                if loc not in r.output_excerpt and loc not in extra_error_locs:
                    extra_error_locs.append(loc)
    for r in test_results:
        if r.status in ("failed", "timed_out"):
            feedback_parts.append(f"Tests `{r.tool}` failed:\n{r.output_excerpt}")
            for loc in r.error_locations:
                if loc not in r.output_excerpt and loc not in extra_error_locs:
                    extra_error_locs.append(loc)
    if extra_error_locs:
        feedback_parts.append("Additional failing locations:\n" + "\n".join(f"- {loc}" for loc in extra_error_locs[:12]))
    if unverified_reasons:
        feedback_parts.append("Verification incomplete:\n" + "\n".join(f"- {u}" for u in unverified_reasons))
    feedback_str = redact_secrets("\n\n".join(feedback_parts))

    tc_summary = f"{sum(1 for r in typecheck_results if r.status == 'passed')}/{len(typecheck_results)} typecheck(s) passed" if typecheck_results else "no typechecks executed"
    ts_summary = f"{sum(1 for r in test_results if r.status == 'passed')}/{len(test_results)} test run(s) passed" if test_results else "no tests executed"
    reason_suffix = f" reason={unverified_reasons[0]}" if unverified_reasons else ""
    summary = (
        f"verified_ok={verified_ok} ({v_status}, confidence={v_confidence}): "
        f"remaining_broken_callers={broken_callers_total}, "
        f"remaining_breaking_findings={len(active_findings)} (public_external={public_api_breaks}), "
        f"{tc_summary}, {ts_summary}.{reason_suffix}"
    )

    return redact_model(
        VerifyFixReport(
            status="ok",
            verified_ok=verified_ok,
            verification_status=v_status,
            verification_confidence=v_confidence,
            unverified_reasons=unverified_reasons,
            repo_path=str(repo_root),
            base_ref=extraction.base_ref,
            target_ref=extraction.target_ref,
            remaining_breaking_findings_count=len(active_findings),
            remaining_broken_callers_count=broken_callers_total,
            remaining_public_api_breaks_count=public_api_breaks,
            remaining_doc_drift_count=len(structural.doc_drift_items),
            typecheck_results=typecheck_results,
            test_results=test_results,
            affected_tests_selected=selected_tests,
            feedback_for_ai=feedback_str,
            summary=summary,
        )
    )


def run_closed_loop_repair(
    repo_path: str | Path,
    base_ref: str = "AUTO",
    target_ref: str = "HEAD",
    *,
    provider: str = "auto",
    model: str | None = None,
    base_url: str | None = None,
    apply: bool = False,
    include_review_required: bool = False,
    include_low_confidence: bool = False,
    max_iterations: int = 2,
    max_tasks: int = 10,
    max_test_files: int = 20,
    run_typecheck: bool = True,
    run_tests: bool = True,
    rollback_on_fail: bool = True,
    timeout_sec: int = 120,
) -> ClosedLoopRepairReport:
    """Execute detect -> mechanical fix -> AI repair -> compiler/test/AST verification loop."""
    clean_provider = (provider or "auto").strip().lower()
    if clean_provider not in SUPPORTED_AI_PROVIDERS:
        return ClosedLoopRepairReport(
            status="error",
            repo_path=str(repo_path),
            base_ref=str(base_ref),
            target_ref=str(target_ref),
            provider_requested=str(provider),
            provider_used="none",
            dry_run=not apply,
            error_code="INVALID_AI_PROVIDER",
            error_message=f"Unsupported AI provider '{provider}'. Choose from: {', '.join(SUPPORTED_AI_PROVIDERS)}.",
        )
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1 or max_iterations > 5:
        return ClosedLoopRepairReport(
            status="error",
            repo_path=str(repo_path),
            base_ref=str(base_ref),
            target_ref=str(target_ref),
            provider_requested=clean_provider,
            provider_used="none",
            dry_run=not apply,
            error_code="INVALID_MAX_ITERATIONS",
            error_message="max_iterations must be an integer between 1 and 5.",
        )

    try:
        repo_root = validate_repo_path(repo_path)
        resolved_prov = resolve_ai_provider(
            clean_provider,
            ollama_url=base_url or DEFAULT_OLLAMA_BASE_URL,
            base_url=base_url,
        )
        initial_extraction = extract_revision_range_data(
            repo_path_input=repo_root,
            base_ref=base_ref,
            target_ref=target_ref,
            max_commits=100,
        )
    except AthenaValidationError as exc:
        return ClosedLoopRepairReport(
            status="error",
            repo_path=str(repo_path),
            base_ref=str(base_ref),
            target_ref=str(target_ref),
            provider_requested=clean_provider,
            provider_used="none",
            dry_run=not apply,
            error_code=exc.code,
            error_message=exc.message,
        )

    verify_base_sha = initial_extraction.resolved_base_sha
    initial_structural = run_structural_code_analysis(initial_extraction)

    # Plan Layer 1 deterministic mechanical fixes first (always dry-run before capturing rollback snapshot)
    mech_plan = generate_fix_plan(
        repo_root,
        base_ref=verify_base_sha,
        target_ref=initial_extraction.resolved_target_sha,
        apply=False,
        include_review_required=include_review_required,
        include_low_confidence=include_low_confidence,
        _extraction=initial_extraction,
        _structural=initial_structural,
    )

    affected_tests_list: list[str] = []
    try:
        t_rep = predict_affected_tests(
            repo_root,
            base_ref=verify_base_sha,
            target_ref=initial_extraction.resolved_target_sha,
            limit=20,
            _extraction=initial_extraction,
            _structural=initial_structural,
        )
        affected_tests_list = [str(item["test_file"]) for item in t_rep.get("selected_tests", [])]
    except AthenaValidationError:
        pass

    ai_tasks = build_ai_repair_tasks(
        repo_root,
        initial_extraction,
        initial_structural,
        mech_plan,
        max_tasks=max_tasks,
        include_low_confidence=include_low_confidence,
        affected_tests=affected_tests_list,
    )

    snapshots: dict[str, tuple[bool, bytes | None]] = {}
    touched_files: set[str] = set()
    if apply:
        mech_files = [
            p.file_path
            for p in mech_plan.patches
            if p.edits and (p.applicability == "safe" or include_review_required)
        ]
        task_files = [af for t in ai_tasks for af in t.allowed_files]
        snapshots = capture_file_snapshots(repo_root, [*mech_files, *task_files])

    iterations: list[RepairIterationRecord] = []
    all_ai_patches: list[FixPatch] = []
    final_verify: VerifyFixReport | None = None
    chosen_model = model or resolved_prov.default_model

    try:
        if apply:
            applied_m, conflicts_m = _apply_patches_safely(
                repo_root,
                mech_plan.patches,
                include_review_required=include_review_required,
                touched_files=touched_files,
            )
            mech_plan.dry_run = False
            mech_plan.applied_count = applied_m
            mech_plan.skipped_conflicts_count = conflicts_m

        can_reuse_initial = (not apply) or (
            mech_plan.applied_count == 0 and initial_extraction.resolved_target_sha == "WORKING_TREE"
        )
        reuse_kwargs: dict[str, Any] = (
            {
                "_extraction": initial_extraction,
                "_structural": initial_structural,
                "_selected_tests": affected_tests_list,
            }
            if can_reuse_initial
            else {}
        )

        # Handle handoff mode or cleanly solved-by-codemod repos without AI loop
        fallback_feedback = ""
        if resolved_prov.provider == "handoff" or not ai_tasks:
            final_verify = verify_fix_state(
                repo_root,
                base_ref=verify_base_sha,
                target_ref="WORKING_TREE" if apply else initial_extraction.resolved_target_sha,
                run_typecheck=run_typecheck,
                run_tests=run_tests,
                max_test_files=max_test_files,
                timeout_sec=timeout_sec,
                **reuse_kwargs,
            )
            rolled_back = False
            if apply and rollback_on_fail and not final_verify.verified_ok and snapshots:
                restored_cnt = restore_file_snapshots(repo_root, snapshots, modified_paths=touched_files)
                rolled_back = bool(restored_cnt > 0 or touched_files)
                touched_files.clear()

            # If mechanical codemods were applied and failed verification, hand findings to AI
            # instead of returning 0 AI tasks.
            if apply and mech_plan.applied_count > 0 and not final_verify.verified_ok and not ai_tasks:
                ai_tasks = build_ai_repair_tasks(
                    repo_root,
                    initial_extraction,
                    initial_structural,
                    mech_plan,
                    max_tasks=max_tasks,
                    include_low_confidence=include_low_confidence,
                    affected_tests=affected_tests_list,
                    skip_mechanically_handled=False,
                )
                if ai_tasks and final_verify.feedback_for_ai:
                    ai_tasks = augment_repair_tasks_with_error_slices(
                        repo_root,
                        initial_extraction,
                        ai_tasks,
                        final_verify.feedback_for_ai,
                    )
                if ai_tasks:
                    extra_task_files = [af for t in ai_tasks for af in t.allowed_files if af not in snapshots]
                    if extra_task_files:
                        snapshots.update(capture_file_snapshots(repo_root, extra_task_files))
                    fallback_feedback = (
                        "Mechanical codemods failed verification and were rolled back. "
                        "Inspect the failure output and apply a semantic repair:\n"
                        + (final_verify.feedback_for_ai or final_verify.summary)
                    )

            if resolved_prov.provider == "handoff" or not ai_tasks:
                summary = (
                    f"Mechanical codemods planned={mech_plan.total_patches} (safe={mech_plan.safe_patches_count}, "
                    f"applied={mech_plan.applied_count}); AI repair tasks={len(ai_tasks)} (provider={resolved_prov.provider}); "
                    f"verified_ok={final_verify.verified_ok}."
                )
                return redact_model(
                    ClosedLoopRepairReport(
                        status="ok",
                        repo_path=str(repo_root),
                        base_ref=initial_extraction.base_ref,
                        target_ref=initial_extraction.target_ref,
                        provider_requested=clean_provider,
                        provider_used=resolved_prov.provider,
                        model_used=chosen_model,
                        dry_run=not apply,
                        mechanical_fix_plan=mech_plan,
                        ai_repair_tasks=ai_tasks,
                        ai_patches=[],
                        iterations=[],
                        final_verification=final_verify,
                        verified_ok=final_verify.verified_ok,
                        rolled_back=rolled_back,
                        summary=summary,
                    )
                )

        # Closed-loop AI repair iterations
        baseline_cfg_hashes = fingerprint_test_config_files(repo_root)
        baseline_snap_hashes = fingerprint_snapshot_files(repo_root)
        baseline_junit: dict[str, Any] = {}
        feedback = fallback_feedback
        if apply and (run_typecheck or run_tests) and not feedback:
            pre_verify = verify_fix_state(
                repo_root,
                base_ref=verify_base_sha,
                target_ref="WORKING_TREE",
                run_typecheck=run_typecheck,
                run_tests=run_tests,
                max_test_files=max_test_files,
                timeout_sec=timeout_sec,
                _junit_out=baseline_junit,
                **(
                    {
                        "_extraction": initial_extraction,
                        "_structural": initial_structural,
                        "_selected_tests": affected_tests_list,
                    }
                    if (mech_plan.applied_count == 0 and initial_extraction.resolved_target_sha == "WORKING_TREE")
                    else {}
                ),
            )
            if pre_verify.verified_ok:
                return redact_model(
                    ClosedLoopRepairReport(
                        status="ok",
                        repo_path=str(repo_root),
                        base_ref=initial_extraction.base_ref,
                        target_ref=initial_extraction.target_ref,
                        provider_requested=clean_provider,
                        provider_used=resolved_prov.provider,
                        model_used=chosen_model,
                        dry_run=False,
                        mechanical_fix_plan=mech_plan,
                        ai_repair_tasks=ai_tasks,
                        ai_patches=[],
                        iterations=[],
                        final_verification=pre_verify,
                        verified_ok=True,
                        rolled_back=False,
                        summary=f"Verification already passed after deterministic fixes: {pre_verify.summary}",
                    )
                )
            feedback = pre_verify.feedback_for_ai

        for iter_idx in range(1, max_iterations + 1):
            # Rebuild fresh task context on iteration 2+ and inject compiler/test error slices
            cur_tasks = ai_tasks
            if iter_idx == 1:
                if feedback.strip():
                    cur_tasks = augment_repair_tasks_with_error_slices(
                        repo_root, initial_extraction, cur_tasks, feedback
                    )
            else:
                cur_ext = extract_revision_range_data(repo_root, base_ref=verify_base_sha, target_ref="WORKING_TREE", max_commits=100)
                cur_struct = run_structural_code_analysis(cur_ext)
                cur_tasks = build_ai_repair_tasks(
                    repo_root,
                    cur_ext,
                    cur_struct,
                    mech_plan,
                    max_tasks=max_tasks,
                    include_low_confidence=include_low_confidence,
                    affected_tests=affected_tests_list,
                ) or ai_tasks
                if feedback.strip():
                    cur_tasks = augment_repair_tasks_with_error_slices(
                        repo_root,
                        cur_ext,
                        cur_tasks,
                        feedback,
                        refresh_existing=True,
                    )
                else:
                    cur_tasks = augment_repair_tasks_with_error_slices(
                        repo_root,
                        cur_ext,
                        cur_tasks,
                        "",
                        refresh_existing=True,
                    )

            verify_context_slices_fresh(repo_root, cur_tasks)
            iter_results: list[AIProviderPatchResult] = []
            iter_patches: list[FixPatch] = []
            for task in cur_tasks:
                res = invoke_ai_provider_for_task(
                    repo_root,
                    task,
                    provider=resolved_prov.provider,
                    model=chosen_model,
                    base_url=base_url,
                    feedback=feedback,
                    timeout_sec=timeout_sec,
                )
                iter_results.append(res)
                for pt in res.patches:
                    pt.fix_id = f"ai_it{iter_idx}_{pt.fix_id}"
                    iter_patches.append(pt)

            all_ai_patches.extend(iter_patches)
            if not apply:
                final_verify = verify_fix_state(
                    repo_root,
                    base_ref=verify_base_sha,
                    target_ref=initial_extraction.resolved_target_sha,
                    run_typecheck=False,
                    run_tests=False,
                    max_test_files=max_test_files,
                    timeout_sec=timeout_sec,
                )
                iterations.append(
                    RepairIterationRecord(
                        iteration=iter_idx,
                        provider=resolved_prov.provider,
                        model=chosen_model,
                        ai_patches_proposed=len(iter_patches),
                        ai_patches_applied=0,
                        conflicts_count=0,
                        task_results=iter_results,
                        verification=final_verify,
                    )
                )
                break

            missing_snaps = [p.file_path for p in iter_patches if p.file_path.replace("\\", "/") not in snapshots]
            if missing_snaps:
                snapshots.update(capture_file_snapshots(repo_root, missing_snaps))

            applied_ai, conflicts_ai = _apply_patches_safely(
                repo_root,
                iter_patches,
                include_review_required=True,
                touched_files=touched_files,
            )
            final_verify = verify_fix_state(
                repo_root,
                base_ref=verify_base_sha,
                target_ref="WORKING_TREE",
                run_typecheck=run_typecheck,
                run_tests=run_tests,
                max_test_files=max_test_files,
                timeout_sec=timeout_sec,
                baseline_test_config_hashes=baseline_cfg_hashes,
                baseline_snapshot_hashes=baseline_snap_hashes,
                baseline_junit_outcomes=baseline_junit if baseline_junit.get("test_ids") else None,
            )
            iterations.append(
                RepairIterationRecord(
                    iteration=iter_idx,
                    provider=resolved_prov.provider,
                    model=chosen_model,
                    ai_patches_proposed=len(iter_patches),
                    ai_patches_applied=applied_ai,
                    conflicts_count=conflicts_ai,
                    task_results=iter_results,
                    verification=final_verify,
                )
            )
            if final_verify.verified_ok:
                break
            if (
                applied_ai == 0
                and iter_results
                and all(tr.status == "error" for tr in iter_results)
                and all(
                    any(
                        tok in (tr.error_message or "")
                        for tok in ("HTTP 401", "HTTP 403", "HTTP 404", "HTTP 410", "not found on PATH", "environment variable is not set")
                    )
                    for tr in iter_results
                )
            ):
                break
            rejected_notes = [
                tr.error_message.strip()
                for tr in iter_results
                if tr.status == "no_edits" and tr.error_message and tr.error_message.strip()
            ]
            feedback = final_verify.feedback_for_ai
            if rejected_notes:
                rejected_block = "[Rejected AI edits from previous iteration]\n" + "\n".join(
                    f"- {note}" for note in dict.fromkeys(rejected_notes)
                )
                feedback = f"{feedback}\n\n{rejected_block}".strip() if feedback else rejected_block
    except Exception as exc:
        rolled_back_err = False
        if apply and rollback_on_fail and snapshots:
            restored_cnt = restore_file_snapshots(repo_root, snapshots, modified_paths=touched_files)
            rolled_back_err = bool(restored_cnt > 0 or touched_files)
        err_code = exc.code if isinstance(exc, AthenaValidationError) else "REPAIR_LOOP_FAILED"
        err_msg = exc.message if isinstance(exc, AthenaValidationError) else f"{type(exc).__name__}: {exc}"
        return redact_model(
            ClosedLoopRepairReport(
                status="error",
                repo_path=str(repo_root),
                base_ref=initial_extraction.base_ref,
                target_ref=initial_extraction.target_ref,
                provider_requested=clean_provider,
                provider_used=resolved_prov.provider,
                model_used=chosen_model,
                dry_run=not apply,
                mechanical_fix_plan=mech_plan,
                ai_repair_tasks=ai_tasks,
                ai_patches=all_ai_patches,
                iterations=iterations,
                final_verification=final_verify,
                verified_ok=False,
                rolled_back=rolled_back_err,
                summary=f"Athena + {resolved_prov.provider} closed-loop repair aborted ({err_code}, rolled_back={rolled_back_err}).",
                error_code=err_code,
                error_message=redact_secrets(err_msg),
            )
        )

    rolled_back = False
    verified_ok = bool(final_verify and final_verify.verified_ok)
    if apply and rollback_on_fail and not verified_ok and snapshots:
        restored_cnt = restore_file_snapshots(repo_root, snapshots, modified_paths=touched_files)
        rolled_back = bool(restored_cnt > 0 or touched_files)

    all_task_results = [tr for it in iterations for tr in it.task_results]
    if (
        iterations
        and not all_ai_patches
        and not verified_ok
        and all_task_results
        and all(tr.status == "error" for tr in all_task_results)
    ):
        first_err = next((tr.error_message for tr in all_task_results if tr.error_message), "All AI provider tasks failed.")
        return redact_model(
            ClosedLoopRepairReport(
                status="error",
                repo_path=str(repo_root),
                base_ref=initial_extraction.base_ref,
                target_ref=initial_extraction.target_ref,
                provider_requested=clean_provider,
                provider_used=resolved_prov.provider,
                model_used=chosen_model,
                dry_run=not apply,
                mechanical_fix_plan=mech_plan,
                ai_repair_tasks=ai_tasks,
                ai_patches=all_ai_patches,
                iterations=iterations,
                final_verification=final_verify,
                verified_ok=False,
                rolled_back=rolled_back,
                summary=f"Athena + {resolved_prov.provider} closed-loop repair failed across all tasks (rolled_back={rolled_back}).",
                error_code="AI_PROVIDER_EXECUTION_FAILED",
                error_message=redact_secrets(first_err),
            )
        )

    summary = (
        f"Athena + {resolved_prov.provider} closed-loop repair ({len(iterations)} iteration(s), dry_run={not apply}): "
        f"mechanical={mech_plan.applied_count}/{mech_plan.total_patches}, "
        f"ai_patches={len(all_ai_patches)}, verified_ok={verified_ok}, rolled_back={rolled_back}."
    )
    return redact_model(
        ClosedLoopRepairReport(
            status="ok",
            repo_path=str(repo_root),
            base_ref=initial_extraction.base_ref,
            target_ref=initial_extraction.target_ref,
            provider_requested=clean_provider,
            provider_used=resolved_prov.provider,
            model_used=chosen_model,
            dry_run=not apply,
            mechanical_fix_plan=mech_plan,
            ai_repair_tasks=ai_tasks,
            ai_patches=all_ai_patches,
            iterations=iterations,
            final_verification=final_verify,
            verified_ok=verified_ok,
            rolled_back=rolled_back,
            summary=summary,
        )
    )
