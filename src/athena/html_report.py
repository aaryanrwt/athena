"""Single-file, fully static HTML breaking-change & blast-radius report (no scripts, no external assets)."""

from __future__ import annotations

from html import escape
from typing import Any

from athena import __version__
from athena.security import redact_secrets

_CSS = (
    "body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f8fafc;color:#0f172a}"
    ".wrap{max-width:64rem;margin:0 auto;padding:1.5rem 1.25rem 3rem}"
    "header.hero{background:#111827;color:#f8fafc;padding:1.5rem 1.75rem;border-radius:12px;margin-bottom:1.25rem}"
    "header.hero h1{margin:0 0 .35rem;font-size:1.5rem;letter-spacing:-.01em}"
    ".meta{color:#cbd5e1;margin:0;font-size:.92rem}"
    ".meta code{background:#1e293b;color:#f8fafc;padding:.1rem .35rem;border-radius:4px}"
    ".kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.75rem;margin:1rem 0 1.25rem}"
    ".kpi{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:.85rem 1rem}"
    ".kpi .num{font-size:1.5rem;font-weight:700;line-height:1.1}"
    ".kpi .lbl{font-size:.78rem;color:#475569;text-transform:uppercase;letter-spacing:.04em;margin-top:.2rem}"
    ".kpi.danger .num{color:#dc2626}.kpi.warn .num{color:#d97706}"
    ".card{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:1rem 1.2rem;margin:1rem 0}"
    "section.finding{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:1rem 1.2rem;margin:1rem 0}"
    ".sev-high{border-left:5px solid #dc2626}.sev-medium{border-left:5px solid #d97706}.sev-low{border-left:5px solid #64748b}"
    "pre{background:#0f172a;color:#e2e8f0;padding:.75rem 1rem;border-radius:8px;overflow:auto;white-space:pre-wrap;font-size:.86rem}"
    "code{background:#f1f5f9;padding:.05rem .3rem;border-radius:4px;font-size:.88em}"
    "table{border-collapse:collapse;width:100%;font-size:.9rem}th{background:#f8fafc;color:#334155}"
    "td,th{border:1px solid #e2e8f0;padding:.45rem .6rem;text-align:left;vertical-align:top}"
    ".notice{color:#475569;font-size:.9rem;margin:.5rem 0 1rem}"
    ".svg-wrap{overflow-x:auto}svg.blast{display:block;max-width:100%;height:auto}"
)


def _e(value: Any) -> str:
    """Redact credentials, then HTML-escape (including quotes) any value."""
    return escape(redact_secrets("" if value is None else str(value)), quote=True)


def _list(items: list[Any]) -> str:
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"


def _render_blast_radius_svg(findings: list[dict[str, Any]]) -> str:
    """Render a static inline SVG blast-radius diagram (changed symbols -> impacted caller files)."""
    edges: list[tuple[str, str, int, str]] = []
    sym_order: list[str] = []
    file_order: list[str] = []
    sym_sev: dict[str, str] = {}

    for f in findings:
        sym = str(f.get("affected_symbol") or f.get("file_path") or "symbol")
        sev = str(f.get("severity") or "medium")
        callers = f.get("affected_callers") or []
        if not callers:
            continue
        if sym not in sym_order:
            sym_order.append(sym)
            sym_sev[sym] = sev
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

    sym_order = sym_order[:12]
    file_order = file_order[:16]
    sym_set = set(sym_order)
    file_set = set(file_order)
    edges = [e for e in edges if e[0] in sym_set and e[1] in file_set]

    rows = max(len(sym_order), len(file_order))
    height = max(140, 52 + rows * 38)
    width = 860
    sym_y = {s: 48 + i * 38 for i, s in enumerate(sym_order)}
    file_y = {cf: 48 + i * 38 for i, cf in enumerate(file_order)}

    svg: list[str] = [
        f'<div class="card"><h2>Caller Blast-Radius Map</h2><div class="svg-wrap">',
        f'<svg class="blast" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Caller blast-radius map">',
        '<text x="20" y="22" font-size="11" font-weight="700" fill="#475569">CHANGED SYMBOLS</text>',
        '<text x="510" y="22" font-size="11" font-weight="700" fill="#475569">IMPACTED CALLER FILES</text>',
    ]
    for sym, cf, cnt, sev in edges:
        y1 = sym_y[sym] + 13
        y2 = file_y[cf] + 13
        stroke = "#dc2626" if sev == "high" else ("#d97706" if sev == "medium" else "#64748b")
        svg.append(
            f'<path d="M 300 {y1} C 400 {y1}, 410 {y2}, 510 {y2}" fill="none" stroke="{stroke}" stroke-width="1.8" opacity="0.65" />'
        )
    for sym in sym_order:
        y = sym_y[sym]
        sev = sym_sev.get(sym, "medium")
        accent = "#dc2626" if sev == "high" else ("#d97706" if sev == "medium" else "#64748b")
        label = sym if len(sym) <= 34 else sym[:31] + "..."
        svg.append(
            f'<rect x="16" y="{y}" width="284" height="26" rx="6" fill="#111827" stroke="{accent}" stroke-width="1.5" />'
            f'<text x="28" y="{y + 17}" font-size="12" fill="#f8fafc" font-family="ui-monospace,monospace">{_e(label)}</text>'
        )
    for cf in file_order:
        y = file_y[cf]
        total_cnt = sum(cnt for _, f_name, cnt, _ in edges if f_name == cf)
        short_cf = cf if len(cf) <= 36 else "..." + cf[-33:]
        svg.append(
            f'<rect x="510" y="{y}" width="334" height="26" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2" />'
            f'<text x="522" y="{y + 17}" font-size="12" fill="#0f172a" font-family="ui-monospace,monospace">{_e(short_cf)}</text>'
            f'<text x="832" y="{y + 17}" font-size="11" font-weight="700" text-anchor="end" fill="#dc2626">{total_cnt}x</text>'
        )
    svg.append("</svg></div></div>")
    return "\n".join(svg)


