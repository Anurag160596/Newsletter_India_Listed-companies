"""Render the issue dict into an HTML email + a plain-text fallback."""
from __future__ import annotations

import os

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .fetch_data import Mover

_TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
_env = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(["html", "j2"]),
)


def render_html(issue: dict, mover: Mover, ticker: str, date_str: str) -> str:
    template = _env.get_template("email.html.j2")
    return template.render(
        issue=issue,
        company=mover.name,
        ticker=ticker.replace(".NS", ""),
        move=mover.pct_change,
        news_only=mover.news_only,
        date_str=date_str,
    )


def render_text(issue: dict, mover: Mover, date_str: str) -> str:
    """Plain-text version for email clients that block HTML."""
    subtitle = f"{mover.name} (in today's headlines)" if mover.news_only \
        else f"{mover.name} ({mover.pct_change:+.2f}% today)"
    lines = [
        f"THE 5-MINUTE INVESTOR — {date_str}",
        subtitle,
        "=" * 50,
        "",
        issue.get("headline", ""),
        "",
        "IN 10 SECONDS: " + issue.get("tldr", ""),
        "",
        "WHAT HAPPENED",
        issue.get("what_happened", ""),
        "",
        "WHY IT MOVED",
        issue.get("why_it_moved", ""),
        "",
        "BY THE NUMBERS",
        *[f"  - {x}" for x in issue.get("by_the_numbers", [])],
        "",
        "BULL CASE",
        *[f"  + {x}" for x in issue.get("bull_case", [])],
        "",
        "BEAR CASE",
        *[f"  - {x}" for x in issue.get("bear_case", [])],
        "",
        "WHAT TO WATCH",
        *[f"  > {x}" for x in issue.get("what_to_watch", [])],
        "",
        "THE BOTTOM LINE",
        issue.get("bottom_line", ""),
        "",
        "-" * 50,
        "Not financial advice. Educational only. Markets carry risk;",
        "do your own research or consult a SEBI-registered advisor.",
        "Reply 'unsubscribe' to stop.",
    ]
    return "\n".join(lines)
