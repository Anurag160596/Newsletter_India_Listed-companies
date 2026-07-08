"""ValuationAgent — orchestrates universe -> fetch -> value -> score -> rank.

Passes:
  1. Fetch fundamentals (+ 1y price history) for every candidate, concurrently.
  2. Compute sector medians (PE, EV/EBITDA, EV/Sales, profit margin) across the
     fetched set — every name is valued relative to its own peers.
  3. Value each name (12 models, blended, financials on their own terms).
  4. Rank Magic-Formula metrics across the universe into percentile scores.
  5. Score & rank the investable names by the composite opportunity score.
"""
from __future__ import annotations

import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Optional

from .config import Config, DEFAULT
from .datasource import YahooClient
from .fundamentals import Fundamentals, from_quote_summary, enrich_with_chart
from .scoring import ScoreCard, score_stock
from .universe import Listing, build_universe, load_universe
from .valuation import ValuationResult, value_stock


@dataclass
class Analysis:
    listing: Listing
    fundamentals: Fundamentals
    valuation: ValuationResult
    scorecard: ScoreCard

    @property
    def rank_key(self) -> float:
        return self.scorecard.composite


def _percentile_ranks(values: dict[str, float]) -> dict[str, float]:
    """Map each key's value to its 0..1 percentile among all values."""
    if not values:
        return {}
    ordered = sorted(values.items(), key=lambda kv: kv[1])
    n = len(ordered)
    return {k: (i / (n - 1) if n > 1 else 0.5) for i, (k, _) in enumerate(ordered)}


class ValuationAgent:
    def __init__(self, cfg: Config = DEFAULT, cache_dir: str = "data/cache",
                 verbose: bool = True):
        self.cfg = cfg
        self.verbose = verbose
        self.client = YahooClient(
            cache_dir, min_interval=cfg.request_min_interval,
            retries=cfg.request_retries, cache_ttl_hours=cfg.cache_ttl_hours,
        )

    def _log(self, *a):
        if self.verbose:
            print(*a, flush=True)

    # -- data acquisition -------------------------------------------------
    def _fetch_one(self, listing: Listing) -> Optional[Fundamentals]:
        sym = listing.yahoo_symbol
        qs = self.client.quote_summary(sym)
        if not qs:
            return None
        f = from_quote_summary(sym, qs)
        if not f.name:
            f.name = listing.name
        if not f.price:
            return None
        enrich_with_chart(f, self.client.chart(sym, rng="1y", interval="1d"))
        return f

    def fetch_fundamentals(self, universe: list[Listing]) -> list[tuple[Listing, Fundamentals]]:
        rows, done, total, t0 = [], 0, len(universe), time.monotonic()
        with ThreadPoolExecutor(max_workers=self.cfg.max_workers) as ex:
            futures = {ex.submit(self._fetch_one, l): l for l in universe}
            for fut in as_completed(futures):
                listing = futures[fut]
                done += 1
                try:
                    f = fut.result()
                except Exception as exc:
                    f = None
                    self._log(f"  ! {listing.yahoo_symbol}: {exc}")
                if f:
                    rows.append((listing, f))
                if self.verbose and (done % 25 == 0 or done == total):
                    rate = done / max(time.monotonic() - t0, 1e-6)
                    self._log(f"  fetched {done}/{total} ({len(rows)} usable, {rate:.1f}/s)")
        return rows

    # -- sector context ---------------------------------------------------
    @staticmethod
    def sector_stats(rows: list[tuple[Listing, Fundamentals]]) -> dict[str, dict]:
        pe: dict[str, list] = {}
        ee: dict[str, list] = {}
        es: dict[str, list] = {}
        pm: dict[str, list] = {}
        for _, f in rows:
            s = f.sector
            if not s:
                continue
            if f.trailing_pe and 0 < f.trailing_pe < 150:
                pe.setdefault(s, []).append(f.trailing_pe)
            if f.ev_to_ebitda and 0 < f.ev_to_ebitda < 60:
                ee.setdefault(s, []).append(f.ev_to_ebitda)
            if f.price_to_sales and 0 < f.price_to_sales < 40:
                es.setdefault(s, []).append(f.price_to_sales)
            if f.profit_margin is not None and -0.5 < f.profit_margin < 0.9:
                pm.setdefault(s, []).append(f.profit_margin)

        def med(d, s):
            v = d.get(s)
            return statistics.median(v) if v and len(v) >= 3 else None

        sectors = set(pe) | set(ee) | set(es) | set(pm)
        # EV/Sales ≈ P/S here (equity proxy) — acceptable sector anchor.
        return {s: {"pe": med(pe, s), "ev_ebitda": med(ee, s),
                    "ev_sales": med(es, s), "profit_margin": med(pm, s)}
                for s in sectors}

    # -- full run ---------------------------------------------------------
    def analyze(self, universe: list[Listing]) -> list[Analysis]:
        self._log(f"[agent] fetching fundamentals for {len(universe)} names "
                  f"({self.cfg.max_workers} workers)...")
        rows = self.fetch_fundamentals(universe)
        self._log(f"[agent] usable fundamentals: {len(rows)}")

        sector = self.sector_stats(rows)
        self._log(f"[agent] sector benchmarks computed for {len(sector)} sectors")

        # Pass 1: value everything (produces Magic-Formula diagnostics)
        valued = [(l, f, value_stock(f, self.cfg, sector.get(f.sector)))
                  for l, f in rows]

        # Pass 2: Magic-Formula cross-universe percentiles (cheap + high ROIC)
        ey = {f.symbol: v.diagnostics["earnings_yield"]
              for _, f, v in valued if "earnings_yield" in v.diagnostics}
        rc = {f.symbol: v.diagnostics["roic"]
              for _, f, v in valued if "roic" in v.diagnostics}
        ey_rank, rc_rank = _percentile_ranks(ey), _percentile_ranks(rc)

        # Pass 3: score & assemble
        results = []
        for l, f, v in valued:
            parts = [r.get(f.symbol) for r in (ey_rank, rc_rank)]
            parts = [p for p in parts if p is not None]
            magic = sum(parts) / len(parts) if parts else 0.5
            sc = score_stock(f, v, self.cfg, magic_score=magic)
            results.append(Analysis(l, f, v, sc))
        return results

    def rank(self, results: list[Analysis], *, investable_only: bool = True,
             top: Optional[int] = None) -> list[Analysis]:
        pool = [r for r in results if (r.scorecard.investable or not investable_only)]
        pool.sort(key=lambda r: r.rank_key, reverse=True)
        return pool[:top] if top else pool

    def run(self, *, universe_path: Optional[str] = None, include_bse: bool = True,
            limit: Optional[int] = None, exchange: Optional[str] = None) -> list[Analysis]:
        if universe_path:
            universe = load_universe(universe_path)
        else:
            universe = build_universe(include_bse=include_bse, verbose=self.verbose)
        if exchange:
            universe = [l for l in universe if exchange.upper() in l.exchanges]
        if limit:
            universe = universe[:limit]
        return self.analyze(universe)
