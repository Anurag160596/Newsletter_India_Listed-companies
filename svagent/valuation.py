"""Intrinsic-value models — the analytical core.

A dozen independent methods, each a few transparent lines, blended and
cross-checked. No single model is trusted alone. Sector context (median PE,
EV/EBITDA, EV/Sales, profit margin) is computed across the scanned universe and
injected so every name is judged against its own peers.

Method families
  Cash-flow      : FCFF enterprise DCF (WACC), FCFE equity DCF, owner earnings
  Excess-return  : residual income (RIM), justified P/B, ROIC-vs-WACC / EVA
  Relative       : sector PE, EV/EBITDA, EV/Sales, PEG
  Dividend       : H-model (two-stage) DDM
  Graham         : revised intrinsic value, Graham number (floor)
  Diagnostics    : reverse DCF (implied growth), Magic Formula, net-net proxy
  Data-optional  : Altman Z, Beneish M (activate when statements are supplied)

See docs/VALUATION_BEST_PRACTICES.md for the reasoning and sources.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from .config import Config, CYCLICAL_SECTORS, FINANCIAL_SECTORS
from .fundamentals import Fundamentals


@dataclass
class ValuationResult:
    fair_values: dict = field(default_factory=dict)     # method -> fair value / share
    diagnostics: dict = field(default_factory=dict)     # non-price signals
    blended_fair_value: Optional[float] = None
    upside: Optional[float] = None
    analyst_upside: Optional[float] = None
    margin_of_safety_ok: bool = False
    approach: str = "standard"                           # or "financial"
    notes: list = field(default_factory=list)


# ==========================================================================
# Discount rates
# ==========================================================================
def cost_of_equity(f: Fundamentals, cfg: Config) -> float:
    beta = f.beta if (f.beta and f.beta > 0) else cfg.default_beta
    beta = min(max(beta, 0.5), 2.0)
    return cfg.risk_free_rate + beta * cfg.equity_risk_premium


def cost_of_debt(f: Fundamentals, cfg: Config) -> float:
    """Synthetic pre-tax cost of debt: risk-free + a leverage-scaled spread."""
    de = f.debt_to_equity if f.debt_to_equity is not None else 50.0
    lev = min(max(de / 200.0, 0.0), 1.0)      # 0 at no debt, 1 at 200% D/E
    spread = cfg.credit_spread_base + cfg.credit_spread_max * lev
    return cfg.risk_free_rate + spread


def wacc(f: Fundamentals, cfg: Config) -> float:
    re = cost_of_equity(f, cfg)
    e = f.market_cap or 0.0
    d = f.total_debt or 0.0
    v = e + d
    if v <= 0:
        return re
    rd_at = cost_of_debt(f, cfg) * (1 - cfg.tax_rate)
    w = (e / v) * re + (d / v) * rd_at
    return max(w, cfg.terminal_growth + 0.02)  # keep terminal well-defined


# ==========================================================================
# Effective (through-cycle) EPS for cyclicals
# ==========================================================================
def effective_eps(f: Fundamentals, sector_profit_margin: Optional[float]) -> Optional[float]:
    """For cyclical sectors, normalise EPS to a through-cycle margin so we don't
    capitalise peak-of-cycle earnings. Otherwise return trailing EPS."""
    if f.sector in CYCLICAL_SECTORS and sector_profit_margin and f.revenue_ps:
        # through-cycle margin = the more conservative of current vs sector median
        cur = f.profit_margin if f.profit_margin is not None else sector_profit_margin
        norm_margin = min(cur, sector_profit_margin)
        return f.revenue_ps * norm_margin
    return f.eps_trailing


# ==========================================================================
# 1. FCFF enterprise DCF (discounted at WACC)
# ==========================================================================
def fcff_dcf(f: Fundamentals, cfg: Config) -> Optional[float]:
    shares = f.shares_out
    if not shares or shares <= 0:
        return None
    # FCFF ≈ levered FCF + after-tax interest (unlever the cash flow)
    if f.free_cashflow and f.free_cashflow > 0:
        interest = (f.total_debt or 0.0) * cost_of_debt(f, cfg)
        fcff = f.free_cashflow + interest * (1 - cfg.tax_rate)
    elif f.ebit and f.ebit > 0:
        fcff = f.ebit * (1 - cfg.tax_rate)      # NOPAT proxy when FCF missing
    else:
        return None

    r = wacc(f, cfg)
    g_term = cfg.terminal_growth
    g0 = f.growth if f.growth is not None else g_term
    g0 = max(min(g0, cfg.dcf_high_growth_cap), -0.05)
    if f.sector in CYCLICAL_SECTORS:
        g0 = min(g0, g_term)                    # don't extrapolate cyclical peaks

    pv, cf, g = 0.0, fcff, g0
    for yr in range(1, cfg.dcf_years + 1):
        cf *= (1 + g)
        pv += cf / (1 + r) ** yr
        g = g_term + (g - g_term) * cfg.dcf_growth_fade
    terminal = cf * (1 + g_term) / (r - g_term)
    ev = pv + terminal / (1 + r) ** cfg.dcf_years
    equity = ev + (f.net_cash or 0.0)           # EV -> equity: add net cash
    return equity / shares if equity > 0 else None


# ==========================================================================
# 2. FCFE equity DCF (discounted at cost of equity)
# ==========================================================================
def fcfe_dcf(f: Fundamentals, cfg: Config) -> Optional[float]:
    fcf, shares = f.free_cashflow, f.shares_out
    if not fcf or not shares or shares <= 0 or fcf <= 0:
        return None
    r = cost_of_equity(f, cfg)
    g_term = cfg.terminal_growth
    if r <= g_term:
        r = g_term + 0.02
    g0 = f.growth if f.growth is not None else g_term
    g0 = max(min(g0, cfg.dcf_high_growth_cap), -0.05)
    if f.sector in CYCLICAL_SECTORS:
        g0 = min(g0, g_term)

    pv, cf, g = 0.0, fcf / shares, g0
    for yr in range(1, cfg.dcf_years + 1):
        cf *= (1 + g)
        pv += cf / (1 + r) ** yr
        g = g_term + (g - g_term) * cfg.dcf_growth_fade
    pv += (cf * (1 + g_term) / (r - g_term)) / (1 + r) ** cfg.dcf_years
    return pv if pv > 0 else None


# ==========================================================================
# 3. Residual income model (two-stage) — excess return over cost of equity
# ==========================================================================
def residual_income(f: Fundamentals, cfg: Config) -> Optional[float]:
    bvps, roe = f.book_value_ps, f.roe
    if not bvps or bvps <= 0 or roe is None:
        return None
    re = cost_of_equity(f, cfg)
    retention = 1 - (f.payout_ratio if f.payout_ratio is not None else 0.4)
    # Sustainable growth, held strictly below Re so the terminal stays stable.
    g = max(min(roe * retention, cfg.dcf_high_growth_cap, re - 0.02), 0.0)

    value, book = bvps, bvps
    for yr in range(1, cfg.dcf_years + 1):
        ri = (roe - re) * book                 # excess return on opening book
        value += ri / (1 + re) ** yr
        book *= (1 + g)
    # terminal residual income with modest persistence, fading as ROE -> Re
    ri_term = (roe - re) * book
    if re - g > 0.01:
        value += (ri_term * 0.5) / (re - g) / (1 + re) ** cfg.dcf_years
    return value if value > 0 else None


# ==========================================================================
# 4. Justified P/B (closed form):  P/B* = (ROE - g) / (r - g)
# ==========================================================================
def justified_pb(f: Fundamentals, cfg: Config) -> Optional[float]:
    bvps, roe = f.book_value_ps, f.roe
    if not bvps or bvps <= 0 or roe is None:
        return None
    re = cost_of_equity(f, cfg)
    retention = 1 - (f.payout_ratio if f.payout_ratio is not None else 0.4)
    g = max(min(roe * retention, re - 0.01), 0.0)
    if re <= g:
        return None
    pb = (roe - g) / (re - g)
    pb = max(min(pb, 12.0), 0.2)               # sanity clamp
    return pb * bvps


# ==========================================================================
# 5. Relative valuation vs sector median PE
# ==========================================================================
def relative_sector_pe(f: Fundamentals, sector_median_pe: Optional[float],
                       eps: Optional[float]) -> Optional[float]:
    if not sector_median_pe or not eps or eps <= 0:
        return None
    fair_pe = max(min(sector_median_pe, 60.0), 5.0)
    return fair_pe * eps


# ==========================================================================
# 6/7. EV/EBITDA and EV/Sales fair value (enterprise multiples)
# ==========================================================================
def ev_ebitda_value(f: Fundamentals, sector_median: Optional[float]) -> Optional[float]:
    if f.sector in FINANCIAL_SECTORS:
        return None                            # EV/EBITDA is meaningless for banks
    if not sector_median or not f.ebitda or f.ebitda <= 0 or not f.shares_out:
        return None
    mult = max(min(sector_median, 30.0), 3.0)
    ev = mult * f.ebitda
    equity = ev + (f.net_cash or 0.0)
    return equity / f.shares_out if equity > 0 else None


def ev_sales_value(f: Fundamentals, sector_median: Optional[float]) -> Optional[float]:
    if f.sector in FINANCIAL_SECTORS:
        return None
    if not sector_median or not f.total_revenue or f.total_revenue <= 0 or not f.shares_out:
        return None
    mult = max(min(sector_median, 15.0), 0.3)
    ev = mult * f.total_revenue
    equity = ev + (f.net_cash or 0.0)
    return equity / f.shares_out if equity > 0 else None


# ==========================================================================
# 8. Graham revised:  V = EPS * (8.5 + 2g) * 4.4 / Y
# ==========================================================================
def graham_revised(f: Fundamentals, cfg: Config, eps: Optional[float]) -> Optional[float]:
    eps = eps or f.eps_forward or f.eps_trailing
    if not eps or eps <= 0:
        return None
    g = f.growth or 0.0
    g_pct = max(min(g * 100.0, 20.0), 0.0)
    y = cfg.graham_aaa_yield * 100.0
    return eps * (8.5 + 2.0 * g_pct) * 4.4 / y


def graham_number(f: Fundamentals) -> Optional[float]:
    if not f.eps_trailing or not f.book_value_ps:
        return None
    if f.eps_trailing <= 0 or f.book_value_ps <= 0:
        return None
    return math.sqrt(22.5 * f.eps_trailing * f.book_value_ps)


# ==========================================================================
# 9. H-model (two-stage) dividend discount
# ==========================================================================
def h_model_ddm(f: Fundamentals, cfg: Config) -> Optional[float]:
    if not f.dividend_yield or not f.price or f.dividend_yield <= 0:
        return None
    d0 = f.dividend_yield * f.price
    re = cost_of_equity(f, cfg)
    g_long = cfg.terminal_growth
    g_short = f.growth if f.growth is not None else g_long
    g_short = max(min(g_short, cfg.dcf_high_growth_cap), g_long)
    if re <= g_long:
        return None
    H = cfg.dcf_years / 2.0                     # half the high-growth period
    return d0 * ((1 + g_long) + H * (g_short - g_long)) / (re - g_long)


# ==========================================================================
# 10. Owner earnings (Buffett) — capitalise FCF at cost of equity
# ==========================================================================
def owner_earnings(f: Fundamentals, cfg: Config) -> Optional[float]:
    if not f.free_cashflow or f.free_cashflow <= 0 or not f.shares_out:
        return None
    oe_ps = f.free_cashflow / f.shares_out
    re = cost_of_equity(f, cfg)
    g = min(f.growth or 0.0, cfg.terminal_growth)
    if re <= g:
        return None
    return oe_ps * (1 + g) / (re - g)


# ==========================================================================
# 11. PEG fair value
# ==========================================================================
def peg_fair_value(f: Fundamentals, eps: Optional[float]) -> Optional[float]:
    eps = eps or f.eps_trailing
    g = f.growth
    if not eps or eps <= 0 or g is None or g <= 0:
        return None
    return min(g * 100.0, 40.0) * eps


# ==========================================================================
# Diagnostics (signals, not fair values)
# ==========================================================================
def reverse_dcf_implied_growth(f: Fundamentals, cfg: Config) -> Optional[float]:
    """Solve for the near-term growth the current price implies (FCFE-DCF).
    A high implied growth for a mature firm = priced for perfection."""
    if not f.free_cashflow or f.free_cashflow <= 0 or not f.shares_out or not f.price:
        return None
    r = cost_of_equity(f, cfg)
    g_term = cfg.terminal_growth
    if r <= g_term:
        r = g_term + 0.02
    fcf_ps = f.free_cashflow / f.shares_out

    def price_at(g0: float) -> float:
        pv, cf, g = 0.0, fcf_ps, g0
        for yr in range(1, cfg.dcf_years + 1):
            cf *= (1 + g)
            pv += cf / (1 + r) ** yr
            g = g_term + (g - g_term) * cfg.dcf_growth_fade
        return pv + (cf * (1 + g_term) / (r - g_term)) / (1 + r) ** cfg.dcf_years

    lo, hi = -0.10, 0.60
    if price_at(lo) > f.price:
        return lo
    if price_at(hi) < f.price:
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        if price_at(mid) < f.price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def magic_formula_metrics(f: Fundamentals, cfg: Config) -> dict:
    """Greenblatt: earnings yield (EBIT/EV) and return on capital (ROIC)."""
    out = {}
    if f.ebit and f.ev and f.ev > 0:
        out["earnings_yield"] = f.ebit / f.ev
    ic = f.invested_capital
    if f.ebit and ic and ic > 0:
        out["roic"] = f.ebit * (1 - cfg.tax_rate) / ic
    return out


def roic_vs_wacc(f: Fundamentals, cfg: Config) -> Optional[float]:
    """Economic-profit spread: value is created only when ROIC > WACC."""
    ic = f.invested_capital
    if not f.ebit or not ic or ic <= 0:
        return None
    roic = f.ebit * (1 - cfg.tax_rate) / ic
    return roic - wacc(f, cfg)


def net_net_proxy(f: Fundamentals) -> Optional[dict]:
    """Graham net-net proxy from summary data (net cash per share).

    True NCAV needs current assets minus total liabilities from the balance
    sheet, which this data source no longer exposes; this reports the stricter
    net-cash floor instead and flags genuine net-cash bargains.
    """
    ncps = f.net_cash_ps
    if ncps is None or not f.price:
        return None
    return {"net_cash_ps": ncps, "is_net_cash_bargain": f.price < ncps}


# --- data-optional models (activate only when statement inputs are supplied) --
def altman_z(stmts: Optional[dict]) -> Optional[float]:
    """Altman Z''-score (EM/non-manufacturing variant). Needs balance-sheet and
    income-statement line items; returns None when they aren't available."""
    if not stmts:
        return None
    try:
        ta = stmts["total_assets"]
        wc = stmts["current_assets"] - stmts["current_liabilities"]
        z = (6.56 * (wc / ta)
             + 3.26 * (stmts["retained_earnings"] / ta)
             + 6.72 * (stmts["ebit"] / ta)
             + 1.05 * (stmts["book_equity"] / stmts["total_liabilities"]))
        return 3.25 + z
    except (KeyError, ZeroDivisionError, TypeError):
        return None