def render_html_report(report: dict[str, Any]) -> str:
    """Render a ``BreakingChangeReport`` dict as a self-contained HTML document."""
    registry = report.get("evidence_registry") or {}
    findings = report.get("potential_breaking_changes") or []
    total_callers = sum(len(f.get("affected_callers") or []) for f in findings)
    impacted_files = {
        str(c.get("caller_file") or "")
        for f in findings
        for c in (f.get("affected_callers") or [])
        if c.get("caller_file")
    }
    high_count = sum(1 for f in findings if str(f.get("severity", "")).lower() == "high")

    out: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Athena breaking-change report</title>",
        f"<style>{_CSS}</style></head><body><div class=\"wrap\">",
        '<header class="hero">',
        "<h1>Athena breaking-change report</h1>",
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
        f'<div class="kpi {"danger" if findings else ""}"><div class="num">{len(findings)}</div><div class="lbl">Breaking Findings</div></div>'
        f'<div class="kpi {"danger" if total_callers else ""}"><div class="num">{total_callers}</div><div class="lbl">Broken Callers</div></div>'
        f'<div class="kpi {"warn" if impacted_files else ""}"><div class="num">{len(impacted_files)}</div><div class="lbl">Impacted Files</div></div>'
        f'<div class="kpi {"danger" if high_count else ""}"><div class="num">{high_count}</div><div class="lbl">High Severity</div></div>'
        "</div>"
    )
    out.append(f'<p class="notice">{_e(report.get("epistemic_notice"))}</p>')

    blast_svg = _render_blast_radius_svg(findings)
    if blast_svg:
        out.append(blast_svg)

    out.append(f"<h2>Potential breaking changes: {len(findings)}</h2>")
    if not findings:
        out.append('<div class="card"><p>No potential breaking changes detected.</p></div>')
    for f in findings:
        sev = str(f.get("severity", "medium"))
        sev_cls = sev if sev in ("high", "medium", "low") else "medium"
        out.append(f'<section class="finding sev-{sev_cls}">')
        out.append(f"<h3>{_e(f.get('title'))}</h3>")
        out.append(
            f"<p><strong>{_e(sev)}</strong> severity &middot; {_e(f.get('confidence'))} confidence &middot; "
            f"<code>{_e(f.get('file_path'))}</code> &middot; kind <code>{_e(f.get('change_kind'))}</code>"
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
                    f"<tr><td>{_e(c.get('caller_file'))}</td><td>{_e(c.get('line_number'))}</td>"
                    f"<td><code>{_e(c.get('call_snippet'))}</code></td></tr>"
                )
            out.append("</table>")
        out.append("</section>")

    if registry:
        out.append('<div class="card"><h2>Evidence registry</h2><table><tr><th>ID</th><th>File</th><th>Range</th></tr>')
        for eid, entry in registry.items():
            if isinstance(entry, dict):
                rng = f"L{entry.get('start_line', '?')}-L{entry.get('end_line', '?')}"
                out.append(f"<tr><td><code>{_e(eid)}</code></td><td>{_e(entry.get('file_path'))}</td><td>{_e(rng)}</td></tr>")
        out.append("</table></div>")

    out.append("</div></body></html>")
    return "\n".join(out) + "\n"
