"""Predictive Test Selection from AST Blast Radius & Code Graph (`athena affected-tests`).

Implements Mateusz Wróbel's suggestion: maps modified/broken symbols and affected
downstream callers directly to the pytest, Playwright, or unit test files that exercise them.
"""

from __future__ import annotations

import configparser
import fnmatch
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from athena.evidence_store import paginate_items
from athena.git_inspector import MAX_SOURCE_BLOB_BYTES, RawRangeExtraction, extract_revision_range_data
from athena.graph_store import _collect_tracked_source_files, _is_test_or_utility_path
from athena.security import validate_repo_path
from athena.treesitter_parser import get_language_family

_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_E2E_MARKERS = (".spec.ts", ".spec.js", ".e2e.ts", ".e2e.js", "playwright")
_DEF_SYM_RE = re.compile(
    r"(?:def|async\s+def|class|function|export\s+(?:async\s+)?function|func|fn|pub\s+fn|struct|interface|trait|enum)\s+([A-Za-z_][A-Za-z0-9_]*)"
)

_GENERIC_STOPWORDS: frozenset[str] = frozenset(
    {
        "abstract",
        "args",
        "assert",
        "async",
        "await",
        "base",
        "bool",
        "boolean",
        "break",
        "build",
        "byte",
        "bytes",
        "call",
        "case",
        "catch",
        "check",
        "class",
        "client",
        "clone",
        "close",
        "common",
        "config",
        "const",
        "context",
        "continue",
        "copy",
        "core",
        "count",
        "crate",
        "create",
        "data",
        "default",
        "delete",
        "describe",
        "dict",
        "elif",
        "else",
        "enum",
        "error",
        "errors",
        "except",
        "expect",
        "export",
        "extends",
        "false",
        "field",
        "fields",
        "file",
        "files",
        "final",
        "finally",
        "fixture",
        "float",
        "format",
        "from",
        "func",
        "function",
        "future",
        "helper",
        "helpers",
        "impl",
        "implements",
        "import",
        "index",
        "info",
        "init",
        "interface",
        "internal",
        "item",
        "items",
        "kwargs",
        "length",
        "line",
        "lines",
        "list",
        "load",
        "main",
        "match",
        "meta",
        "mock",
        "model",
        "models",
        "module",
        "name",
        "names",
        "namespace",
        "none",
        "null",
        "number",
        "object",
        "open",
        "option",
        "options",
        "override",
        "package",
        "param",
        "params",
        "parse",
        "patch",
        "path",
        "paths",
        "private",
        "protected",
        "public",
        "pytest",
        "raise",
        "read",
        "readonly",
        "recv",
        "remove",
        "render",
        "request",
        "requests",
        "response",
        "responses",
        "result",
        "results",
        "return",
        "save",
        "self",
        "send",
        "server",
        "setup",
        "shared",
        "size",
        "spec",
        "start",
        "static",
        "stop",
        "string",
        "struct",
        "super",
        "switch",
        "sync",
        "teardown",
        "test",
        "tests",
        "this",
        "throw",
        "trait",
        "true",
        "tuple",
        "type",
        "types",
        "typing",
        "undefined",
        "unittest",
        "update",
        "using",
        "util",
        "utils",
        "value",
        "values",
        "verify",
        "virtual",
        "void",
        "while",
        "with",
        "write",
        "yield",
    }
)

_GENERIC_STEMS: frozenset[str] = frozenset(
    {
        "__init__",
        "init",
        "mod",
        "lib",
        "index",
        "base",
        "main",
        "utils",
        "util",
        "helpers",
        "helper",
        "common",
        "shared",
        "types",
        "models",
        "interface",
        "client",
        "server",
        "core",
        "conftest",
    }
)

_GENERIC_DIR_PARTS: frozenset[str] = frozenset(
    {
        "src",
        "lib",
        "pkg",
        "internal",
        "_internal",
        "packages",
        "python",
        "dotnet",
        "tests",
        "test",
        "unit",
        "unittests",
        "resources",
        "connectors",
        "common",
    }
)


