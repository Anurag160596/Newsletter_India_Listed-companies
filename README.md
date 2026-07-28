# 📈 The 5-Minute Investor — Daily India Stock Newsletter

An autonomous agent that, **every weekday at 10:00 AM IST**, picks the most
newsworthy mover among large Indian listed companies, explains in plain English
what happened and what it means, and emails it to retail investors.

> **Audience:** ordinary retail investors (often first-timers), not finance pros.
> **Goal:** make one company's news genuinely understandable in five minutes.
> **Always educational, never advice.**

---

## What it does each morning

1. **Picks the company** — scans the Nifty 50 universe for the day's biggest
   price move, then scores each candidate by *price move + how much it's in the
   news* and chooses the single most newsworthy stock. (No two "the market is
   talking about X" signals are ignored.)
2. **Gathers the facts** — pulls a price snapshot (Yahoo Finance public API) and
   recent headlines (Google News RSS, India edition). Both are free, no API key.
3. **Writes the issue** — Claude turns the data + headlines into a fixed,
   retail-friendly framework (below). It is constrained to plain language, must
   show both sides, and must not give buy/sell advice.
4. **Sends the email** — renders a clean responsive HTML email and sends it to
   everyone in `subscribers.csv` (currently just you).

### The framework — "The 5-Minute Investor"

Every issue has the same skimmable shape:

| Section | What it answers |
|---|---|
| **In 10 seconds (TL;DR)** | The whole story for the busiest reader |
| **What happened** | The actual news/event, plainly |
| **Why it moved** | Cause → effect on the share price |
| **By the numbers** | 3–5 plain-English facts |
| **🐂 Bull case / 🐻 Bear case** | The honest both-sides read |
| **What to watch next** | Concrete things to track |
| **Jargon buster** | Any market term, explained in one line |
| **The bottom line** | A balanced, non-advice takeaway |
| **Disclaimer** | Educational only, not financial advice |

---

## Recommended stack (and why)

You asked me to recommend the setup. Here it is:

| Layer | Choice | Why |
|---|---|---|
| **Scheduler** | GitHub Actions cron (`30 4 * * 1-5` UTC = 10 AM IST, Mon–Fri) | Free, no server to run, lives next to the code |
| **Stock pick** | Yahoo Finance chart API via `requests` | Free, no key, fast, no flaky `yfinance`/curl_cffi proxy issues |
| **News** | Google News RSS (India edition) | Free, no key, India-focused |
| **Writer** | Pluggable LLM — Claude, OpenRouter, or Gemini (`LLM_PROVIDER`) | Use whichever key you have; Gemini/OpenRouter are cheap for a daily run |
| **Email** | **Resend** (primary) with **Gmail SMTP** fallback | Resend = clean + scalable; SMTP = zero-setup for testing today |

**Why Resend as the primary:** modern API, generous free tier (3k emails/mo),
good deliverability — the right choice once your list grows. **Why an SMTP
fallback is built in:** Resend needs a verified sender domain for production, so
to test *today* (sending only to yourself) you can use a Gmail App Password with
zero domain setup. Switch between them with one env var, `EMAIL_PROVIDER`.

---

## Setup

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Configure
```bash
cp .env.example .env      # then fill in the values
```

You need, at minimum:
- **An LLM key** — pick one provider via `LLM_PROVIDER` and set its key:
  - `LLM_PROVIDER=gemini` + `GEMINI_API_KEY` — https://aistudio.google.com/apikey
  - `LLM_PROVIDER=openrouter` + `OPENROUTER_API_KEY` — https://openrouter.ai/keys
    (routes to Gemini, GPT, Claude, etc. — set `NEWSLETTER_MODEL` to the model slug)
  - `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` — https://console.anthropic.com

  Leave `NEWSLETTER_MODEL` blank to use the provider's default
  (`gemini-2.5-flash` / `google/gemini-2.5-flash` / `claude-sonnet-4-6`).
- An email channel:
  - **Gmail SMTP (easiest to start):** set `EMAIL_PROVIDER=smtp`, `SMTP_USER`,
    and `SMTP_PASS` (a [Google App Password](https://myaccount.google.com/apppasswords),
    not your normal password). Set `FROM_EMAIL` to your Gmail address.
  - **Resend (recommended for growth):** set `EMAIL_PROVIDER=resend`,
    `RESEND_API_KEY`, and a verified `FROM_EMAIL`.

### 3. Test safely (builds the issue, sends nothing)
```bash
DRY_RUN=1 python -m src.main      # writes the issue to out/, no email
```
Open the generated `out/*.html` in a browser to preview.

### 4. Send for real
```bash
python -m src.main
```

### 5. Automate at 10 AM IST (GitHub Actions)
The workflow is already in `.github/workflows/daily-newsletter.yml`. In your repo:

1. **Settings ▸ Secrets and variables ▸ Actions ▸ Secrets** — add your LLM key
   (`GEMINI_API_KEY` / `OPENROUTER_API_KEY` / `ANTHROPIC_API_KEY`), `FROM_EMAIL`,
   and either `SMTP_USER`+`SMTP_PASS` (Gmail) or `RESEND_API_KEY` (Resend).
2. **Variables** — set `LLM_PROVIDER` (`gemini` / `openrouter` / `anthropic`;
   defaults to `anthropic`). Optional: `EMAIL_PROVIDER` (`smtp` or `resend`),
   `NEWSLETTER_MODEL`, `FROM_NAME`.
3. Use the **Actions ▸ Daily Newsletter ▸ Run workflow** button (with the
   *Dry run* checkbox) to test before the first scheduled send.

> GitHub cron is in **UTC** and can lag a few minutes under load. `30 4` = 10:00
> AM IST. Adjust if you want a different time.

---

## Add / manage subscribers

Two sources, switchable via `SUBSCRIBER_SOURCE`:

**CSV (default, simplest):** edit `subscribers.csv` and commit:
```csv
name,email
Anurag,anuragblr19@gmail.com
A Friend,friend@example.com
```

**Supabase (for real signups):** set `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`
and the agent reads active subscribers from the `subscribers` table (auto-selected
when `SUPABASE_URL` is set). This pairs with the **web app** below, which handles
sign-ups, double opt-in, and unsubscribes. Each recipient is emailed individually
with a personalised one-click unsubscribe link (`SITE_URL` points them back to the
web app).

Either way, recipients never see each other's address.

---

## Web app + database (Vercel + Supabase)

`web/` is a minimal Next.js app (deploy to Vercel) providing:
- a subscribe landing page (honeypot bot guard),
- `POST /api/subscribe` → double opt-in confirmation email,
- `GET /api/confirm` and `GET /api/unsubscribe`.

It stores everyone in Supabase (`supabase/schema.sql`). The daily agent reads that
same table. See [`web/README.md`](web/README.md) for deploy steps. Run the schema in
Supabase ▸ SQL Editor first.

---

## Customize

- **Which stocks** — edit `src/universe.py` (e.g. add Nifty Next 50).
- **Selection weighting** — `pick_company(move_weight=..., news_weight=...)` in
  `src/pick_stock.py`.
- **The editorial framework / tone** — `SYSTEM_PROMPT` in
  `src/write_newsletter.py`.
- **Email look** — `templates/email.html.j2`.
- **Send time** — the `cron` line in the workflow.

---

## Project layout
```
.
├── src/
│   ├── universe.py        # the stock list we scan
│   ├── fetch_data.py      # Yahoo Finance prices (requests, no yfinance)
│   ├── fetch_news.py      # Google News RSS headlines
│   ├── pick_stock.py      # choose the day's company (move + news score)
│   ├── write_newsletter.py# Claude writes the issue (with offline fallback)
│   ├── render.py          # HTML + plain-text rendering
│   ├── send_email.py      # Resend / SMTP delivery
│   ├── config.py          # env config
│   └── main.py            # daily orchestrator
├── templates/email.html.j2
├── .github/workflows/daily-newsletter.yml
├── subscribers.csv
├── requirements.txt
├── .env.example
├── supabase/schema.sql        # subscribers + issues tables (run once)
└── web/                       # Next.js subscribe/confirm/unsubscribe app (Vercel)
    ├── app/                   #   page.tsx + api/{subscribe,confirm,unsubscribe}
    ├── lib/                   #   supabase client, email, html pages
    └── README.md
```

---

## Notes & limits

- **Not financial advice.** Every issue says so; keep that disclaimer.
- Data comes from free public sources and can have errors/delays.
- If the configured LLM key is missing, the pipeline still runs and produces a
  basic template issue (so a missing key never silently breaks the send).
- P/E and market-cap fields are best-effort (Yahoo gates them behind auth); the
  newsletter is robust to them being unavailable.
- **Market holidays:** the job runs Mon–Fri, but if the latest price bar isn't
  from *today* (IST) — i.e. a holiday — it skips the send rather than emailing a
  stale move as today's news (exit 0, logged).
- **Resilience:** Yahoo requests retry with exponential backoff (Yahoo throttles
  datacenter IPs). If price data is unavailable entirely, the agent falls back to
  a **news-only issue** — it picks the company most mentioned in today's Indian
  market headlines and writes a no-price explainer (the email shows an "📰 In
  today's headlines" badge instead of a % move). Only if *both* price and news
  are unavailable does the run fail (exit 1).
- **Failure is loud:** if there are subscribers but 0 emails actually send (bad
  credentials, provider error), the run exits non-zero so CI flags it instead of
  going green on a silent failure.
- **Duplicate guard:** a `.sent_<date>` marker prevents a double-send within the
  same container. GitHub Actions checks out fresh each run, so true cross-run
  idempotency (e.g. a manual re-run hours later) needs external state — add a
  committed marker or a tiny KV store if you need that guarantee.
