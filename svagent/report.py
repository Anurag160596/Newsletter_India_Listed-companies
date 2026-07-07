"""CSV export of the full scored table (for your own filtering/backtesting)."""
from __future__ import annotations

import csv
import os
from typing import Optional

from .agent import Analysis


def _f(x: Optional[float], pct: bool = False, dp: int = 2) -> str:
    if x is None:
        return ""
    return f"{x*100:.1f}%" if pct else f"{x:.{dp}f}"


def write_csv(results: list[Analysis], path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cols = [
        "rank", "symbol", "name", "sector", "exchanges", "approach", "price",
        "market_cap_cr", "composite", "upside", "analyst_upside",
        "blended_fair_value", "trailing_pe", "roe", "roic_minus_wacc",
        "earnings_yield", "implied_growth", "debt_to_equity", "quality",
        "solvency", "momentum", "magic_formula", "piotroski",
        "margin_of_safety", "recommendation", "thesis",
    ]
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for i, r in enumerate(results, 1):
            f, v, s = r.fundamentals, r.valuation, r.scorecard
            d = v.diagnostics
            w.writerow([
                i, f.symbol, f.name, f.sector, r.listing.exchanges, v.approach,
                _f(f.price), _f(f.market_cap_cr, dp=0), _f(s.composite, dp=3),
                _f(v.upside, pct=True), _f(v.analyst_upside, pct=True),
                _f(v.blended_fair_value), _f(f.trailing_pe), _f(f.roe, pct=True),
                _f(d.get("roic_minus_wacc"), pct=True), _f(d.get("earnings_yield"), pct=True),
                _f(d.get("implied_growth"), pct=True), _f(f.debt_to_equity, dp=0),
                _f(s.quality, dp=3), _f(s.solvency, dp=3), _f(s.momentum, dp=3),
                _f(s.magic_formula, dp=3), s.piotroski,
                "yes" if v.margin_of_safety_ok else "no",
                f.recommendation or "", s.thesis,
            ])