_TEST_CODE_EXTS: tuple[str, ...] = (
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".cs",
    ".java",
    ".kt",
    ".kts",
    ".scala",
    ".swift",
    ".php",
    ".rb",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
)
_FIXTURE_DIR_PARTS = frozenset(
    {
        "assets",
        "fixtures",
        "fixture",
        "testdata",
        "snapshots",
        "__snapshots__",
        "mocks",
        "stubs",
        "examples",
        "samples",
        "vendor",
        "node_modules",
    }
)
_EXPLICIT_TEST_BASENAME_RE = re.compile(
    r"(?:^(?:test_|spec_)|"
    r"(?:_test|\.test|\.spec|\.e2e|_spec|_unittest|test|tests|suite|suites)\."
    r"[a-z0-9]+$)",
    re.IGNORECASE,
)


def _parse_pytest_list_value(raw: str) -> list[str]:
    cleaned = raw.replace(",", " ")
    return [tok.strip().strip("\"'").replace("\\", "/").strip("/") for tok in cleaned.split() if tok.strip().strip("\"'")]


def load_pytest_ini_options(repo_root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Read ``(testpaths, python_files)`` from pytest.ini, setup.cfg or pyproject.toml (stdlib-only, Py 3.9+)."""
    testpaths: list[str] = []
    python_files: list[str] = []

    pytest_ini = repo_root / "pytest.ini"
    if pytest_ini.is_file():
        cp = configparser.ConfigParser()
        try:
            cp.read(pytest_ini, encoding="utf-8")
            if cp.has_section("pytest"):
                if cp.has_option("pytest", "testpaths"):
                    testpaths = _parse_pytest_list_value(cp.get("pytest", "testpaths"))
                if cp.has_option("pytest", "python_files"):
                    python_files = _parse_pytest_list_value(cp.get("pytest", "python_files"))
        except (configparser.Error, OSError):
            pass

    if not testpaths and not python_files:
        pyproject = repo_root / "pyproject.toml"
        if pyproject.is_file():
            try:
                raw_text = pyproject.read_text(encoding="utf-8")
                data: dict[str, Any] = {}
                try:
                    import tomllib  # type: ignore[import-not-found]
                    data = tomllib.loads(raw_text)
                except ModuleNotFoundError:
                    # Python 3.9 / 3.10 fallback for [tool.pytest.ini_options]
                    m_sec = re.search(r"(?ms)^\[tool\.pytest\.ini_options\]\s*(.*?)(?=^\[|\Z)", raw_text)
                    if m_sec:
                        sec = m_sec.group(1)
                        ini_opts: dict[str, Any] = {}
                        for key in ("testpaths", "python_files"):
                            m_list = re.search(rf"(?ms)^{key}\s*=\s*\[(.*?)\]", sec)
                            if m_list:
                                ini_opts[key] = re.findall(r'["\']([^"\']+)["\']', m_list.group(1))
                            else:
                                m_str = re.search(rf'(?m)^{key}\s*=\s*["\']([^"\']+)["\']', sec)
                                if m_str:
                                    ini_opts[key] = m_str.group(1)
                        data = {"tool": {"pytest": {"ini_options": ini_opts}}}
                ini_cfg = (((data.get("tool") or {}).get("pytest") or {}).get("ini_options") or {})
                tp = ini_cfg.get("testpaths")
                if isinstance(tp, list):
                    testpaths = [str(x).replace("\\", "/").strip("/") for x in tp if str(x).strip()]
                elif isinstance(tp, str):
                    testpaths = _parse_pytest_list_value(tp)
                pf = ini_cfg.get("python_files")
                if isinstance(pf, list):
                    python_files = [str(x).strip() for x in pf if str(x).strip()]
                elif isinstance(pf, str):
                    python_files = _parse_pytest_list_value(pf)
            except (OSError, ValueError):
                pass

    if not testpaths and not python_files:
        setup_cfg = repo_root / "setup.cfg"
        if setup_cfg.is_file():
            cp = configparser.ConfigParser()
            try:
                cp.read(setup_cfg, encoding="utf-8")
                if cp.has_section("tool:pytest"):
                    if cp.has_option("tool:pytest", "testpaths"):
                        testpaths = _parse_pytest_list_value(cp.get("tool:pytest", "testpaths"))
                    if cp.has_option("tool:pytest", "python_files"):
                        python_files = _parse_pytest_list_value(cp.get("tool:pytest", "python_files"))
            except (configparser.Error, OSError):
                pass

    return tuple(testpaths), tuple(python_files)


def _is_test_file_for_selection(
    rel: str,
    pytest_testpaths: tuple[str, ...] = (),
    pytest_python_files: tuple[str, ...] = (),
) -> bool:
    norm = rel.replace("\\", "/")
    low = norm.lower()
    if not low.endswith(_TEST_CODE_EXTS):
        return False
    parts = [p for p in low.split("/") if p]
    base = parts[-1] if parts else ""
    if base == "conftest.py":  # Pytest configuration, not a test target.
        return False
    if low.endswith(".py") and (pytest_testpaths or pytest_python_files):
        in_testpath = True
        if pytest_testpaths:
            in_testpath = any(
                norm == tp or norm.startswith(tp + "/")
                for tp in pytest_testpaths
                if tp
            )
        if not in_testpath:
            return False
        patterns = pytest_python_files or ("test_*.py", "*_test.py")
        return any(fnmatch.fnmatch(base, pat.lower()) for pat in patterns)
    dir_parts = parts[:-1]

    wrapped = f"/{low}"
    has_src_dir = "/src/" in wrapped
    has_explicit_test_dir = any(
        seg in {"test", "tests", "__tests__", "spec", "specs", "unittests"}
        or seg.endswith((".tests", ".unittests", "-tests", "-test"))
        for seg in dir_parts
    )
    stem = Path(norm).stem
    junit_prefix_test = (
        not (has_src_dir and not has_explicit_test_dir)
        and base.startswith("test")
        and len(stem) > 4
        and stem.startswith("Test")
        and stem[4:5].isupper()
    )
    if low.endswith("_spec.py") and has_src_dir and not has_explicit_test_dir:
        return False
    explicit_test_name = bool(_EXPLICIT_TEST_BASENAME_RE.search(base)) or junit_prefix_test

    if any(seg in _FIXTURE_DIR_PARTS for seg in dir_parts) and not explicit_test_name:
        return False

    if has_src_dir and not has_explicit_test_dir and not explicit_test_name:
        return False

    if explicit_test_name or has_explicit_test_dir:
        return True
    if any(tok in low for tok in ("unittests/", ".tests/", "tests.")):
        return True
    return _is_test_or_utility_path(norm)


def _norm_alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _split_words(ident: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", ident)
    out: list[str] = []
    for raw in re.split(r"[_\-./]+", spaced):
        w = raw.lower()
        if len(w) >= 3 and w not in _GENERIC_STOPWORDS:
            out.append(w)
            if len(w) >= 5 and w.endswith("s") and not w.endswith("ss"):
                out.append(w[:-1])
    return out


def _test_stem_variants(rel: str) -> tuple[str, str, set[str]]:
    """Return (raw_stem_lower, normalized_stripped_stem, stem_word_tokens)."""
    orig_stem = Path(rel).stem
    stem_low = orig_stem.lower()
    stripped = stem_low
    if stripped.startswith(("test_", "spec_")):
        stripped = stripped.split("_", 1)[1]
    elif stripped.startswith("test") and len(orig_stem) > 4 and orig_stem[4:5].isupper():
        stripped = stripped[4:]
    for sfx in (".spec", ".test", ".e2e", "_unittest", "_tests", "_test", "_spec", "suites", "suite", "tests", "test", "spec"):
        if stripped.endswith(sfx) and len(stripped) > len(sfx) + 1:
            stripped = stripped[: -len(sfx)]
            break
    return stem_low, _norm_alnum(stripped), set(_split_words(stripped))


def _extract_diff_symbols_and_idents(diff_text: str, fallback_blob: str) -> tuple[set[str], set[str]]:
    diff_syms: set[str] = set()
    diff_idents: set[str] = set()
    if diff_text:
        changed_lines: list[str] = []
        for ln in diff_text.splitlines():
            if ln.startswith(("---", "+++", "@@")):
                continue
            if ln.startswith(("+", "-")):
                changed_lines.append(ln[1:])
        if changed_lines:
            joined = "\n".join(changed_lines)
            for m in _DEF_SYM_RE.finditer(joined):
                sym = m.group(1)
                if len(sym) >= 3 and sym.lower() not in _GENERIC_STOPWORDS:
                    diff_syms.add(sym)
            for tok in _IDENT_RE.findall(joined):
                if len(tok) >= 4 and tok.lower() not in _GENERIC_STOPWORDS:
                    diff_idents.add(tok)
                    if len(diff_idents) >= 120:
                        break
    if not diff_idents and fallback_blob:
        for tok in _IDENT_RE.findall(fallback_blob):
            if len(tok) >= 4 and tok.lower() not in _GENERIC_STOPWORDS:
                diff_idents.add(tok)
                if len(diff_idents) >= 80:
                    break
    return diff_syms, diff_idents


def predict_affected_tests(
    repo_path: str | Path,
    *,
    base_ref: str = "AUTO",
    target_ref: str = "HEAD",
    offset: int = 0,
    limit: int | None = None,
    _extraction: RawRangeExtraction | None = None,
    _structural: Any | None = None,
) -> dict[str, Any]:
    """Select test files (pytest, Playwright, unit/e2e) impacted by changes in base_ref..target_ref."""
    _, _, _, _ = paginate_items((), offset=offset, limit=limit, max_limit=500, strict=True)
    if _extraction is not None:
        repo_root = _extraction.repo_path
        extraction = _extraction
    else:
        repo_root = validate_repo_path(repo_path)
        extraction = extract_revision_range_data(
            repo_path_input=repo_root,
            base_ref=base_ref,
            target_ref=target_ref,
            max_commits=100,
        )

    changed_paths = {cf.file_path for cf in extraction.changed_files}
    changed_parent_dirs: set[str] = set()
    changed_dir_tokens: set[str] = set()
    meaningful_stems: set[str] = set()
    meaningful_stem_norms: set[str] = set()
    context_stems: set[str] = set()
    changed_word_tokens: set[str] = set()
    diff_symbols: set[str] = set()
    diff_idents: set[str] = set()
    changed_families: set[str] = set()
    caller_stems: set[str] = set()
    caller_stem_norms: set[str] = set()

    for cf in extraction.changed_files:
        p = cf.file_path
        fam = get_language_family(p)
        if fam:
            changed_families.add(fam)
        p_obj = Path(p)
        parent_str = p_obj.parent.as_posix()
        if parent_str and parent_str != ".":
            changed_parent_dirs.add(parent_str)
        for part in p_obj.parent.parts:
            low_part = part.lower()
            if len(low_part) >= 3 and low_part not in _GENERIC_DIR_PARTS:
                changed_dir_tokens.add(low_part)
                changed_word_tokens.update(_split_words(part))

        stem_clean = p_obj.stem.lstrip("_")
        stem_clean_low = stem_clean.lower()
        if stem_clean_low and stem_clean_low not in _GENERIC_STEMS and len(stem_clean_low) >= 3:
            meaningful_stems.add(p_obj.stem)
            meaningful_stems.add(stem_clean)
            meaningful_stem_norms.add(_norm_alnum(stem_clean))
            changed_word_tokens.update(_split_words(stem_clean))
        else:
            # For generic filenames (`mod.rs`, `base.ts`, `utils.py`), lean on enclosing directory context
            for part in reversed(p_obj.parent.parts):
                low_part = part.lstrip("_").lower()
                if len(low_part) >= 3 and low_part not in _GENERIC_DIR_PARTS and low_part not in _GENERIC_STEMS:
                    context_stems.add(low_part)
                    if len(low_part) >= 5 and low_part.endswith("s") and not low_part.endswith("ss"):
                        context_stems.add(low_part[:-1])
                    if len(context_stems) >= 4:
                        break

        blob = extraction.target_blobs.get(p) or extraction.base_blobs.get(p) or ""
        syms_p, idents_p = _extract_diff_symbols_and_idents(cf.bounded_diff or "", blob)
        diff_symbols.update(syms_p)
        diff_idents.update(idents_p)

    # Compute structural callers automatically on standalone calls for bounded PR diffs
    if _structural is None and extraction.changed_files and len(extraction.changed_files) <= 40:
        try:
            from athena.ast_analyzer import run_structural_code_analysis

            _structural = run_structural_code_analysis(extraction)
        except Exception:
            _structural = None

    # Pull concrete structural breaking symbols and 1-hop caller file stems when available
    if _structural is not None:
        for fnd in getattr(_structural, "deterministic_breaking_findings", []) or []:
            sym = getattr(fnd, "affected_symbol", None) or ""
            short = sym.split("#", 1)[0].split(".")[-1].split("::")[-1]
            if len(short) >= 3 and short.lower() not in _GENERIC_STOPWORDS:
                diff_symbols.add(short)
            for caller in getattr(fnd, "affected_callers", []) or []:
                cfile = getattr(caller, "caller_file", "") or ""
                if cfile and cfile not in changed_paths:
                    cstem = Path(cfile).stem.lstrip("_")
                    if cstem.lower() not in _GENERIC_STEMS and len(cstem) >= 3:
                        caller_stems.add(cstem)
                        caller_stem_norms.add(_norm_alnum(cstem))

    all_files = _collect_tracked_source_files(repo_root)
    pytest_testpaths, pytest_python_files = load_pytest_ini_options(repo_root)
    test_files = [
        f
        for f in all_files
        if _is_test_file_for_selection(
            f.relative_to(repo_root).as_posix(),
            pytest_testpaths=pytest_testpaths,
            pytest_python_files=pytest_python_files,
        )
    ]

    raw_candidates: list[dict[str, Any]] = []
    token_df: Counter[str] = Counter()

    for tf in test_files:
        rel = tf.relative_to(repo_root).as_posix()
        try:
            raw = tf.read_bytes()
        except OSError:
            continue
        if len(raw) > MAX_SOURCE_BLOB_BYTES:
            continue
        text = raw.decode("utf-8", errors="replace")
        file_tokens = set(_IDENT_RE.findall(text))
        is_mod = rel in changed_paths

        t_parent = Path(rel).parent.as_posix()
        test_stem_raw, test_stem_norm, test_words = _test_stem_variants(rel)
        is_same_dir_sibling = (
            t_parent in changed_parent_dirs
            and bool(meaningful_stem_norms)
            and any(sn and sn in test_stem_norm for sn in meaningful_stem_norms)
        )

        same_fam = bool(get_language_family(rel) in changed_families) if changed_families else False
        filename_stem_hits = [
            sn
            for sn in meaningful_stem_norms
            if (len(sn) >= 4 and (sn == test_stem_norm or sn in test_stem_norm))
            or (same_fam and len(sn) >= 3 and (sn == test_stem_norm or test_stem_norm.endswith(sn)))
        ]
        caller_fn_hits = [
            sn
            for sn in caller_stem_norms
            if (len(sn) >= 4 and (sn == test_stem_norm or sn in test_stem_norm))
            or (same_fam and len(sn) >= 3 and (sn == test_stem_norm or test_stem_norm.endswith(sn)))
        ]
        context_fn_hits = [
            cs
            for cs in context_stems
            if cs == test_stem_norm or cs in test_words or (len(cs) >= 4 and cs in test_stem_raw)
        ]

        matched_stems = sorted(
            s
            for s in meaningful_stems
            if len(s) >= 3
            and (
                s in file_tokens
                or f"/{s}" in text
                or f".{s}" in text
                or f"import {s}" in text
            )
        )
        matched_caller_stems = sorted(
            s for s in caller_stems if len(s) >= 4 and (s in file_tokens or f"/{s}" in text or f".{s}" in text)
        )
        matched_syms = sorted(diff_symbols & file_tokens)
        matched_idents = sorted(diff_idents & file_tokens)

        if not (
            is_mod
            or is_same_dir_sibling
            or filename_stem_hits
            or caller_fn_hits
            or context_fn_hits
            or matched_stems
            or matched_caller_stems
            or matched_syms
            or matched_idents
        ):
            continue

        for tok in matched_syms:
            token_df[tok] += 1
        for tok in matched_idents:
            token_df[tok] += 1

        rel_low = rel.lower()
        t_dir_parts = {pt.lower() for pt in Path(rel).parent.parts if len(pt) >= 3 and pt.lower() not in _GENERIC_DIR_PARTS}
        raw_candidates.append(
            {
                "rel": rel,
                "is_mod": is_mod,
                "is_e2e": any(m in rel_low for m in _E2E_MARKERS),
                "is_bench_util": ("benchmark" in rel_low or "stress" in rel_low or rel_low.endswith("conftest.py")),
                "same_family": same_fam,
                "is_same_dir_sibling": is_same_dir_sibling,
                "filename_stem_hits": filename_stem_hits,
                "caller_fn_hits": caller_fn_hits,
                "context_fn_hits": context_fn_hits,
                "matched_stems": matched_stems,
                "matched_caller_stems": matched_caller_stems,
                "matched_syms": matched_syms,
                "matched_idents": matched_idents,
                "shared_dir_count": len(t_dir_parts & changed_dir_tokens),
                "shared_word_count": len(test_words & changed_word_tokens),
            }
        )

    ubiquitous_df_cutoff = max(15, int(len(test_files) * 0.35))
    scored: list[tuple[float, str, dict[str, Any]]] = []
    for c in raw_candidates:
        has_strong_signal = bool(
            c["is_mod"]
            or c["is_same_dir_sibling"]
            or c["filename_stem_hits"]
            or c["caller_fn_hits"]
            or c["context_fn_hits"]
            or c["matched_stems"]
            or c["matched_caller_stems"]
            or c["matched_syms"]
        )
        if not has_strong_signal:
            # Drop noise files matched solely by ubiquitous identifiers appearing across >35% of tests
            specific_idents = [t for t in c["matched_idents"] if token_df[t] <= ubiquitous_df_cutoff]
            if not specific_idents:
                continue
        score = 0.0
        if c["is_mod"]:
            score += 1000.0
        if c["is_same_dir_sibling"]:
            score += 350.0
        score += min(350.0, 220.0 * len(c["filename_stem_hits"]))
        score += min(220.0, 140.0 * len(c["caller_fn_hits"]))
        score += min(240.0, 120.0 * len(c["context_fn_hits"]))
        sym_score = sum(min(90.0, 90.0 / (1.0 + math.log1p(token_df[s]))) for s in c["matched_syms"])
        score += min(270.0, sym_score)
        score += min(195.0, 65.0 * len(c["matched_stems"]))
        score += min(120.0, 45.0 * len(c["matched_caller_stems"]))
        ident_score = sum(min(50.0, 50.0 / (1.0 + math.log1p(token_df[t]))) for t in c["matched_idents"])
        score += min(180.0, ident_score)
        score += min(140.0, 35.0 * c["shared_dir_count"])
        score += min(100.0, 25.0 * c["shared_word_count"])
        if c["same_family"]:
            score += 20.0
        if c["is_bench_util"] and not c["is_mod"]:
            score -= 35.0

        mod_list = sorted(set([*c["matched_stems"], *c["matched_caller_stems"]]))[:5]
        sym_list = sorted(set([*c["matched_syms"], *c["matched_idents"]]))[:5]
        item = {
            "test_file": c["rel"],
            "reason": "test_file_modified" if c["is_mod"] else "references_changed_module_or_symbol",
            "is_e2e": c["is_e2e"],
            "relevance_score": round(score, 2),
        }
        if not c["is_mod"]:
            item["matched_modules"] = mod_list
            item["matched_symbols"] = sym_list
        scored.append((score, c["rel"], item))

    scored.sort(key=lambda row: (-row[0], row[1]))
    selected = [row[2] for row in scored]

    paged_selected, total_matched, effective_limit, has_more = paginate_items(
        selected,
        offset=offset,
        limit=limit,
        max_limit=500,
        strict=True,
    )
    return {
        "status": "ok",
        "repo_root": str(repo_root),
        "base_ref": extraction.base_ref,
        "target_ref": extraction.target_ref,
        "total_test_files": len(test_files),
        "selected_count": total_matched,
        "returned_count": len(paged_selected),
        "offset": offset,
        "limit": effective_limit,
        "has_more": has_more,
        "partial": has_more,
        "selected_tests": paged_selected,
    }
