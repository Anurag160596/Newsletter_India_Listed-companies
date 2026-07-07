"""Curated liquid watchlists for fast, representative demo runs.

The full 5,000+ universe is supported (``run.py --all``) but slow. This liquid
set (broadly Nifty 50 + Nifty Next 50) spans every major sector for a quick run.
"""
from __future__ import annotations

from .universe import Listing

LIQUID_NSE = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "ITC", "SBIN", "LT",
    "HINDUNILVR", "BAJFINANCE", "BHARTIARTL", "KOTAKBANK", "AXISBANK", "MARUTI",
    "ASIANPAINT", "HCLTECH", "SUNPHARMA", "TATAMOTORS", "TITAN", "ULTRACEMCO",
    "NTPC", "POWERGRID", "NESTLEIND", "WIPRO", "M&M", "TATASTEEL", "JSWSTEEL",
    "ADANIENT", "ADANIPORTS", "COALINDIA", "ONGC", "GRASIM", "HINDALCO",
    "BAJAJFINSV", "TECHM", "INDUSINDBK", "DRREDDY", "CIPLA", "EICHERMOT",
    "BRITANNIA", "HEROMOTOCO", "DIVISLAB", "BPCL", "TATACONSUM", "APOLLOHOSP",
    "SBILIFE", "HDFCLIFE", "BAJAJ-AUTO", "SHRIRAMFIN", "LTIM",
    "DMART", "PIDILITIND", "GODREJCP", "DABUR", "MARICO", "BERGEPAINT",
    "SIEMENS", "HAVELLS", "AMBUJACEM", "SHREECEM", "VEDL", "GAIL", "IOC",
    "DLF", "ADANIGREEN", "ADANIPOWER", "PNB", "BANKBARODA", "CANBK",
    "CHOLAFIN", "ICICIPRULI", "ICICIGI", "SBICARD", "PGHH", "COLPAL",
    "TORNTPHARM", "ZYDUSLIFE", "LUPIN", "AUROPHARMA",
    "MOTHERSON", "BOSCHLTD", "TVSMOTOR", "BAJAJHLDNG", "NAUKRI",
    "IRCTC", "PFC", "RECLTD", "BEL", "HAL", "TRENT", "PEL",
    "MUTHOOTFIN", "INDIGO", "JINDALSTEL", "NMDC", "SAIL", "UPL",
]


def liquid_universe() -> list[Listing]:
    return [Listing(isin="NSE_" + s, name=s, nse_symbol=s, exchanges="NSE")
            for s in LIQUID_NSE]
