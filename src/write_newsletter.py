"""Turn the picked stock + data + headlines into a retail-friendly issue.

Uses the Claude API. The model is constrained to a fixed framework — "The
5-Minute Investor" — and to plain, jargon-free language aimed at a first-time
retail investor. Output is structured JSON so the renderer controls layout.

If ANTHROPIC_API_KEY is missing, we fall back to a template-only issue so the
pipeline still produces something (useful for offline testing).
"""
from __future__ import annotations

import json
import logging

from . import config
from .fetch_data import Snapshot
from .fetch_news import Headline
from .pick_stock import Pick

log = logging.getLogger("newsletter.write")

# The framework, encoded once. This is the editorial contract.
SYSTEM_PROMPT = """You are the editor of "The 5-Minute Investor", a daily email for ordinary \
retail investors in India who are NOT finance professionals. Many are first-time \
investors. Your single job: take one company's news for the day and explain it so a \
smart 16-year-old could understand it in five minutes.

NON-NEGOTIABLE RULES
1. Plain English. No jargon. If you must use a market term (e.g. P/E, margin, \
   guidance, FII), immediately explain it in brackets in everyday words.
2. Be balanced and honest. Show BOTH the positive read and the negative read. \
   Never hype. Never tell anyone to buy or sell.
3. Be specific and grounded in the data and headlines provided. Do not invent \
   numbers, quotes, or events. If something is unknown, say so.
4. This is education, NOT financial advice. Tone: calm, clear, friendly, neutral.
5. India context: amounts in ₹, use crore/lakh where natural, Indian market terms.

YOU MUST RETURN VALID JSON ONLY (no markdown, no preamble), matching this schema:
{
  "subject": "<email subject line, <=70 chars, includes company + the hook>",
  "preheader": "<one-line preview text, <=110 chars>",
  "headline": "<the big plain-English headline of the issue>",
  "tldr": "<2-3 sentence summary a busy person can read in 10 seconds>",
  "what_happened": "<2-4 short sentences: the actual news/event today, in plain words>",
  "why_it_moved": "<why the stock moved up/down today, cause and effect, plain words>",
  "by_the_numbers": ["<3-5 bullet facts: price, % move, and any key figures, each plain-English>"],
  "bull_case": ["<2-4 bullets: the optimistic interpretation>"],
  "bear_case": ["<2-4 bullets: the cautious/negative interpretation>"],
  "what_to_watch": ["<2-3 bullets: concrete things a retail investor should watch next>"],
  "jargon_buster": [{"term": "<word>", "meaning": "<one plain sentence>"}],
  "bottom_line": "<2-3 sentences: a balanced, non-advice net takeaway>"
}
Keep every field tight. Total reading time must be about five minutes."""


def _build_user_prompt(pick: Pick, snap: Snapshot, date_str: str) -> str:
    m = pick.mover
    headlines_txt = "\n".join(
        f"- {h.title} ({h.source}). {h.summary[:200]}" for h in pick.headlines
    ) or "- (No fresh headlines retrieved; rely on the price move and snapshot.)"

    def fmt(v, suffix="", pre=""):
        return f"{pre}{v:,.2f}{suffix}" if isinstance(v, (int, float)) and v else "n/a"

    pe = f"{snap.pe_ratio:.1f}" if snap.pe_ratio else "n/a"
    mcap = f"₹{snap.market_cap/1e7:,.0f} cr" if snap.market_cap else "n/a"

    if m.news_only:
        # Price feed was unavailable — write a news-only issue. Tell the model NOT
        # to invent a price move, and to keep "why it moved" about the news itself.
        return f"""DATE: {date_str}
COMPANY: {m.name} (NSE: {m.ticker.replace('.NS','')})

IMPORTANT: Live price data is UNAVAILABLE today, so you do NOT know the exact
price or % move. Do NOT state or invent any price/percentage. Write a news
explainer: what the headlines say, why it matters, and the balanced read. In
"by_the_numbers", use qualitative facts from the headlines (not price figures).
In "why_it_moved", explain the significance of the news rather than a price move.

RECENT HEADLINES (last ~2 days, India edition)
{headlines_txt}

Write today's issue of "The 5-Minute Investor" about {m.name}, following the \
framework and returning ONLY the JSON object."""

    return f"""DATE: {date_str}
COMPANY: {m.name} (NSE: {m.ticker.replace('.NS','')})
SECTOR: {snap.sector or 'n/a'}

TODAY'S PRICE ACTION
- Last close: {fmt(m.last_close, pre='₹')}
- Move on the session: {m.pct_change:+.2f}% ({m.direction})
- Previous close: {fmt(m.prev_close, pre='₹')}

SNAPSHOT
- 52-week range: {fmt(snap.week52_low, pre='₹')} to {fmt(snap.week52_high, pre='₹')}
- P/E ratio: {pe}
- Market cap: {mcap}
- Analyst recommendation (raw): {snap.extra.get('recommendation', 'n/a')}

RECENT HEADLINES (last ~2 days, India edition)
{headlines_txt}

Write today's issue of "The 5-Minute Investor" about {m.name}, following the \
framework and returning ONLY the JSON object."""


