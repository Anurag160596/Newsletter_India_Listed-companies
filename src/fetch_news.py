"""News headlines via Google News RSS (free, no API key, India edition).

We use this for two things:
  1. Counting recent news volume per candidate stock (to pick the most
     *newsworthy* mover, not just the biggest price jump).
  2. Pulling the actual headlines + snippets that the writer explains.
"""
from __future__ import annotations

import logging
import urllib.parse
from dataclasses import dataclass

import feedparser

log = logging.getLogger("newsletter.news")

# India edition, English.
_RSS = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"


@dataclass
class Headline:
    title: str
    source: str
    published: str
    link: str
    summary: str = ""


def _query(company: str, recent_days: int = 2) -> str:
    # Bias toward business/markets coverage and the last day or two.
    raw = f'"{company}" (stock OR shares OR results OR Q OR profit OR deal) when:{recent_days}d'
    return urllib.parse.quote(raw)


def fetch_headlines(company: str, limit: int = 8, recent_days: int = 2) -> list[Headline]:
    url = _RSS.format(q=_query(company, recent_days))
    out: list[Headline] = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit]:
            src = ""
            if hasattr(entry, "source") and getattr(entry.source, "title", None):
                src = entry.source.title
            out.append(
                Headline(
                    title=getattr(entry, "title", "").strip(),
                    source=src,
                    published=getattr(entry, "published", ""),
                    link=getattr(entry, "link", ""),
                    summary=_strip_html(getattr(entry, "summary", "")),
                )
            )
    except Exception as e:  # pragma: no cover - network dependent
        log.warning("News fetch for %s failed: %s", company, e)
    return out


def news_volume(company: str, recent_days: int = 2) -> int:
    """Cheap proxy for 'how much is this stock in the news today'."""
    return len(fetch_headlines(company, limit=15, recent_days=recent_days))


def fetch_market_headlines(limit: int = 40, recent_days: int = 1) -> list[Headline]:
    """A broad sweep of Indian market news, independent of any single company.

    Used as the price-data fallback: when Yahoo is unavailable we still know
    which company is in today's headlines by tallying mentions across this feed.
    """
    raw = f'(Nifty OR Sensex OR "stock market" OR shares OR results) when:{recent_days}d'
    url = _RSS.format(q=urllib.parse.quote(raw))
    out: list[Headline] = []
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit]:
            src = ""
            if hasattr(entry, "source") and getattr(entry.source, "title", None):
                src = entry.source.title
            out.append(
                Headline(
                    title=getattr(entry, "title", "").strip(),
                    source=src,
                    published=getattr(entry, "published", ""),
                    link=getattr(entry, "link", ""),
                    summary=_strip_html(getattr(entry, "summary", "")),
                )
            )
    except Exception as e:  # pragma: no cover - network dependent
        log.warning("Market headline sweep failed: %s", e)
    return out


def _strip_html(text: str) -> str:
    import re

    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()
