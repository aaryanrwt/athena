"""Single-file, fully static HTML breaking-change & blast-radius report (no scripts, no external assets).

Uses pure HTML + CSS (including CSS-only filter tabs and hover states) so the report
stays interactive in any browser while maintaining a strict zero-script Content Security Policy.
"""

from __future__ import annotations

from html import escape
from typing import Any

from athena import __version__
from athena.security import redact_secrets

_CSS = (
    "*{box-sizing:border-box}"
    "body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#0b1120;color:#e2e8f0;line-height:1.5}"
    ".wrap{max-width:72rem;margin:0 auto;padding:1.5rem 1.25rem 3.5rem}"
    "header.hero{background:#111827;border:1px solid #1e293b;color:#f8fafc;padding:1.5rem 1.75rem;border-radius:14px;margin-bottom:1.25rem}"
    "header.hero .eyebrow{font-size:.74rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#38bdf8;margin-bottom:.35rem}"
    "header.hero h1{margin:0 0 .4rem;font-size:1.65rem;letter-spacing:-.02em;color:#f8fafc}"
    ".meta{color:#94a3b8;margin:0;font-size:.9rem}"
    ".meta code{background:#1e293b;color:#e2e8f0;padding:.12rem .4rem;border-radius:5px}"
    ".kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.8rem;margin:1rem 0 1.25rem}"
    ".kpi{background:#111827;border:1px solid #1e293b;border-radius:12px;padding:.95rem 1.05rem}"
    ".kpi .num{font-size:1.75rem;font-weight:800;line-height:1.1;color:#f8fafc}"
    ".kpi .lbl{font-size:.73rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.05em;margin-top:.25rem}"
    ".kpi.danger{border-color:#7f1d1d}.kpi.danger .num{color:#f87171}"
    ".kpi.warn{border-color:#78350f}.kpi.warn .num{color:#fbbf24}"
    ".kpi.ok{border-color:#064e3b}.kpi.ok .num{color:#34d399}"
    ".kpi.info{border-color:#1e3a8a}.kpi.info .num{color:#60a5fa}"
    ".card{background:#111827;border:1px solid #1e293b;border-radius:12px;padding:1.1rem 1.3rem;margin:1rem 0}"
    ".card h2{margin:0 0 .7rem;font-size:1.05rem;color:#f8fafc;letter-spacing:-.01em}"
    "section.finding{background:#111827;border:1px solid #1e293b;border-radius:12px;padding:1rem 1.25rem;margin:.85rem 0}"
    "section.finding h3{margin:0 0 .35rem;font-size:1rem;color:#f8fafc}"
    "section.finding h4{margin:.8rem 0 .35rem;font-size:.82rem;text-transform:uppercase;letter-spacing:.04em;color:#94a3b8}"
    ".sev-high{border-left:4px solid #ef4444}.sev-medium{border-left:4px solid #f59e0b}.sev-low{border-left:4px solid #64748b}"
    ".badges{display:flex;flex-wrap:wrap;gap:.4rem;margin:.45rem 0 .65rem}"
    ".badge{display:inline-block;padding:.15rem .5rem;border-radius:999px;font-size:.73rem;font-weight:700;letter-spacing:.02em;border:1px solid #334155;color:#cbd5e1;background:#0f172a}"
    ".badge-hard{background:#450a0a;border-color:#991b1b;color:#fca5a5}"
    ".badge-adv{background:#451a03;border-color:#92400e;color:#fde68a}"
    ".badge-high{background:#450a0a;border-color:#ef4444;color:#fecaca}"
    ".badge-medium{background:#451a03;border-color:#f59e0b;color:#fef3c7}"
    ".badge-low{background:#1e293b;border-color:#475569;color:#cbd5e1}"
    "pre{background:#020617;border:1px solid #1e293b;color:#e2e8f0;padding:.75rem 1rem;border-radius:8px;overflow:auto;white-space:pre-wrap;font-size:.84rem;margin:.5rem 0}"
    "code{background:#1e293b;color:#e2e8f0;padding:.08rem .32rem;border-radius:4px;font-size:.87em}"
    "table{border-collapse:collapse;width:100%;font-size:.87rem}th{background:#0f172a;color:#94a3b8;font-weight:600;text-transform:uppercase;font-size:.74rem;letter-spacing:.04em}"
    "td,th{border:1px solid #1e293b;padding:.45rem .65rem;text-align:left;vertical-align:top}"
    "tr:hover td{background:#172033}"
    ".notice{color:#94a3b8;font-size:.86rem;margin:.5rem 0 1rem;padding:.55rem .85rem;background:#0f172a;border:1px solid #1e293b;border-radius:8px}"
    ".svg-wrap{overflow-x:auto;background:#020617;border:1px solid #1e293b;border-radius:10px;padding:.5rem}"
    "svg.blast{display:block;max-width:100%;height:auto}"
    "svg.blast path.edge{transition:opacity .15s,stroke-width .15s}"
    "svg.blast g.node:hover rect{stroke:#38bdf8;stroke-width:2.2}"
    ".filter-bar{margin:1rem 0 .75rem}"
    ".filter-bar input[type=radio]{position:absolute;opacity:0;pointer-events:none}"
    ".tabs{display:flex;flex-wrap:wrap;gap:.5rem;margin-bottom:.85rem}"
    ".tab{cursor:pointer;padding:.38rem .85rem;border-radius:999px;font-size:.82rem;font-weight:600;background:#111827;border:1px solid #334155;color:#cbd5e1;user-select:none}"
    ".tab:hover{border-color:#64748b;color:#f8fafc}"
    "#flt-all:checked~.tabs label[for=flt-all],"
    "#flt-hard:checked~.tabs label[for=flt-hard],"
    "#flt-adv:checked~.tabs label[for=flt-adv]{background:#0ea5e9;border-color:#38bdf8;color:#020617}"
    "#flt-hard:checked~.findings .finding-advisory{display:none}"
    "#flt-adv:checked~.findings .finding-hard{display:none}"
    "details{margin-top:.5rem}details summary{cursor:pointer;color:#38bdf8;font-size:.88rem;font-weight:600;padding:.2rem 0}"
    "footer{margin-top:2rem;color:#64748b;font-size:.8rem;text-align:center}"
)


