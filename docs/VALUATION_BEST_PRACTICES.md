# Valuation Best Practices — the methodology this engine implements

The reference the agent is built on: the established practitioner canon
(Aswath Damodaran; Benjamin Graham; McKinsey's *Valuation*; Joel Greenblatt;
Joseph Piotroski) distilled into the concrete rules the code applies. Guiding
principle: **price is what you pay, value is what you get** — and *a valuation
you cannot explain is one you should not trust*.

Twelve valuation models run per stock; each is a few transparent lines, blended
and cross-checked. This document is organised by model family and states, for
each, the formula, when it applies, and its failure mode.

---

## 1. The three lenses (and why we triangulate)

| Lens | Question | Models here | Fails when |
|------|----------|-------------|-----------|
| **Intrinsic / cash-flow** | What are future cash flows worth today? | FCFF DCF, FCFE DCF, owner earnings, DDM | growth & discount-rate inputs are wrong |
| **Excess-return** | Does it earn above its cost of capital? | Residual income, justified P/B, ROIC−WACC/EVA | book value is distorted |
| **Relative** | What do buyers pay for comparable assets? | Sector PE, EV/EBITDA, EV/Sales, PEG | the whole sector is mispriced |
| **Asset / floor** | Downside floor | Graham number, net-net proxy | ignores going-concern earning power |

No single number. When the lenses agree, confidence is high; when they diverge,
the divergence *is* the signal.

---

## 2. Discount rates (done explicitly)

- **Cost of equity — CAPM:** `Re = risk_free + β·ERP`. India 10Y G-Sec ≈ 7%,
  Damodaran India ERP ≈ 5.5%, β clamped to [0.5, 2.0].
- **Cost of debt — synthetic:** `Rd = risk_free + spread`, where the spread
  scales with leverage (D/E). After-tax: `Rd·(1−tax)`, tax ≈ 25%.
- **WACC:** `(E/V)·Re + (D/V)·Rd·(1−tax)`, with E = market cap, D = total debt.
  Used to discount **unlevered (FCFF)** cash flows. Floored just above terminal
  growth so the Gordon terminal stays well-defined.

FCFE cash flows are discounted at **Re**; FCFF/enterprise cash flows at **WACC**.
Mixing these up is the most common DCF error — the engine keeps them separate.

---

## 3. Cash-flow models

### 3a. FCFF enterprise DCF (discounted at WACC)
`FCFF ≈ levered FCF + after-tax interest` (we add back interest to unlever the
reported free cash flow; when FCF is missing we fall back to NOPAT = EBIT·(1−tax)).
Ten-year explicit forecast with growth **fading** toward terminal, plus a Gordon
terminal; discounted at WACC to an enterprise value, then bridged to equity by
**adding net cash**. Terminal growth ≤ long-run nominal GDP (~5%).

### 3b. FCFE equity DCF (discounted at Re)
The same machinery on **equity** free cash flow, discounted at the cost of
equity. Kept as an independent cross-check on 3a.

