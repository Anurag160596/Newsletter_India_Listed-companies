"""Normalise raw Yahoo payloads into a typed :class:`Fundamentals` record, plus
derived quantities (EBIT, invested capital, net cash, payout) the valuation
models need. Everything downstream reads this instead of nested JSON.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Optional

from .datasource import raw


@dataclass
class Fundamentals:
    symbol: str
    name: str = ""
    sector: str = ""
    industry: str = ""
    currency: str = "INR"

    price: Optional[float] = None
    market_cap: Optional[float] = None
    shares_out: Optional[float] = None

    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    price_to_book: Optional[float] = None
    price_to_sales: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    peg: Optional[float] = None
    beta: Optional[float] = None

    eps_trailing: Optional[float] = None
    eps_forward: Optional[float] = None
    book_value_ps: Optional[float] = None
    revenue_ps: Optional[float] = None
    dividend_yield: Optional[float] = None

    roe: Optional[float] = None
    roa: Optional[float] = None
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    profit_margin: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    debt_to_equity: Optional[float] = None      # percent (Yahoo convention)
    current_ratio: Optional[float] = None

    total_revenue: Optional[float] = None
    ebitda: Optional[float] = None
    free_cashflow: Optional[float] = None
    operating_cashflow: Optional[float] = None
    total_cash: Optional[float] = None
    total_debt: Optional[float] = None
    enterprise_value: Optional[float] = None

    target_mean: Optional[float] = None
    target_high: Optional[float] = None
    target_low: Optional[float] = None
    recommendation: Optional[str] = None

    high_52w: Optional[float] = None
    low_52w: Optional[float] = None
    ma_200: Optional[float] = None
    ret_6m: Optional[float] = None

    # -- convenience ------------------------------------------------------
    @property
    def market_cap_cr(self) -> Optional[float]:
        return self.market_cap / 1e7 if self.market_cap else None

    @property
    def growth(self) -> Optional[float]:
        """Best single growth estimate."""
        if self.earnings_growth is not None:
            return self.earnings_growth
        return self.revenue_growth

    @property
    def ebit(self) -> Optional[float]:
        """Operating income (≈ EBIT). Prefer margin×revenue; fall back to EBITDA."""
        if self.operating_margin is not None and self.total_revenue:
            return self.operating_margin * self.total_revenue
        if self.ebitda:
            return self.ebitda * 0.88   # assume ~12% of EBITDA is D&A
        return None

    @property
    def book_equity(self) -> Optional[float]:
        if self.book_value_ps and self.shares_out:
            return self.book_value_ps * self.shares_out
        return None

    @property
    def invested_capital(self) -> Optional[float]:
        be = self.book_equity
        if be is None:
            return None
        return be + (self.total_debt or 0.0)

    @property
    def net_cash(self) -> Optional[float]:
        if self.total_cash is None and self.total_debt is None:
            return None
        return (self.total_cash or 0.0) - (self.total_debt or 0.0)

    @property
    def net_cash_ps(self) -> Optional[float]:
        nc = self.net_cash
        if nc is None or not self.shares_out:
            return None
        return nc / self.shares_out

    @property
    def ev(self) -> Optional[float]:
        if self.enterprise_value:
            return self.enterprise_value
        if self.market_cap is not None:
            return self.market_cap + (self.total_debt or 0.0) - (self.total_cash or 0.0)
        return None

    @property
    def payout_ratio(self) -> Optional[float]:
        if self.dividend_yield and self.price and self.eps_trailing and self.eps_trailing > 0:
            dps = self.dividend_yield * self.price
            return max(0.0, min(dps / self.eps_trailing, 1.0))
        return None


def from_quote_summary(symbol: str, qs: dict) -> Fundamentals:
    price = qs.get("price", {}) or {}
    sd = qs.get("summaryDetail", {}) or {}
    ks = qs.get("defaultKeyStatistics", {}) or {}
    fd = qs.get("financialData", {}) or {}
    prof = qs.get("summaryProfile", {}) or {}

    f = Fundamentals(symbol=symbol)
    f.name = price.get("shortName") or price.get("longName") or ""
    f.sector = prof.get("sector") or ""
    f.industry = prof.get("industry") or ""
    f.currency = price.get("currency") or "INR"

    f.price = raw(fd, "currentPrice") or raw(price, "regularMarketPrice")
    f.market_cap = raw(price, "marketCap") or raw(sd, "marketCap")
    f.shares_out = raw(ks, "sharesOutstanding")

    f.trailing_pe = raw(sd, "trailingPE")
    f.forward_pe = raw(sd, "forwardPE") or raw(ks, "forwardPE")
    f.price_to_book = raw(ks, "priceToBook")
    f.price_to_sales = raw(sd, "priceToSalesTrailing12Months")
    f.ev_to_ebitda = raw(ks, "enterpriseToEbitda")
    f.peg = raw(ks, "pegRatio")
    f.beta = raw(sd, "beta") or raw(ks, "beta")

    f.eps_trailing = raw(ks, "trailingEps") or raw(sd, "trailingEps")
    f.eps_forward = raw(ks, "forwardEps")
    f.book_value_ps = raw(ks, "bookValue")
    f.revenue_ps = raw(fd, "revenuePerShare")
    f.dividend_yield = raw(sd, "dividendYield")
    if f.dividend_yield and f.dividend_yield > 1:
        f.dividend_yield /= 100.0

    f.roe = raw(fd, "returnOnEquity")
    f.roa = raw(fd, "returnOnAssets")
    f.gross_margin = raw(fd, "grossMargins")
    f.operating_margin = raw(fd, "operatingMargins")
    f.profit_margin = raw(fd, "profitMargins")
    f.revenue_growth = raw(fd, "revenueGrowth")
    f.earnings_growth = raw(fd, "earningsGrowth") or raw(ks, "earningsQuarterlyGrowth")
    f.debt_to_equity = raw(fd, "debtToEquity")
    f.current_ratio = raw(fd, "currentRatio")

    f.total_revenue = raw(fd, "totalRevenue")
    f.ebitda = raw(fd, "ebitda")
    f.free_cashflow = raw(fd, "freeCashflow")
    f.operating_cashflow = raw(fd, "operatingCashflow")
    f.total_cash = raw(fd, "totalCash")
    f.total_debt = raw(fd, "totalDebt")
    f.enterprise_value = raw(ks, "enterpriseValue")

    f.target_mean = raw(fd, "targetMeanPrice")
    f.target_high = raw(fd, "targetHighPrice")
    f.target_low = raw(fd, "targetLowPrice")
    f.recommendation = fd.get("recommendationKey")
    return f


def enrich_with_chart(f: Fundamentals, chart: Optional[dict]) -> Fundamentals:
    if not chart:
        return f
    try:
        closes = [c for c in chart["indicators"]["quote"][0]["close"] if c is not None]
    except (KeyError, IndexError, TypeError):
        return f
    if not closes:
        return f
    f.high_52w = max(closes)
    f.low_52w = min(closes)
    f.ma_200 = statistics.fmean(closes[-200:]) if len(closes) >= 200 else statistics.fmean(closes)
    if len(closes) >= 126:
        past = closes[-126]
        if past:
            f.ret_6m = closes[-1] / past - 1
    return f