def _fallback_issue(pick: Pick, snap: Snapshot, date_str: str) -> dict:
    m = pick.mover
    if m.news_only:
        return {
            "subject": f"{m.name} is in today's headlines",
            "preheader": f"What's happening with {m.name} and what it means for you.",
            "headline": f"{m.name} in the news — {date_str}",
            "tldr": f"{m.name} is among today's most-talked-about Indian stocks. "
                    f"Live price data wasn't available, so here are the headlines. "
                    f"(Set ANTHROPIC_API_KEY for the full plain-English explainer.)",
            "what_happened": "See the headlines below for today's developments.",
            "why_it_moved": "Price data is unavailable today; the items below are what's driving the coverage.",
            "by_the_numbers": [h.title for h in pick.headlines[:4]] or ["Coverage is developing."],
            "bull_case": ["(Enable the Claude API key to generate the bull case.)"],
            "bear_case": ["(Enable the Claude API key to generate the bear case.)"],
            "what_to_watch": [h.title for h in pick.headlines[:3]] or ["Upcoming results and news."],
            "jargon_buster": [],
            "bottom_line": "Automated fallback (no price data today). Add ANTHROPIC_API_KEY for the "
                           "full balanced explainer. Educational only — not financial advice.",
            "_headlines": [{"title": h.title, "source": h.source, "link": h.link} for h in pick.headlines],
        }
    move_word = "jumped" if m.pct_change >= 0 else "fell"
    return {
        "subject": f"{m.name} {move_word} {abs(m.pct_change):.1f}% today",
        "preheader": f"What moved {m.name} and what it means for you.",
        "headline": f"{m.name} {move_word} {abs(m.pct_change):.1f}% on {date_str}",
        "tldr": f"{m.name} {move_word} {abs(m.pct_change):.1f}% in the latest session. "
                f"Below are the headlines driving it. (Auto-generated summary — set "
                f"ANTHROPIC_API_KEY for the full plain-English explainer.)",
        "what_happened": "See the headlines below for today's developments.",
        "why_it_moved": "The move lines up with the news flow listed under 'By the numbers'.",
        "by_the_numbers": [
            f"Last close: ₹{m.last_close:,.2f}",
            f"Session move: {m.pct_change:+.2f}%",
            f"52-week range: ₹{snap.week52_low:,.0f}–₹{snap.week52_high:,.0f}",
        ],
        "bull_case": ["(Enable the Claude API key to generate the bull case.)"],
        "bear_case": ["(Enable the Claude API key to generate the bear case.)"],
        "what_to_watch": [h.title for h in pick.headlines[:3]] or ["Upcoming results and news."],
        "jargon_buster": [],
        "bottom_line": "This is an automated fallback. Add ANTHROPIC_API_KEY to get the "
                       "full balanced explainer. Educational only — not financial advice.",
        "_headlines": [{"title": h.title, "source": h.source, "link": h.link} for h in pick.headlines],
    }


# OpenAI-compatible chat endpoints for the non-Anthropic providers.
_OPENAI_COMPAT_BASES = {
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}

_MAX_TOKENS = 4000


def _call_anthropic(system: str, user: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    resp = client.messages.create(
        model=config.NEWSLETTER_MODEL,
        max_tokens=_MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if getattr(resp, "stop_reason", None) == "max_tokens":
        log.error("LLM response hit max_tokens — issue likely truncated; raise _MAX_TOKENS.")
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _call_openai_compatible(provider: str, api_key: str, system: str, user: str) -> str:
    """Works for OpenRouter and Gemini's OpenAI-compatible endpoint."""
    import requests

    base = _OPENAI_COMPAT_BASES[provider]
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        # Optional but recommended by OpenRouter for attribution.
        headers["X-Title"] = "The 5-Minute Investor"
    body = {
        "model": config.NEWSLETTER_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": _MAX_TOKENS,
        "temperature": 0.4,
    }
    r = requests.post(f"{base}/chat/completions", headers=headers, json=body, timeout=90)
    r.raise_for_status()
    data = r.json()
    choice = data["choices"][0]
    if choice.get("finish_reason") == "length":
        log.error("LLM response hit the token limit — issue likely truncated; raise _MAX_TOKENS.")
    return choice["message"]["content"] or ""


def write_issue(pick: Pick, snap: Snapshot, date_str: str) -> dict:
    provider = config.LLM_PROVIDER
    api_key = config.active_llm_key()
    if not api_key:
        log.warning("No API key for LLM_PROVIDER=%s — using template fallback issue.", provider)
        return _fallback_issue(pick, snap, date_str)

    user_prompt = _build_user_prompt(pick, snap, date_str)

    try:
        if provider == "anthropic":
            text = _call_anthropic(SYSTEM_PROMPT, user_prompt)
        elif provider in _OPENAI_COMPAT_BASES:
            text = _call_openai_compatible(provider, api_key, SYSTEM_PROMPT, user_prompt)
        else:
            raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")

        issue = _parse_json(text)
        # Attach raw headlines so the renderer can show "read more" links.
        issue["_headlines"] = [
            {"title": h.title, "source": h.source, "link": h.link} for h in pick.headlines
        ]
        return issue
    except Exception as e:  # pragma: no cover
        log.error("LLM write failed via %s (%s); using fallback.", provider, e)
        return _fallback_issue(pick, snap, date_str)


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    return json.loads(text)