def _e(value: Any) -> str:
    """Redact credentials, then HTML-escape (including quotes) any value."""
    return escape(redact_secrets("" if value is None else str(value)), quote=True)


def _list(items: list[Any]) -> str:
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"


def _finding_category(f: dict[str, Any]) -> str:
    cat = str(f.get("break_category") or "")
    if cat in ("hard_call_break", "advisory"):
        return cat
    kind = str(f.get("change_kind") or "")
    if kind in (
        "exception_raised_added",
        "decorator_changed",
        "declared_in_commit",
        "behavioral_change",
        "docstring_changed",
        "deprecation_added",
        "default_changed",
        "return_type_changed",
        "http_route_changed",
    ):
        return "advisory"
    return "hard_call_break"


def _render_blast_radius_svg(findings: list[dict[str, Any]]) -> str:
    """Render a static inline SVG blast-radius diagram (changed symbols -> impacted caller files)."""
    edges: list[tuple[str, str, int, str]] = []
    sym_order: list[str] = []
    file_order: list[str] = []
    sym_sev: dict[str, str] = {}
    sym_cat: dict[str, str] = {}

    for f in findings:
        sym = str(f.get("affected_symbol") or f.get("file_path") or "symbol")
        sev = str(f.get("severity") or "medium")
        cat = _finding_category(f)
        callers = f.get("affected_callers") or []
        if not callers:
            continue
        if sym not in sym_order:
            sym_order.append(sym)
            sym_sev[sym] = sev
            sym_cat[sym] = cat
        by_file: dict[str, int] = {}
        for c in callers:
            cf = str(c.get("caller_file") or "")
            if cf:
                by_file[cf] = by_file.get(cf, 0) + 1
        for cf, cnt in sorted(by_file.items()):
            if cf not in file_order:
                file_order.append(cf)
            edges.append((sym, cf, cnt, sev))

    if not edges:
        return ""

    sym_order = sym_order[:14]
    file_order = file_order[:18]
    sym_set = set(sym_order)
    file_set = set(file_order)
    edges = [e for e in edges if e[0] in sym_set and e[1] in file_set]

    rows = max(len(sym_order), len(file_order))
    height = max(150, 56 + rows * 38)
    width = 900
    sym_y = {s: 50 + i * 38 for i, s in enumerate(sym_order)}
    file_y = {cf: 50 + i * 38 for i, cf in enumerate(file_order)}

    svg: list[str] = [
        '<div class="card"><h2>Caller Blast-Radius Map</h2><div class="svg-wrap">',
        f'<svg class="blast" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Caller blast-radius map">',
        '<text x="20" y="24" font-size="11" font-weight="700" fill="#64748b">CHANGED SYMBOLS</text>',
        '<text x="530" y="24" font-size="11" font-weight="700" fill="#64748b">IMPACTED CALLER FILES</text>',
    ]
    for sym, cf, cnt, sev in edges:
        y1 = sym_y[sym] + 13
        y2 = file_y[cf] + 13
        stroke = "#ef4444" if sev == "high" else ("#f59e0b" if sev == "medium" else "#64748b")
        w = min(3.4, 1.4 + cnt * 0.4)
        svg.append(
            f'<path class="edge" d="M 310 {y1} C 420 {y1}, 420 {y2}, 530 {y2}" fill="none" stroke="{stroke}" stroke-width="{w:.1f}" opacity="0.72">'
            f"<title>{_e(sym)} -> {_e(cf)} ({cnt} caller site(s))</title></path>"
        )
    for sym in sym_order:
        y = sym_y[sym]
        sev = sym_sev.get(sym, "medium")
        accent = "#ef4444" if sev == "high" else ("#f59e0b" if sev == "medium" else "#64748b")
        tag = "HARD" if sym_cat.get(sym) == "hard_call_break" else "ADV"
        label = sym if len(sym) <= 30 else sym[:27] + "..."
        svg.append(
            f'<g class="node"><title>{_e(sym)} ({_e(tag)}, {_e(sev)})</title>'
            f'<rect x="16" y="{y}" width="294" height="26" rx="6" fill="#0f172a" stroke="{accent}" stroke-width="1.5" />'
            f'<text x="28" y="{y + 17}" font-size="12" fill="#f8fafc" font-family="ui-monospace,monospace">{_e(label)}</text>'
            f'<text x="300" y="{y + 17}" font-size="9" font-weight="700" text-anchor="end" fill="{accent}">{tag}</text></g>'
        )
    for cf in file_order:
        y = file_y[cf]
        total_cnt = sum(cnt for _, f_name, cnt, _ in edges if f_name == cf)
        short_cf = cf if len(cf) <= 38 else "..." + cf[-35:]
        svg.append(
            f'<g class="node"><title>{_e(cf)} ({total_cnt} broken caller(s))</title>'
            f'<rect x="530" y="{y}" width="354" height="26" rx="6" fill="#111827" stroke="#334155" stroke-width="1.2" />'
            f'<text x="542" y="{y + 17}" font-size="12" fill="#e2e8f0" font-family="ui-monospace,monospace">{_e(short_cf)}</text>'
            f'<text x="872" y="{y + 17}" font-size="11" font-weight="700" text-anchor="end" fill="#f87171">{total_cnt}x</text></g>'
        )
    svg.append("</svg></div></div>")
    return "\n".join(svg)


