"""Render ranked analyses into a research newsletter (Markdown + standalone HTML).

The newsletter is the product: a periodic briefing on where the best
risk-adjusted upside sits across India's listed universe, with a transparent
thesis for each pick and a "priced-for-perfection" watch-list.
"""
from __future__ import annotations

import os
from datetime import date
from html import escape
from typing import Optional

from .agent import Analysis

_METHOD_LABELS = {
    "fcff_dcf": "FCFF DCF (WACC)", "fcfe_dcf": "FCFE DCF", "residual_income": "Residual income",
    "justified_pb": "Justified P/B", "relative_sector_pe": "Sector PE", "ev_ebitda": "EV/EBITDA",
    "ev_sales": "EV/Sales", "graham_revised": "Graham revised", "h_model_ddm": "H-model DDM",
    "owner_earnings": "Owner earnings", "peg_fair_value": "PEG fair value",
    "analyst_target": "Analyst target",
}


def _pct(x: Optional[float], dp: int = 0) -> str:
    return "—" if x is None else f"{x*100:+.{dp}f}%"


def _num(x: Optional[float], dp: int = 2) -> str:
    return "—" if x is None else f"{x:,.{dp}f}"


def _issue(as_of: Optional[str]) -> str:
    return as_of or date.today().isoformat()


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------
def build_markdown(results: list[Analysis], *, top: int = 25, scanned: int = 0,
                   as_of: Optional[str] = None) -> str:
    issue = _issue(as_of)
    top_list = results[:top]
    L = []
    L.append(f"# 📈 India Listed-Companies — Value Opportunities\n")
    L.append(f"**Issue: {issue}**  ·  _Research newsletter. Not investment advice._\n")
    L.append(f"> Scanned **{scanned}** names · **{len(results)}** investable after "
             f"screens · valued across up to 12 methods. Full methodology in "
             f"`docs/VALUATION_BEST_PRACTICES.md`.\n")

    # This issue's call
    if top_list:
        b = top_list[0]
        L.append(f"## 🏆 Top pick this issue: {b.fundamentals.name} "
                 f"({b.fundamentals.symbol})\n")
        L.append(_pick_block_md(b))

    # Shortlist
    L.append("\n## Ranked shortlist\n")
    L.append("| # | Company | Sector | Price | Upside | Analyst | ROIC−WACC | "
             "Quality | Magic | Score |")
    L.append("|--:|---------|--------|------:|-------:|--------:|----------:|"
             "--------:|------:|------:|")
    for i, r in enumerate(top_list, 1):
        f, v, s = r.fundamentals, r.valuation, r.scorecard
        L.append(
            f"| {i} | **{f.name[:26]}** ({f.symbol}) | {(f.sector or '—')[:15]} | "
            f"{_num(f.price)} | {_pct(v.upside)} | {_pct(v.analyst_upside)} | "
            f"{_pct(v.diagnostics.get('roic_minus_wacc'))} | {s.quality*100:.0f} | "
            f"{s.magic_formula*100:.0f} | {s.composite:.3f} |")

    # Sector leaders
    L.append("\n## Sector leaders\n")
    seen = set()
    L.append("| Sector | Best-ranked name | Upside | Score |")
    L.append("|--------|------------------|-------:|------:|")
    for r in results:
        sec = r.fundamentals.sector or "Other"
        if sec in seen:
            continue
        seen.add(sec)
        L.append(f"| {sec} | {r.fundamentals.name[:28]} ({r.fundamentals.symbol}) | "
                 f"{_pct(r.valuation.upside)} | {r.scorecard.composite:.3f} |")
        if len(seen) >= 10:
            break

    # Watch-outs: priced for perfection
    perfection = [r for r in results
                  if r.valuation.diagnostics.get("implied_growth", 0) > 0.18][:8]
    if perfection:
        L.append("\n## ⚠️ Priced for perfection (reverse-DCF watch-list)\n")
        L.append("_The current price already implies aggressive long-run growth — "
                 "limited margin of safety._\n")
        for r in perfection:
            ig = r.valuation.diagnostics["implied_growth"]
            L.append(f"- **{r.fundamentals.name}** ({r.fundamentals.symbol}): "
                     f"price implies ~{ig*100:.0f}% growth")

    L.append("\n---\n")
    L.append(_methodology_md())
    return "\n".join(L) + "\n"


