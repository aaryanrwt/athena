"""Render the sticky PR comment body for the Athena GitHub Action.

Reads the JSON emitted by ``athena breaking-changes`` and writes rich Markdown
(including a native GitHub Mermaid blast-radius flowchart and hard-break vs
advisory separation) that begins with a hidden marker so the action can find
and update one comment. Stdlib only; no network access.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MARKER = "<!-- athena-breaking-changes -->"
MAX_FINDINGS = 25
MAX_GRAPH_EDGES = 18

_ADVISORY_KINDS = frozenset(
    {
        "exception_raised_added",
        "decorator_changed",
        "declared_in_commit",
        "behavioral_change",
        "docstring_changed",
        "deprecation_added",
        "default_changed",
        "return_type_changed",
        "http_route_changed",
    }
)


def _esc(text: object) -> str:
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def _mermaid_label(text: object, limit: int = 34) -> str:
    raw = re.sub(r'["`\[\]()<>|]', " ", str(text if text is not None else "")).strip()
    raw = re.sub(r"\s+", " ", raw)
    return raw if len(raw) <= limit else raw[: limit - 3] + "..."


def _category(f: dict) -> str:
    cat = str(f.get("break_category") or "")
    if cat in ("hard_call_break", "advisory"):
        return cat
    return "advisory" if str(f.get("change_kind") or "") in _ADVISORY_KINDS else "hard_call_break"


def _render_mermaid_blast_radius(findings: list[dict]) -> list[str]:
    sym_ids: dict[str, str] = {}
    file_ids: dict[str, str] = {}
    edges: list[tuple[str, str, int]] = []
    seen_counts: dict[tuple[str, str], int] = {}

    for f in findings:
        callers = f.get("affected_callers") or []
        if not callers:
            continue
        sym = str(f.get("affected_symbol") or f.get("file_path") or "symbol")
        if sym not in sym_ids:
            sym_ids[sym] = f"S{len(sym_ids)}"
        for c in callers:
            cf = str(c.get("caller_file") or "")
            if not cf:
                continue
            if cf not in file_ids:
                file_ids[cf] = f"F{len(file_ids)}"
            key = (sym_ids[sym], file_ids[cf])
            seen_counts[key] = seen_counts.get(key, 0) + 1

    for (sid, fid), cnt in seen_counts.items():
        edges.append((sid, fid, cnt))
        if len(edges) >= MAX_GRAPH_EDGES:
            break

    if not edges:
        return []

    used_sids = {e[0] for e in edges}
    used_fids = {e[1] for e in edges}
    lines = ["### Caller Blast-Radius Map", "", "```mermaid", "flowchart LR"]
    for sym, sid in sym_ids.items():
        if sid in used_sids:
            lines.append(f'    {sid}["{_mermaid_label(sym)}"]')
    for cf, fid in file_ids.items():
        if fid in used_fids:
            lines.append(f'    {fid}["{_mermaid_label(cf, 38)}"]')
    for sid, fid, cnt in edges:
        lbl = f"|{cnt}x|" if cnt > 1 else ""
        lines.append(f"    {sid} -->{lbl} {fid}")
    lines += ["```", ""]
    return lines


def _render_table(items: list[dict]) -> list[str]:
    lines = [
        "| Severity | Symbol | Change | File | Callers |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for f in items[:MAX_FINDINGS]:
        callers = f.get("affected_callers") or []
        where = ", ".join(
            f"`{_esc(c.get('caller_file'))}:{_esc(c.get('line_number'))}`" for c in callers[:3]
        )
        if len(callers) > 3:
            where += f" (+{len(callers) - 3} more)"
        lines.append(
            f"| {_esc(f.get('severity'))} | `{_esc(f.get('affected_symbol') or '-')}` "
            f"| `{_esc(f.get('change_kind'))}` | `{_esc(f.get('file_path'))}` | {where or 'none found'} |"
        )
    if len(items) > MAX_FINDINGS:
        lines.append(f"\n_Showing {MAX_FINDINGS} of {len(items)} items._")
    lines.append("")
    return lines


def render(report: dict) -> str:
    cov = report.get("analysis_coverage") or {}
    findings = report.get("potential_breaking_changes") or []
    hard_items = [f for f in findings if _category(f) == "hard_call_break"]
    adv_items = [f for f in findings if _category(f) == "advisory"]
    total = report.get("total_potential_breaking_changes", len(findings))
    total_callers = sum(len(f.get("affected_callers") or []) for f in findings)

    lines = [MARKER, "## Athena: breaking-change & caller audit", ""]
    if total:
        lines.append(
            f"**{len(hard_items)} hard call break(s)** | **{len(adv_items)} advisory item(s)** | "
            f"**{total_callers} affected caller(s)**"
        )
    else:
        lines.append("No potential breaking changes detected in this range.")
    lines += [
        "",
        f"Range: `{_esc(report.get('base_ref'))}` (`{str(report.get('resolved_base_sha', ''))[:8]}`)"
        f" -> `{_esc(report.get('target_ref'))}` (`{str(report.get('resolved_target_sha', ''))[:8]}`)",
        "",
    ]

    lines.extend(_render_mermaid_blast_radius(hard_items or findings))

    if hard_items:
        lines += ["### Hard Call Breaks", ""]
        lines.extend(_render_table(hard_items))

    if adv_items:
        lines += [f"<details><summary>Behavioral / Decorator Advisories ({len(adv_items)})</summary>", ""]
        lines.extend(_render_table(adv_items))
        lines += ["</details>", ""]

    impacted_tests = report.get("impacted_tests") or []
    if impacted_tests:
        lines += [f"<details><summary>Impacted Tests ({len(impacted_tests)})</summary>", ""]
        for t in impacted_tests[:20]:
            lines.append(f"- `{_esc(t)}`")
        lines += ["</details>", ""]

    snap_files = report.get("snapshot_files_changed") or []
    if snap_files:
        lines += [
            f"### Snapshot / Golden Files Changed (`review_required` — {len(snap_files)})",
            "",
            "Expected test outputs changed. Not blocked automatically, because legitimate updates exist; confirm each diff was intentional:",
            "",
        ]
        for sf in snap_files[:20]:
            lines.append(f"- `{_esc(sf)}`")
        lines.append("")

    if cov:
        lines += [
            "<details><summary>Analysis coverage</summary>",
            "",
            f"- Static parse coverage: `{cov.get('static_parse_coverage_pct', 'n/a')}%`",
            f"- Unresolved dynamic calls: `{cov.get('unresolved_dynamic_calls_count', 'n/a')}`",
            f"- Blast-radius confidence: `{_esc(cov.get('overall_blast_radius_confidence', 'n/a'))}`",
            "",
            "</details>",
            "",
        ]
    lines.append("_Deterministic static analysis by Athena; findings require human review._")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: render_comment.py REPORT_JSON OUTPUT_MD", file=sys.stderr)
        return 2
    try:
        report = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        report = None
        body = f"{MARKER}\n## Athena: breaking-change & caller audit\n\nAthena could not produce a report ({type(exc).__name__}). See the workflow logs.\n"
    else:
        body = render(report)
    Path(argv[2]).write_text(body, encoding="utf-8")
    if report is not None:
        total = report.get("total_potential_breaking_changes", 0)
        print(total)
    else:
        print(-1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