def render_html_report(report: dict[str, Any]) -> str:
    """Render a ``BreakingChangeReport`` dict as a self-contained HTML document."""
    registry = report.get("evidence_registry") or {}
    findings = report.get("potential_breaking_changes") or []
    cov = report.get("analysis_coverage") or {}
    hard_count = sum(1 for f in findings if _finding_category(f) == "hard_call_break")
    adv_count = len(findings) - hard_count
    total_callers = sum(len(f.get("affected_callers") or []) for f in findings)
    impacted_files = {
        str(c.get("caller_file") or "")
        for f in findings
        for c in (f.get("affected_callers") or [])
        if c.get("caller_file")
    }
    parse_pct = cov.get("static_parse_coverage_pct")
    parse_display = f"{parse_pct}%" if parse_pct is not None else "n/a"

    out: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Athena Blast-Radius Report</title>",
        f"<style>{_CSS}</style></head><body><div class=\"wrap\">",
        '<header class="hero">',
        '<div class="eyebrow">Athena Local-First Guardrail</div>',
        "<h1>Breaking-Change &amp; Caller Blast-Radius Report</h1>",
        f'<p class="meta">Athena {_e(__version__)} &middot; base <code>{_e(report.get("base_ref"))}</code> '
        f'({_e(str(report.get("resolved_base_sha", ""))[:12])}) &rarr; target <code>{_e(report.get("target_ref"))}</code> '
        f'({_e(str(report.get("resolved_target_sha", ""))[:12])})</p>',
        "</header>",
    ]
    if report.get("status") != "ok":
        out.append(
            f'<div class="card"><p><strong>Error:</strong> {_e(report.get("error_code"))}: {_e(report.get("error_message"))}</p></div>'
        )
        out.append("</div></body></html>")
        return "\n".join(out) + "\n"

    out.append(
        '<div class="kpis">'
        f'<div class="kpi {"danger" if hard_count else "ok"}"><div class="num">{hard_count}</div><div class="lbl">Hard Call Breaks</div></div>'
        f'<div class="kpi {"warn" if adv_count else ""}"><div class="num">{adv_count}</div><div class="lbl">Advisories</div></div>'
        f'<div class="kpi {"danger" if total_callers else "ok"}"><div class="num">{total_callers}</div><div class="lbl">Affected Callers</div></div>'
        f'<div class="kpi {"warn" if impacted_files else ""}"><div class="num">{len(impacted_files)}</div><div class="lbl">Impacted Files</div></div>'
        f'<div class="kpi info"><div class="num">{_e(parse_display)}</div><div class="lbl">Parse Coverage</div></div>'
        "</div>"
    )
    out.append(f'<p class="notice">{_e(report.get("epistemic_notice"))}</p>')

    blast_svg = _render_blast_radius_svg(findings)
    if blast_svg:
        out.append(blast_svg)

    snap_files = report.get("snapshot_files_changed") or []
    if snap_files:
        out.append(
            f'<div class="card sev-medium"><h2>Snapshot / Golden Files Changed ({len(snap_files)}, review_required)</h2>'
            '<p class="meta">Expected test outputs changed. Not blocked automatically because legitimate updates exist; verify each diff was intentional.</p>'
            f"{_list(snap_files[:30])}</div>"
        )

    out.append('<div class="filter-bar">')
    out.append('<input type="radio" name="flt" id="flt-all" checked>')
    out.append('<input type="radio" name="flt" id="flt-hard">')
    out.append('<input type="radio" name="flt" id="flt-adv">')
    out.append(
        '<div class="tabs">'
        f'<label class="tab" for="flt-all">All Findings ({len(findings)})</label>'
        f'<label class="tab" for="flt-hard">Hard Call Breaks ({hard_count})</label>'
        f'<label class="tab" for="flt-adv">Advisories ({adv_count})</label>'
        "</div>"
    )
    out.append('<div class="findings">')
    if not findings:
        out.append('<div class="card"><p>No potential breaking changes detected in this range.</p></div>')
    for f in findings:
        sev = str(f.get("severity", "medium"))
        sev_cls = sev if sev in ("high", "medium", "low") else "medium"
        cat = _finding_category(f)
        cat_cls = "finding-hard" if cat == "hard_call_break" else "finding-advisory"
        cat_badge_cls = "badge-hard" if cat == "hard_call_break" else "badge-adv"
        cat_label = "Hard Call Break" if cat == "hard_call_break" else "Advisory"
        out.append(f'<section class="finding sev-{sev_cls} {cat_cls}">')
        out.append(f"<h3>{_e(f.get('title'))}</h3>")
        out.append(
            '<div class="badges">'
            f'<span class="badge {cat_badge_cls}">{cat_label}</span>'
            f'<span class="badge badge-{sev_cls}">{_e(sev)} severity</span>'
            f'<span class="badge">{_e(f.get("confidence"))} confidence</span>'
            f'<span class="badge">{_e(f.get("change_kind"))}</span>'
            "</div>"
        )
        out.append(
            f"<p class=\"meta\"><code>{_e(f.get('file_path'))}</code>"
            + (f" &middot; symbol <code>{_e(f.get('affected_symbol'))}</code>" if f.get("affected_symbol") else "")
            + "</p>"
        )
        if f.get("old_signature") or f.get("new_signature"):
            out.append(
                f"<pre>- {_e(f.get('old_signature'))}\n+ {_e(f.get('new_signature'))}</pre>"
            )
        for heading, key in (
            ("Observed facts", "observed_facts"),
            ("Risks requiring verification", "potential_risks_requiring_verification"),
        ):
            if f.get(key):
                out.append(f"<h4>{heading}</h4>{_list(f[key])}")
        if f.get("model_interpretation"):
            out.append(f"<p>{_e(f.get('model_interpretation'))}</p>")
        callers = f.get("affected_callers") or []
        if callers:
            out.append("<h4>Affected callers</h4><table><tr><th>File</th><th>Line</th><th>Snippet</th></tr>")
            for c in callers:
                out.append(
                    f"<tr><td><code>{_e(c.get('caller_file'))}</code></td><td>{_e(c.get('line_number'))}</td>"
                    f"<td><code>{_e(c.get('call_snippet'))}</code></td></tr>"
                )
            out.append("</table>")
        out.append("</section>")
    out.append("</div></div>")

    if registry:
        out.append('<div class="card"><details><summary>Evidence registry</summary><table><tr><th>ID</th><th>File</th><th>Range</th></tr>')
        for eid, entry in registry.items():
            if isinstance(entry, dict):
                rng = f"L{entry.get('start_line', '?')}-L{entry.get('end_line', '?')}"
                out.append(f"<tr><td><code>{_e(eid)}</code></td><td>{_e(entry.get('file_path'))}</td><td>{_e(rng)}</td></tr>")
        out.append("</table></details></div>")

    out.append(f'<footer>Generated locally by Athena {_e(__version__)} &middot; zero cloud uploads &middot; zero external scripts</footer>')
    out.append("</div></body></html>")
    return "\n".join(out) + "\n"