def _pick_block_md(r: Analysis) -> str:
    f, v, s = r.fundamentals, r.valuation, r.scorecard
    d = v.diagnostics
    out = []
    out.append(f"- **Composite score {s.composite:.3f}**  ·  approach: *{v.approach}*  "
               f"·  {f.sector or '—'} / {f.industry or '—'}")
    out.append(f"- Price **{_num(f.price)} {f.currency}** · market cap "
               f"**₹{_num(f.market_cap_cr, 0)} cr**")
    out.append(f"- Blended intrinsic value **{_num(v.blended_fair_value)}** → "
               f"**upside {_pct(v.upside)}** · analyst target {_num(f.target_mean)} "
               f"({_pct(v.analyst_upside)}, *{f.recommendation or 'n/a'}*)")
    out.append(f"- Margin of safety: {'✅ met' if v.margin_of_safety_ok else '⚠️ not met'} "
               f"· Quality {s.quality*100:.0f} · Solvency {s.solvency*100:.0f} · "
               f"Magic {s.magic_formula*100:.0f} · Piotroski {s.piotroski}/7")
    if d.get("roic_minus_wacc") is not None:
        out.append(f"- Economic profit: **ROIC−WACC {_pct(d['roic_minus_wacc'])}** "
                   f"(value {'created' if d['roic_minus_wacc'] > 0 else 'destroyed'})")
    if d.get("implied_growth") is not None:
        out.append(f"- Reverse-DCF implied growth: {_pct(d['implied_growth'])}")
    out.append("\n  **Fair value by method:**")
    for m, val in v.fair_values.items():
        out.append(f"  - {_METHOD_LABELS.get(m, m)}: {_num(val)}")
    if v.notes:
        out.append("\n  _Notes: " + "; ".join(v.notes) + "_")
    return "\n".join(out)


def _methodology_md() -> str:
    return (
        "### Method\n\n"
        "Every name is valued across up to **12 independent models** — FCFF DCF "
        "(at WACC), FCFE DCF, residual income, justified P/B, sector PE, EV/EBITDA, "
        "EV/Sales, Graham revised, two-stage (H-model) DDM, owner earnings, PEG and "
        "analyst consensus — blended into one intrinsic value. Financials are valued "
        "on P/B + residual income + DDM (not EV/FCFF). Cyclicals use through-cycle "
        "normalised earnings. The composite score weights upside (40%), quality (22%), "
        "solvency (13%), momentum (10%) and Greenblatt's Magic Formula (15%), behind "
        "hard screening gates so value traps don't rank. Reverse-DCF flags names "
        "priced for perfection; ROIC−WACC flags genuine economic-profit creators.\n\n"
        "_Models and benchmarks are estimates from public data; realized returns "
        "depend on execution and future fundamentals. Do your own due diligence._"
    )


