"""Price/market data via Yahoo Finance's public chart JSON API (free, no key).

We call the v8 `chart` endpoint directly with `requests` rather than using the
`yfinance` package: yfinance depends on curl_cffi, which fails behind some
corporate/sandbox TLS proxies and is slow under retries. A plain HTTPS GET is
faster, dependency-light, and works in CI.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import requests

from .universe import NIFTY_50

log = logging.getLogger("newsletter.data")

_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; FiveMinuteInvestor/1.0)"}
_TIMEOUT = 12


@dataclass
class Mover:
    ticker: str
    name: str
    last_close: float = 0.0
    prev_close: float = 0.0
    pct_change: float = 0.0  # % move on the latest session
    volume: float = 0.0
    last_ts: int = 0  # epoch seconds of the latest bar (for staleness checks)
    news_only: bool = False  # True when price data was unavailable (news-only issue)

    @property
    def abs_change(self) -> float:
        return abs(self.pct_change)

    @property
    def direction(self) -> str:
        return "up" if self.pct_change >= 0 else "down"


@dataclass
class Snapshot:
    ticker: str
    name: str
    price: float = 0.0
    pct_change: float = 0.0
    currency: str = "INR"
    day_high: float = 0.0
    day_low: float = 0.0
    week52_high: float = 0.0
    week52_low: float = 0.0
    pe_ratio: float | None = None
    market_cap: float | None = None
    sector: str = ""
    extra: dict = field(default_factory=dict)


def _fetch_chart(sym: str, rng: str = "5d", interval: str = "1d", retries: int = 3) -> dict | None:
    """GET the chart with retry + exponential backoff.

    Yahoo throttles datacenter IPs (429/999) and occasionally 5xxs; without a
    retry the whole daily run can collapse to "no data". Backoff: 1.5s, 3s, 6s.
    """
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(
                _CHART.format(sym=sym),
                params={"range": rng, "interval": interval},
                headers=_HEADERS,
                timeout=_TIMEOUT,
            )
            # Treat rate-limit / blocking responses as retryable.
            if r.status_code in (429, 999, 500, 502, 503, 504):
                raise requests.HTTPError(f"retryable status {r.status_code}")
            r.raise_for_status()
            result = r.json().get("chart", {}).get("result")
            return result[0] if result else None
        except Exception as e:  # pragma: no cover - network dependent
            last_err = e
            if attempt < retries - 1:
                time.sleep(1.5 * (2 ** attempt))
    log.debug("chart fetch %s failed after %d tries: %s", sym, retries, last_err)
    return None


def _closes(chart: dict) -> list[float]:
    try:
        q = chart["indicators"]["quote"][0]
        return [c for c in q.get("close", []) if c is not None]
    except Exception:
        return []


def _one_mover(item: tuple[str, str]) -> Mover | None:
    tk, name = item
    chart = _fetch_chart(tk, rng="5d", interval="1d")
    if not chart:
        return None
    closes = _closes(chart)
    if len(closes) < 2:
        return None
    last, prev = float(closes[-1]), float(closes[-2])
    if prev == 0:
        return None
    vols = []
    try:
        vols = [v for v in chart["indicators"]["quote"][0].get("volume", []) if v]
    except Exception:
        pass
    ts = 0
    try:
        timestamps = chart.get("timestamp") or []
        if timestamps:
            ts = int(timestamps[-1])
    except Exception:
        pass
    return Mover(
        ticker=tk,
        name=name,
        last_close=last,
        prev_close=prev,
        pct_change=(last - prev) / prev * 100.0,
        volume=float(vols[-1]) if vols else 0.0,
        last_ts=ts,
    )


def scan_movers(universe: dict[str, str] | None = None, max_workers: int = 8) -> list[Mover]:
    """Return movers ranked by absolute % change on the latest session."""
    universe = universe or NIFTY_50
    movers: list[Mover] = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(_one_mover, item): item for item in universe.items()}
        for fut in as_completed(futures):
            m = fut.result()
            if m:
                movers.append(m)
    movers.sort(key=lambda m: m.abs_change, reverse=True)
    log.info("Scanned %d/%d tickers", len(movers), len(universe))
    return movers


def get_snapshot(ticker: str, name: str) -> Snapshot:
    """Detailed snapshot for the chosen stock (1y history + chart meta)."""
    snap = Snapshot(ticker=ticker, name=name)
    chart = _fetch_chart(ticker, rng="1y", interval="1d")
    if not chart:
        return snap
    meta = chart.get("meta", {}) or {}
    closes = _closes(chart)
    if closes:
        snap.price = float(meta.get("regularMarketPrice") or closes[-1])
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or (closes[-2] if len(closes) > 1 else closes[-1]))
        if prev:
            snap.pct_change = (snap.price - prev) / prev * 100.0
        snap.week52_high = float(meta.get("fiftyTwoWeekHigh") or max(closes))
        snap.week52_low = float(meta.get("fiftyTwoWeekLow") or min(closes))
    snap.currency = meta.get("currency", "INR")
    snap.day_high = float(meta.get("regularMarketDayHigh") or 0.0)
    snap.day_low = float(meta.get("regularMarketDayLow") or 0.0)
    # P/E, market cap, sector require the auth-gated quoteSummary endpoint; treat
    # as best-effort and leave as n/a if unavailable. The newsletter is robust to this.
    snap.extra = {"long_name": meta.get("longName") or meta.get("shortName", "")}
    return snap
