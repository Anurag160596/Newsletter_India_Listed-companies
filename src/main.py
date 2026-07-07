"""Daily entrypoint: pick → fetch → write → render → send.

Run locally:   python -m src.main
In CI:         invoked by .github/workflows/daily-newsletter.yml
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import sys

from . import config
from .fetch_data import get_snapshot
from .pick_stock import pick_company
from .render import render_html, render_text
from .send_email import load_subscribers, send
from .write_newsletter import write_issue

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("newsletter")


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def _now_ist() -> dt.datetime:
    return dt.datetime.now(IST)


def today_str() -> str:
    # IST = UTC+5:30. CI runs in UTC; stamp the issue with the Indian date.
    return _now_ist().strftime("%A, %d %B %Y")


def is_fresh(last_ts: int) -> bool:
    """True if the latest bar is from today (IST). Guards against emailing the
    previous session's move as 'today' on a market holiday."""
    if not last_ts:
        # No timestamp available — don't block the send on a missing field.
        return True
    bar_date = dt.datetime.fromtimestamp(last_ts, tz=dt.timezone.utc).astimezone(IST).date()
    return bar_date == _now_ist().date()


def run() -> int:
    date_str = today_str()
    log.info("=== The 5-Minute Investor — %s ===", date_str)

    # 1. Pick the day's company (biggest newsworthy mover).
    pick = pick_company()
    mover = pick.mover
    log.info("Today's company: %s (%+.2f%%)", mover.name, mover.pct_change)

    # Guard: on Indian market holidays the latest bar is the previous session.
    # Don't email a stale move dated "today". This is an expected skip, not a failure.
    if not config.DRY_RUN and not is_fresh(mover.last_ts):
        log.warning(
            "Latest market data is not from today (IST) — market likely closed. "
            "Skipping send to avoid reporting a stale move as today's news."
        )
        return 0

    # 2. Deep snapshot for the chosen stock.
    snap = get_snapshot(mover.ticker, mover.name)

    # 3. Write the issue (Claude, with template fallback).
    issue = write_issue(pick, snap, date_str)

    # 4. Render HTML + text.
    html = render_html(issue, mover, mover.ticker, date_str)
    text = render_text(issue, mover, date_str)
    _default_subject = (
        f"{mover.name} is in today's headlines" if mover.news_only
        else f"{mover.name}: {mover.pct_change:+.1f}% today"
    )
    subject = issue.get("subject") or _default_subject

    # Always save a copy for the record / debugging.
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    slug = mover.ticker.replace(".NS", "").lower()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    out_path = os.path.join(config.OUTPUT_DIR, f"{stamp}_{slug}.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    log.info("Saved issue to %s", out_path)

    # 5. Send (unless DRY_RUN).
    if config.DRY_RUN:
        log.info("DRY_RUN=1 — not sending email. Subject would be: %s", subject)
        return 0

    # Idempotency guard: don't re-send if we already sent today. Note: GitHub
    # Actions checks out a fresh container each run, so this only protects against
    # a double-fire / manual re-run within the SAME container. For cross-run
    # idempotency you'd need external state (see README).
    marker = os.path.join(config.OUTPUT_DIR, f".sent_{stamp}")
    if os.path.exists(marker):
        log.warning("Already sent today (%s) — skipping to avoid a duplicate email.", stamp)
        return 0

    recipients = load_subscribers()
    n = send(subject, html, text, recipients)
    log.info("Done. Sent %d email(s).", n)

    if recipients and n == 0:
        log.error("Sent 0 emails despite %d recipient(s) — treating as failure.", len(recipients))
        return 1
    if n > 0:
        with open(marker, "w", encoding="utf-8") as f:
            f.write(subject)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as e:
        log.exception("Newsletter run failed: %s", e)
        sys.exit(1)