# --------------------------------------------------------------------------
# HTML (self-contained, responsive, light/dark aware)
# --------------------------------------------------------------------------
def build_html(results: list[Analysis], *, top: int = 25, scanned: int = 0,
               as_of: Optional[str] = None) -> str:
    issue = _issue(as_of)
    top_list = results[:top]
    rows = []
    for i, r in enumerate(top_list, 1):
        f, v, s = r.fundamentals, r.valuation, r.scorecard
        up = v.upside or 0
        up_cls = "pos" if up > 0 else "neg"
        rows.append(
            f"<tr><td class='rk'>{i}</td>"
            f"<td><b>{escape(f.name[:30])}</b><span class='sym'>{escape(f.symbol)}</span></td>"
            f"<td class='sec'>{escape((f.sector or '—')[:16])}</td>"
            f"<td class='num'>{_num(f.price)}</td>"
            f"<td class='num {up_cls}'>{_pct(v.upside)}</td>"
            f"<td class='num'>{_pct(v.analyst_upside)}</td>"
            f"<td class='num'>{_pct(v.diagnostics.get('roic_minus_wacc'))}</td>"
            f"<td class='num'>{s.quality*100:.0f}</td>"
            f"<td class='num'>{s.magic_formula*100:.0f}</td>"
            f"<td class='num score'>{s.composite:.3f}</td></tr>")

    pick_html = _pick_block_html(top_list[0]) if top_list else ""
    perfection = [r for r in results
                  if r.valuation.diagnostics.get("implied_growth", 0) > 0.18][:8]
    watch = "".join(
        f"<li><b>{escape(r.fundamentals.name)}</b> "
        f"<span class='sym'>{escape(r.fundamentals.symbol)}</span> — implies "
        f"~{r.valuation.diagnostics['implied_growth']*100:.0f}% growth</li>"
        for r in perfection)

    return _HTML_TEMPLATE.format(
        issue=escape(issue), scanned=scanned, investable=len(results),
        pick=pick_html, rows="".join(rows),
        watch=(f"<section class='watch'><h2>⚠️ Priced for perfection</h2>"
               f"<p class='muted'>Price already implies aggressive long-run growth — "
               f"limited margin of safety.</p><ul>{watch}</ul></section>" if watch else ""),
    )


def _pick_block_html(r: Analysis) -> str:
    f, v, s = r.fundamentals, r.valuation, r.scorecard
    d = v.diagnostics
    methods = "".join(
        f"<tr><td>{escape(_METHOD_LABELS.get(m, m))}</td><td class='num'>{_num(val)}</td></tr>"
        for m, val in v.fair_values.items())
    kpis = [
        ("Upside", _pct(v.upside), "pos" if (v.upside or 0) > 0 else "neg"),
        ("Composite", f"{s.composite:.3f}", ""),
        ("ROIC−WACC", _pct(d.get("roic_minus_wacc")), ""),
        ("Quality", f"{s.quality*100:.0f}", ""),
        ("Magic", f"{s.magic_formula*100:.0f}", ""),
        ("Piotroski", f"{s.piotroski}/7", ""),
    ]
    kpi_html = "".join(
        f"<div class='kpi'><span class='kv {cls}'>{val}</span>"
        f"<span class='kl'>{escape(lbl)}</span></div>" for lbl, val, cls in kpis)
    mos = "met ✅" if v.margin_of_safety_ok else "not met ⚠️"
    return (
        f"<div class='pickhead'><h2>🏆 {escape(f.name)} "
        f"<span class='sym'>{escape(f.symbol)}</span></h2>"
        f"<span class='tag'>{escape(v.approach)}</span></div>"
        f"<p class='muted'>{escape(f.sector or '—')} / {escape(f.industry or '—')} · "
        f"₹{_num(f.market_cap_cr, 0)} cr · blended intrinsic value "
        f"<b>{_num(v.blended_fair_value)}</b> vs price {_num(f.price)} · "
        f"margin of safety {mos}</p>"
        f"<div class='kpis'>{kpi_html}</div>"
        f"<table class='methods'><thead><tr><th>Method</th><th class='num'>Fair value</th>"
        f"</tr></thead><tbody>{methods}</tbody></table>")