### 3c. Owner earnings (Buffett)
Capitalises free cash flow (Buffett's "owner earnings" proxy) at the cost of
equity with modest growth: `OE·(1+g)/(Re−g)`.

> **Terminal value dominates** any DCF (typically 60–80% of value), which is
> exactly why none of these is trusted alone.

---

## 4. Excess-return models (the McKinsey core)

Value is created only when a company earns **more than its cost of capital**.

### 4a. Residual income (RIM), two-stage
`V = BVPS + Σ (ROE − Re)·BVPS_t / (1+Re)^t + terminal`. Book value grows at the
sustainable rate `g = ROE·retention`. **This is the right model for financials**,
whose value lives in book equity and spread, not in EV/EBITDA.

### 4b. Justified P/B (closed form)
`P/B* = (ROE − g)/(Re − g)` → fair value = `P/B*·BVPS`. A high-ROE franchise
*should* trade above book; this quantifies how much.

### 4c. ROIC vs WACC / EVA
`ROIC = NOPAT / invested capital`; the **economic spread `ROIC − WACC`** is
reported for every name. Positive = genuine value creation (an economic moat,
made measurable); negative = the company destroys capital as it grows. Feeds the
quality read and the newsletter's "value creators" framing.

---

## 5. Relative models (against the company's own sector)

Multiples only mean something versus the **right comparison set**, so the engine
computes **sector medians across the entire scanned universe** and re-rates each
company to them:

- **Sector PE** → `fair PE × EPS` (profitable, stable earners).
- **EV/EBITDA** → implied EV = `median·EBITDA`, bridged to equity by net cash
  (capital-structure-neutral; **skipped for financials**).
- **EV/Sales** → for thin- or negative-margin names where earnings multiples break.
- **PEG** → fair PE ≈ growth-in-percent (PEG ≈ 1 is "fair"), capped so we never
  pay 60× on faith.

The trap: relative valuation inherits the market's mood — anchored always by the
intrinsic and excess-return lenses.

---

## 6. Dividend model — two-stage (H-model)

`V = D0·[(1+gL) + H·(gS − gL)] / (Re − gL)`, where `gS` is near-term growth,
`gL` terminal, and `H` half the high-growth period. Smoothly transitions from a
high initial growth rate to a sustainable one — more realistic than single-stage
Gordon for dividend compounders. Returns nothing for non-payers.

---

## 7. Graham floor & margin of safety

- **Graham revised:** `V = EPS·(8.5 + 2g)·4.4/Y` (Y = AAA yield).
- **Graham number:** `√(22.5·EPS·BVPS)` — a conservative deep-value **floor**,
  reported as a diagnostic, not a target.
- **Net-net proxy:** the strict **net-cash-per-share** floor (true NCAV needs
  balance-sheet detail this data source no longer exposes); names trading below
  net cash are flagged as deep-value.
- **Margin of safety:** a name is only "buy-worthy" when blended intrinsic value
  sits **≥ 25% above price** — upside below that is inside the model's own error.

---

## 8. Greenblatt Magic Formula

Rank the universe on two axes and combine: **earnings yield (EBIT/EV)** — how
cheap — and **return on capital (ROIC)** — how good. Buying cheap *and*
high-return businesses has historically outperformed either alone. The engine
converts each name's earnings-yield and ROIC to **cross-universe percentiles**
and folds the blend into the composite score (15% weight).

---

## 9. Reverse DCF (the discipline that catches hype)

Instead of "what is it worth," solve for **the growth the current price implies**.
The engine back-solves the FCFE-DCF for the near-term growth rate that equates
model value to market price. If a mature company's price implies >18% long-run
growth, it is **priced for perfection** — surfaced on the newsletter watch-list.

---

## 10. Quality, health & handling special cases

- **Piotroski F-score** (7-point subset from available fields): positive ROA,
  positive operating cash flow, CFO > net income (low accruals), current ratio
  > 1, D/E < 100%, gross margin > 20%, revenue growth > 0. Buying cheap stocks
  *with high F-scores* beats buying cheap stocks blindly.
- **Financials** are valued on **P/B + residual income + DDM only** — never
  EV/EBITDA or FCFF — and the leverage screen is disabled (leverage is their
  business model, judged instead on liquidity/returns).
- **Cyclicals** (materials, energy, industrials) use **through-cycle normalised
  earnings** (`revenue/share × conservative sector margin`) and capped growth, so
  we don't capitalise peak-of-cycle profits. This directly fixes the "every
  commodity looks 200% undervalued at the top" failure mode.

---

## 11. How it all combines

1. **Screen (hard gates):** market-cap floor, positive earnings, extreme leverage
   (non-financials) — removes noise and obvious value traps.
2. **Value (12 models, blended):** weighted blend → one intrinsic value + upside;
   analyst targets discounted 30% (sell-side optimism). Financials use a
   financials-only weight set.
3. **Score (5 axes):** `composite = 0.40·upside + 0.22·quality + 0.13·solvency +
   0.10·momentum + 0.15·magic_formula`, each normalised 0–1.
4. **Rank & publish** the investable names, each with a transparent thesis, a
   margin-of-safety flag, and the reverse-DCF / ROIC−WACC diagnostics.

Weights live in `svagent/config.py`, tunable to a mandate (deep-value raises
`upside`; quality-growth raises `quality`/`magic_formula`).

---

## 12. Data-optional models (activate with fuller statements)

`altman_z()` (distress) and `beneish_m()` (earnings-manipulation) are implemented
but **require balance-sheet / two-year statement line items** that the current
free data source no longer exposes. They return "n/a — needs statements" rather
than fabricate a number, and activate automatically when a statements feed is
wired in. True Graham **NCAV net-net** and **sum-of-the-parts** are in the same
category (SOTP needs segment data); the net-cash floor is used as the available
proxy today. **We do not print a distress or manipulation score we cannot
compute** — that discipline matters more than the checkbox.

---

## 13. Honest limitations (state these every time)

- **Data quality drives everything.** Public consolidated fundamentals; no catch
  for restatements, one-offs or accounting games. Outputs are a *ranked research
  queue*, not verdicts.
- **Point-in-time snapshot.** Trailing figures lag; a cheap PE can be a
  stale-earnings mirage before a downgrade.
- **Extreme upside is a flag, not a find.** >200% modelled upside almost always
  means a broken input; the engine labels these for manual review.
- **Not investment advice.** Models and benchmarks are estimates; realized
  returns depend on execution and future fundamentals. Do your own due diligence.

---

## Sources

- **Aswath Damodaran** (NYU Stern), *Investment Valuation* — DCF discipline, cost
  of capital, terminal value, relative valuation, country risk premia.
- **McKinsey & Company**, *Valuation: Measuring and Managing the Value of
  Companies* — ROIC-vs-WACC economic profit as the master value driver.
- **Benjamin Graham**, *The Intelligent Investor* / *Security Analysis* — margin
  of safety, Graham number & revised formula, net-net investing.
- **Joel Greenblatt**, *The Little Book That Beats the Market* — the Magic Formula.
- **Joseph D. Piotroski** (2000) — the F-score quality overlay.
- **Edward Altman** (1968) & **Messod Beneish** (1999) — Z-score / M-score screens.
- **CFA Institute**, *Equity Asset Valuation* — the model taxonomy and multiple selection.
