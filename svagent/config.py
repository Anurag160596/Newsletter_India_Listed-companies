"""Central, auditable configuration for the valuation engine.

Every macro assumption, model weight and screening gate lives here so the
analysis is transparent and tunable to a mandate. India-market defaults, 2026.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Sectors whose earnings are cyclical/commodity-driven — a single trailing PE or
# a naive FCF-DCF flatters them at the top of a cycle. These get normalised
# (through-cycle) earnings treatment.
CYCLICAL_SECTORS = {
    "Basic Materials", "Energy", "Industrials",
}

# Financials cannot be valued on EV/EBITDA or FCFF (no meaningful EV / capex);
# they are valued on P/B, residual income and the dividend-discount model.
FINANCIAL_SECTORS = {
    "Financial Services", "Financial", "Real Estate",
}


@dataclass
class Config:
    # ---- Market / macro assumptions (India) -----------------------------
    risk_free_rate: float = 0.070       # India 10Y G-Sec (~7%)
    equity_risk_premium: float = 0.055  # Damodaran India ERP (~5.5%)
    default_beta: float = 1.0
    terminal_growth: float = 0.05       # long-run nominal growth (~nominal GDP)
    tax_rate: float = 0.25              # India effective corporate tax (~25%)
    graham_aaa_yield: float = 0.072     # AAA corporate yield for Graham revised
    credit_spread_base: float = 0.020   # baseline cost-of-debt spread over risk-free
    credit_spread_max: float = 0.060    # extra spread scaled by leverage

    # ---- DCF controls ---------------------------------------------------
    dcf_years: int = 10
    dcf_high_growth_cap: float = 0.20
    dcf_growth_fade: float = 0.85
    reverse_dcf_overvalued_growth: float = 0.18  # implied g above this => priced for perfection

    # ---- Valuation blending & margin of safety --------------------------
    # Weights per intrinsic-value method. Methods absent for a name are simply
    # dropped and the remaining weights renormalise.
    method_weights: dict = field(default_factory=lambda: {
        "fcff_dcf": 0.20,          # enterprise DCF at WACC
        "fcfe_dcf": 0.12,          # equity DCF at cost of equity
        "residual_income": 0.12,   # excess-return model (key for financials)
        "relative_sector_pe": 0.12,
        "ev_ebitda": 0.10,
        "ev_sales": 0.04,
        "justified_pb": 0.08,
        "graham_revised": 0.06,
        "h_model_ddm": 0.06,
        "owner_earnings": 0.05,
        "peg_fair_value": 0.03,
        "analyst_target": 0.02,
    })
    # Method weights used for FINANCIAL_SECTORS (no EV-based or FCFF methods).
    financial_method_weights: dict = field(default_factory=lambda: {
        "residual_income": 0.34,
        "justified_pb": 0.24,
        "h_model_ddm": 0.16,
        "relative_sector_pe": 0.14,
        "graham_revised": 0.06,
        "analyst_target": 0.06,
    })
    margin_of_safety: float = 0.25

    # ---- Composite opportunity score weights ----------------------------
    score_weights: dict = field(default_factory=lambda: {
        "upside": 0.40,
        "quality": 0.22,
        "solvency": 0.13,
        "momentum": 0.10,
        "magic_formula": 0.15,   # Greenblatt: cheap + high return on capital
    })

    # ---- Screening gates ------------------------------------------------
    min_market_cap_cr: float = 500.0
    max_debt_to_equity: float = 300.0
    require_positive_earnings: bool = True

    # ---- Data-fetch behaviour ------------------------------------------
    request_min_interval: float = 0.20
    max_workers: int = 6
    request_retries: int = 4
    cache_ttl_hours: float = 20.0
    fetch_statements: bool = False       # enable to attempt Altman/NCAV (data-optional)
    exchange_suffix: dict = field(default_factory=lambda: {"NSE": ".NS", "BSE": ".BO"})


DEFAULT = Config()
