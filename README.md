# 📈 Newsletter — India Listed-Companies Value Opportunities

An autonomous valuation engine that looks at **every listed stock on the NSE and
BSE**, values each one across **twelve valuation models**, ranks the best
risk-adjusted upside, and publishes a **research newsletter** (Markdown + a
self-contained HTML page).

> ⚠️ **Educational research, not investment advice.** Outputs are a ranked
> research queue produced from public data and transparent models. Do your own
> due diligence. See the limitations section of the methodology doc.

---

## What it does

```
  NSE EQUITY_L.csv ─┐
                    ├─ Universe (dedup by ISIN) ─ Fetch fundamentals + prices
  BSE ListofScrip  ─┘      5,000+ companies          (Yahoo Finance, cached)
                                                             │
                                                             ▼
   Publish newsletter ◄─ Composite score ◄─ Value each name across 12 models
   (Markdown + HTML)      (upside · quality ·      + sector-relative context
                           solvency · momentum ·   + Magic-Formula ranking
                           Magic Formula)          + reverse-DCF diagnostics
```

**Twelve valuation models per stock**, blended and cross-checked:

| Family | Models |
|--------|--------|
| Cash-flow | FCFF DCF (at WACC), FCFE DCF, owner earnings |
| Excess-return | Residual income (RIM), justified P/B, ROIC−WACC / EVA |
| Relative | Sector PE, EV/EBITDA, EV/Sales, PEG |
| Dividend | Two-stage (H-model) DDM |
| Graham | Revised intrinsic value, Graham number, net-net proxy |
| Diagnostics | Reverse DCF (implied growth), Magic Formula |

Plus the discipline that makes the ranking trustworthy:
- **Financials** valued on P/B + residual income + DDM (never EV/EBITDA or FCFF);
  leverage screen disabled.
- **Cyclicals** valued on **through-cycle normalised earnings** so commodities
  don't all look "200% undervalued" at the top of the cycle.
- **Reverse DCF** flags names *priced for perfection*; **ROIC−WACC** flags genuine
  economic-profit creators.
- Hard screening gates + a quality/Magic-Formula overlay so **value traps don't rank**.

Full methodology and sources (Damodaran, McKinsey, Graham, Greenblatt, Piotroski)
in [`docs/VALUATION_BEST_PRACTICES.md`](docs/VALUATION_BEST_PRACTICES.md).

---

## Quick start

```bash
pip install -r requirements.txt

# Fast, representative issue: curated liquid large/mid-caps (Nifty 50 + Next 50)
python run.py --sample

# First N of the full listed universe
python run.py --limit 300

# The entire NSE + BSE universe (slow; thousands of names, resumable via cache)
python run.py --all
```

Outputs land in `output/`:
- `newsletter.md` — the Markdown newsletter (top pick, shortlist, sector leaders, watch-list)
- `newsletter.html` — a standalone, responsive, light/dark HTML newsletter
- `opportunities.csv` — the full scored table for your own filtering

A sample issue is checked in under [`output/`](output/).

---

## Layout

```
newsletter_india_listed-companies/
├── run.py                              # CLI entry point
├── requirements.txt
├── docs/VALUATION_BEST_PRACTICES.md    # methodology & sources
├── svagent/
│   ├── config.py            # every tunable assumption + model/score weights
│   ├── universe.py          # NSE + BSE universe build (dedup by ISIN)
│   ├── datasource.py        # Yahoo client: crumb flow, cache, rate-limit, retry
│   ├── fundamentals.py      # raw JSON → typed record + derived quantities
│   ├── valuation.py         # the 12 models + diagnostics
│   ├── scoring.py           # quality/solvency/momentum/Magic + composite
│   ├── agent.py             # orchestrator: fetch → value → score → rank
│   ├── newsletter.py        # Markdown + HTML newsletter renderer
│   ├── report.py            # CSV export
│   └── samples.py           # curated liquid watchlist
└── output/                  # generated newsletter + data
```

---

## Configuration

All macro assumptions (risk-free rate, ERP, tax, terminal growth), the two model
weight sets (standard vs financials), the composite score weights and the
screening gates live in [`svagent/config.py`](svagent/config.py).

| Flag | Meaning |
|------|---------|
| `--sample` | curated liquid Nifty 50 + Next 50 set (fast) |
| `--limit N` / `--all` | how many names to analyse (`--all` = every listed stock) |
| `--exchange NSE\|BSE` | restrict to one exchange |
| `--min-mcap-cr X` | market-cap floor in ₹ crore (default 500) |
| `--top N` | rows in the shortlist |
| `--as-of YYYY-MM-DD` | issue-date label |
| `--refresh-universe` | rebuild the universe before analysing |

---

_Data: NSE & BSE published master lists; fundamentals via Yahoo Finance. Not
affiliated with either exchange or a registered advisor. Research and education only._