def beneish_m(stmts_now: Optional[dict], stmts_prev: Optional[dict]) -> Optional[float]:
    """Beneish M-score (earnings-manipulation signal). Needs two years of eight
    line items; returns None when they aren't available."""
    if not stmts_now or not stmts_prev:
        return None
    # Real implementation requires DSRI, GMI, AQI, SGI, DEPI, SGAI, LVGI, TATA.
    # Left as an activation point: the pipeline supplies None today.
    return None


# ==========================================================================
# Blend everything into one intrinsic value + upside
# ==========================================================================
def value_stock(f: Fundamentals, cfg: Config,
                sector: Optional[dict] = None) -> ValuationResult:
    sector = sector or {}
    res = ValuationResult()
    is_financial = f.sector in FINANCIAL_SECTORS
    res.approach = "financial" if is_financial else "standard"

    eps = effective_eps(f, sector.get("profit_margin"))
    if f.sector in CYCLICAL_SECTORS and eps and f.eps_trailing and eps != f.eps_trailing:
        res.diagnostics["normalized_eps"] = round(eps, 2)

    methods = {
        "fcff_dcf": fcff_dcf(f, cfg),
        "fcfe_dcf": fcfe_dcf(f, cfg),
        "residual_income": residual_income(f, cfg),
        "justified_pb": justified_pb(f, cfg),
        "relative_sector_pe": relative_sector_pe(f, sector.get("pe"), eps),
        "ev_ebitda": ev_ebitda_value(f, sector.get("ev_ebitda")),
        "ev_sales": ev_sales_value(f, sector.get("ev_sales")),
        "graham_revised": graham_revised(f, cfg, eps),
        "h_model_ddm": h_model_ddm(f, cfg),
        "owner_earnings": owner_earnings(f, cfg),
        "peg_fair_value": peg_fair_value(f, eps),
        "analyst_target": f.target_mean,
    }
    weights = cfg.financial_method_weights if is_financial else cfg.method_weights

    # Defensive sanity band: discard any model whose output is an implausible
    # multiple of price (a numerical blow-up), so no single method distorts the blend.
    price = f.price or 0.0
    def _sane(x):
        return x and x > 0 and (price <= 0 or x <= 15 * price)

    num = den = 0.0
    for name, val in methods.items():
        w = weights.get(name, 0.0)
        if _sane(val) and w > 0:           # only weighted, plausible methods feed the blend
            res.fair_values[name] = round(val, 2)
            num += w * val
            den += w

    gn = graham_number(f)
    if gn:
        res.diagnostics["graham_number"] = round(gn, 2)

    if den > 0:
        res.blended_fair_value = round(num / den, 2)
        if f.price and f.price > 0:
            res.upside = res.blended_fair_value / f.price - 1
            res.margin_of_safety_ok = res.upside >= cfg.margin_of_safety
    if f.target_mean and f.price and f.price > 0:
        res.analyst_upside = f.target_mean / f.price - 1

    # diagnostics
    ig = reverse_dcf_implied_growth(f, cfg)
    if ig is not None:
        res.diagnostics["implied_growth"] = round(ig, 4)
        if ig > cfg.reverse_dcf_overvalued_growth:
            res.notes.append(f"reverse-DCF: price implies {ig*100:.0f}% growth "
                             f"(priced for perfection)")
    spread = roic_vs_wacc(f, cfg)
    if spread is not None:
        res.diagnostics["roic_minus_wacc"] = round(spread, 4)
    mf = magic_formula_metrics(f, cfg)
    res.diagnostics.update({k: round(v, 4) for k, v in mf.items()})
    nn = net_net_proxy(f)
    if nn and nn["is_net_cash_bargain"]:
        res.notes.append("trades below net cash per share (deep-value flag)")

    if len([v for v in methods.values() if v]) < 3:
        res.notes.append("thin coverage: fewer than 3 valuation methods available")
    if res.upside and res.upside > 2.0:
        res.notes.append("extreme upside (>200%) — screening flag, verify inputs")
    return res
