"""Pick the ONE company to cover today.

Logic: the day's story is usually the stock that *both* moved a lot AND is
being talked about. We:
  1. Rank the universe by absolute price move (fetch_data.scan_movers).
  2. Take the top-N candidates.
  3. Score each = normalized price move + normalized news volume.
  4. Return the winner, its headlines, and the runners-up (for context).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from .fetch_data import Mover, scan_movers
from .fetch_news import Headline, fetch_headlines, fetch_market_headlines, news_volume
from .universe import NIFTY_50

log = logging.getLogger("newsletter.pick")


@dataclass
class Pick:
    mover: Mover
    headlines: list[Headline]
    news_count: int
    score: float
    runners_up: list[Mover]


def _normalize(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [1.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def _alias(name: str) -> str:
    """A short, distinctive token to match a company in a headline.

    Uses the first word of the company name (e.g. 'Reliance', 'Kotak', 'Tata'),
    which is how headlines usually refer to them.
    """
    return name.split()[0].lower()


def pick_by_news() -> Pick | None:
    """Fallback when price data is unavailable: choose the universe company most
    mentioned in today's Indian market headlines. Produces a news-only Pick
    (no price move)."""
    market = fetch_market_headlines(limit=50, recent_days=1)
    if not market:
        log.warning("News fallback: no market headlines available.")
        return None

    titles = [h.title.lower() for h in market]
    counts: dict[str, int] = {}
    for tk, name in NIFTY_50.items():
        alias = _alias(name)
        # Match the full name OR the leading alias, but require the alias to be a
        # standalone word to avoid spurious substring hits.
        n = sum(1 for t in titles if name.lower() in t or f" {alias} " in f" {t} ")
        if n:
            counts[name] = n

    if not counts:
        log.warning("News fallback: no universe company found in headlines.")
        return None

    best_name = max(counts, key=counts.get)
    best_ticker = next(tk for tk, nm in NIFTY_50.items() if nm == best_name)
    headlines = fetch_headlines(best_name, limit=8)
    mover = Mover(ticker=best_ticker, name=best_name, news_only=True)
    log.info("News fallback winner: %s (%d headline mentions)", best_name, counts[best_name])
    return Pick(mover=mover, headlines=headlines, news_count=counts[best_name], score=0.0, runners_up=[])


def pick_company(top_n: int = 8, move_weight: float = 0.55, news_weight: float = 0.45) -> Pick:
    movers = scan_movers()
    if not movers:
        log.warning("No price data (Yahoo unavailable) — trying the news-only fallback.")
        pick = pick_by_news()
        if pick is None:
            raise RuntimeError("No market data and no news available — cannot pick a company today.")
        return pick

    candidates = movers[:top_n]
    log.info("Top candidates by move: %s", [(m.name, round(m.pct_change, 2)) for m in candidates])

    news_counts = [news_volume(m.name) for m in candidates]
    move_norm = _normalize([m.abs_change for m in candidates])
    news_norm = _normalize([float(n) for n in news_counts])

    scored = []
    for m, nc, mn, nn in zip(candidates, news_counts, move_norm, news_norm):
        score = move_weight * mn + news_weight * nn
        scored.append((score, m, nc))
    scored.sort(key=lambda x: x[0], reverse=True)

    best_score, best, best_news = scored[0]
    headlines = fetch_headlines(best.name, limit=8)

    runners = [m for _, m, _ in scored[1:4]]
    log.info("Winner: %s (score=%.3f, move=%.2f%%, news=%d)",
             best.name, best_score, best.pct_change, best_news)

    return Pick(
        mover=best,
        headlines=headlines,
        news_count=best_news,
        score=best_score,
        runners_up=runners,
    )
