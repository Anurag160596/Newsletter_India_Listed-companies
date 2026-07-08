"""Quality, health, Magic-Formula and composite-opportunity scoring.

Upside alone ranks value traps first, so the composite blends upside with
quality, solvency, momentum and Greenblatt's Magic Formula (cheap + high return
on capital), behind hard screening gates. Financials are handled on their own
terms (leverage is their business model, not a red flag).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config, FINANCIAL_SECTORS
from .fundamentals import Fundamentals
from .valuation import ValuationResult


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


@dataclass
class ScoreCard:
    investable: bool = True
    reasons_excluded: list = field(default_factory=list)
    quality: float = 0.0
    solvency: float = 0.0
    momentum: float = 0.0
    upside_score: float = 0.0
    magic_formula: float = 0.5      # cross-universe percentile (set by agent)
    piotroski: int = 0
    composite: float = 0.0
    thesis: str = ""


def piotroski_subset(f: Fundamentals) -> int:
    pts = 0
    if f.roa and f.roa > 0:                                pts += 1
    if f.operating_cashflow and f.operating_cashflow > 0:  pts += 1
    if (f.operating_cashflow and f.profit_margin and f.total_revenue
            and f.operating_cashflow > f.profit_margin * f.total_revenue):
        pts += 1
    if f.current_ratio and f.current_ratio > 1.0:          pts += 1
    if f.debt_to_equity is not None and f.debt_to_equity < 100:  pts += 1
    if f.gross_margin and f.gross_margin > 0.20:           pts += 1
    if f.revenue_growth and f.revenue_growth > 0:          pts += 1
    return pts


def quality_score(f: Fundamentals) -> float:
    parts = []
    if f.roe is not None:
        parts.append(_clip(f.roe / 0.25))
    if f.operating_margin is not None:
        parts.append(_clip(f.operating_margin / 0.25))
    if f.profit_margin is not None:
        parts.append(_clip(f.profit_margin / 0.18))
    parts.append(piotroski_subset(f) / 7.0)
    return sum(parts) / len(parts) if parts else 0.0


def solvency_score(f: Fundamentals) -> float:
    if f.sector in FINANCIAL_SECTORS:
        # Banks/NBFCs run high leverage by design; judge on liquidity/coverage
        # proxies rather than D/E. Neutral-to-positive baseline.
        base = 0.6
        if f.current_ratio is not None:
            base = _clip((f.current_ratio - 0.5) / 1.5)
        return _clip(0.5 * base + 0.5 * 0.6)
    parts = []
    if f.debt_to_equity is not None:
        parts.append(_clip(1 - f.debt_to_equity / 200.0))
    if f.current_ratio is not None:
        parts.append(_clip((f.current_ratio - 0.5) / 1.5))
    if f.total_cash is not None and f.total_debt is not None:
        net = f.total_cash - f.total_debt
        denom = abs(f.total_debt) or (f.total_cash or 1)
        parts.append(_clip(0.5 + 0.5 * (net / denom)))
    return sum(parts) / len(parts) if parts else 0.5


def momentum_score(f: Fundamentals) -> float:
    parts = []
    if f.price and f.ma_200 and f.ma_200 > 0:
        parts.append(_clip(0.5 + (f.price / f.ma_200 - 1) * 2))
    if f.price and f.high_52w and f.low_52w and f.high_52w > f.low_52w:
        parts.append(_clip((f.price - f.low_52w) / (f.high_52w - f.low_52w)))
    if f.ret_6m is not None:
        parts.append(_clip(0.5 + f.ret_6m))
    return sum(parts) / len(parts) if parts else 0.5


def upside_to_score(val: ValuationResult) -> float:
    ups = []
    if val.upside is not None:
        ups.append(val.upside)
    if val.analyst_upside is not None:
        ups.append(val.analyst_upside * 0.7)
    if not ups:
        return 0.0
    return _clip((sum(ups) / len(ups)) / 0.5)


def screen(f: Fundamentals, cfg: Config) -> list[str]:
    reasons = []
    if f.price is None or f.price <= 0:
        reasons.append("no price")
    if f.market_cap_cr is not None and f.market_cap_cr < cfg.min_market_cap_cr:
        reasons.append(f"market cap < ₹{cfg.min_market_cap_cr:.0f}cr")
    if cfg.require_positive_earnings and (f.eps_trailing is None or f.eps_trailing <= 0):
        reasons.append("no positive trailing earnings")
    # Leverage gate does not apply to financials (leverage is their model).
    if (f.sector not in FINANCIAL_SECTORS and f.debt_to_equity is not None
            and f.debt_to_equity > cfg.max_debt_to_equity):
        reasons.append(f"debt/equity > {cfg.max_debt_to_equity:.0f}%")
    return reasons


def score_stock(f: Fundamentals, val: ValuationResult, cfg: Config,
                magic_score: float = 0.5) -> ScoreCard:
    sc = ScoreCard()
    sc.reasons_excluded = screen(f, cfg)
    sc.investable = not sc.reasons_excluded

    sc.piotroski = piotroski_subset(f)
    sc.quality = quality_score(f)
    sc.solvency = solvency_score(f)
    sc.momentum = momentum_score(f)
    sc.upside_score = upside_to_score(val)
    sc.magic_formula = magic_score

    w = cfg.score_weights
    sc.composite = (
        w["upside"] * sc.upside_score
        + w["quality"] * sc.quality
        + w["solvency"] * sc.solvency
        + w["momentum"] * sc.momentum
        + w["magic_formula"] * sc.magic_formula
    )
    sc.thesis = _thesis(f, val, sc)
    return sc


def _thesis(f: Fundamentals, val: ValuationResult, sc: ScoreCard) -> str:
    bits = []
    if val.upside is not None:
        bits.append(f"{val.upside*100:+.0f}% to intrinsic")
    if val.analyst_upside is not None:
        bits.append(f"{val.analyst_upside*100:+.0f}% to target")
    if f.roe is not None:
        bits.append(f"ROE {f.roe*100:.0f}%")
    spread = val.diagnostics.get("roic_minus_wacc")
    if spread is not None:
        bits.append(f"ROIC−WACC {spread*100:+.0f}pp")
    if f.trailing_pe:
        bits.append(f"PE {f.trailing_pe:.1f}")
    bits.append(f"quality {sc.quality*100:.0f}")
    return " · ".join(bits)