_HTML_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>India Value Opportunities — {issue}</title>
<style>
  :root {{ --bg:#0b0f14; --card:#131a22; --line:#22303d; --tx:#e7edf3; --mut:#8aa0b2;
           --teal:#2dd4bf; --pos:#34d399; --neg:#f87171; --accent:#38bdf8; }}
  @media (prefers-color-scheme: light) {{
    :root {{ --bg:#f5f7fa; --card:#ffffff; --line:#e2e8f0; --tx:#0f1b26; --mut:#5a6b7b; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--tx);
    font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:28px 18px 64px; }}
  h1 {{ font-size:26px; margin:0 0 4px; }}
  h2 {{ font-size:19px; margin:0; }}
  .muted, .sub {{ color:var(--mut); }}
  .sub {{ margin:0 0 22px; font-size:13.5px; }}
  .num {{ font-variant-numeric:tabular-nums; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; text-align:right; }}
  .pos {{ color:var(--pos); }} .neg {{ color:var(--neg); }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:14px;
    padding:20px; margin:0 0 22px; }}
  .pickhead {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; }}
  .sym {{ color:var(--mut); font-size:12px; font-family:ui-monospace,monospace; margin-left:6px; }}
  .tag {{ background:var(--teal); color:#04211c; font-size:11px; font-weight:700;
    padding:2px 8px; border-radius:20px; text-transform:uppercase; letter-spacing:.04em; }}
  .kpis {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:16px 0; }}
  .kpi {{ background:var(--bg); border:1px solid var(--line); border-radius:10px;
    padding:10px 12px; display:flex; flex-direction:column; }}
  .kv {{ font-size:20px; font-weight:700; font-variant-numeric:tabular-nums; }}
  .kl {{ color:var(--mut); font-size:11px; text-transform:uppercase; letter-spacing:.05em; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  .tblwrap {{ overflow-x:auto; }}
  th, td {{ padding:8px 9px; border-bottom:1px solid var(--line); white-space:nowrap; }}
  th {{ color:var(--mut); font-weight:600; text-align:left; font-size:12px;
    text-transform:uppercase; letter-spacing:.03em; }}
  td.rk {{ color:var(--mut); }} td.sec {{ color:var(--mut); }}
  td.score {{ font-weight:700; color:var(--teal); }}
  .methods {{ margin-top:8px; }} .methods td:first-child {{ color:var(--mut); }}
  .watch ul {{ margin:8px 0 0; padding-left:18px; }} .watch li {{ margin:4px 0; }}
  footer {{ color:var(--mut); font-size:12.5px; border-top:1px solid var(--line);
    padding-top:16px; margin-top:8px; }}
  @media (max-width:520px) {{ .kpis {{ grid-template-columns:repeat(2,1fr); }} h1 {{ font-size:22px; }} }}
</style></head>
<body><div class="wrap">
  <h1>📈 India Listed-Companies — Value Opportunities</h1>
  <p class="sub">Issue {issue} · scanned {scanned} names · {investable} investable after screens · research only, not investment advice</p>
  <div class="card">{pick}</div>
  <h2>Ranked shortlist</h2>
  <div class="card tblwrap"><table>
    <thead><tr><th>#</th><th>Company</th><th>Sector</th><th class="num">Price</th>
      <th class="num">Upside</th><th class="num">Analyst</th><th class="num">ROIC−WACC</th>
      <th class="num">Qual</th><th class="num">Magic</th><th class="num">Score</th></tr></thead>
    <tbody>{rows}</tbody></table></div>
  <div class="card">{watch}</div>
  <footer>
    Valued across up to 12 models (FCFF/FCFE DCF, residual income, justified P/B, sector PE,
    EV/EBITDA, EV/Sales, Graham revised, H-model DDM, owner earnings, PEG, analyst consensus),
    blended; financials on P/B + residual income + DDM; cyclicals through-cycle normalised.
    Composite = upside 40% · quality 22% · solvency 13% · momentum 10% · Magic Formula 15%.
    Estimates from public data; do your own due diligence.
  </footer>
</div></body></html>"""


# --------------------------------------------------------------------------
def write_newsletter(results: list[Analysis], outdir: str, *, top: int = 25,
                     scanned: int = 0, as_of: Optional[str] = None) -> dict:
    os.makedirs(outdir, exist_ok=True)
    md_path = os.path.join(outdir, "newsletter.md")
    html_path = os.path.join(outdir, "newsletter.html")
    with open(md_path, "w") as fh:
        fh.write(build_markdown(results, top=top, scanned=scanned, as_of=as_of))
    with open(html_path, "w") as fh:
        fh.write(build_html(results, top=top, scanned=scanned, as_of=as_of))
    return {"markdown": md_path, "html": html_path}
