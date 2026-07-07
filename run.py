#!/usr/bin/env python3
"""CLI for the India Listed-Companies valuation newsletter.

Examples
--------
  python run.py --sample                 # fast, representative (Nifty 50 + Next 50)
  python run.py --exchange NSE --limit 300
  python run.py --all                    # entire NSE + BSE universe (slow, resumable)
  python run.py --build-universe         # just refresh the universe file
"""
from __future__ import annotations

import argparse
import os
import sys

from svagent.agent import ValuationAgent
from svagent.config import DEFAULT
from svagent.newsletter import write_newsletter
from svagent.report import write_csv
from svagent.universe import build_universe, save_universe


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Value every listed NSE/BSE stock; publish a value-opportunities newsletter.")
    p.add_argument("--limit", type=int, default=150, help="max names to analyse (default 150)")
    p.add_argument("--all", action="store_true", help="analyse the entire universe")
    p.add_argument("--sample", action="store_true",
                   help="analyse the curated liquid large/mid-cap set (fast)")
    p.add_argument("--exchange", choices=["NSE", "BSE"], help="restrict to one exchange")
    p.add_argument("--no-bse", action="store_true", help="skip BSE in the universe build")
    p.add_argument("--top", type=int, default=25, help="rows in the shortlist")
    p.add_argument("--workers", type=int, default=DEFAULT.max_workers)
    p.add_argument("--min-mcap-cr", type=float, default=DEFAULT.min_market_cap_cr)
    p.add_argument("--as-of", default=None, help="issue date label (YYYY-MM-DD); defaults to today")
    p.add_argument("--universe-file", default="data/universe.json")
    p.add_argument("--refresh-universe", action="store_true")
    p.add_argument("--build-universe", action="store_true")
    p.add_argument("--outdir", default="output")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    cfg = DEFAULT
    cfg.max_workers = args.workers
    cfg.min_market_cap_cr = args.min_mcap_cr
    verbose = not args.quiet
    os.makedirs("data", exist_ok=True)

    need_build = (args.build_universe or args.refresh_universe
                  or (not args.sample and not os.path.exists(args.universe_file)))
    if need_build:
        universe = build_universe(include_bse=not args.no_bse, verbose=verbose)
        save_universe(universe, args.universe_file)
        print(f"[run] universe saved to {args.universe_file} ({len(universe)} names)")
        if args.build_universe:
            return 0

    agent = ValuationAgent(cfg, cache_dir="data/cache", verbose=verbose)
    if args.sample:
        from svagent.samples import liquid_universe
        results = agent.analyze(liquid_universe())
    else:
        results = agent.run(
            universe_path=args.universe_file, include_bse=not args.no_bse,
            limit=None if args.all else args.limit, exchange=args.exchange)

    ranked = agent.rank(results, investable_only=True)
    if not ranked:
        print("[run] no investable names found (lower --min-mcap-cr or raise --limit)")
        return 1

    paths = write_newsletter(ranked, args.outdir, top=args.top,
                             scanned=len(results), as_of=args.as_of)
    csv_path = os.path.join(args.outdir, "opportunities.csv")
    write_csv(ranked, csv_path)

    print(f"\n[run] analysed {len(results)} usable · {len(ranked)} investable after screens")
    print(f"[run] newsletter: {paths['markdown']} , {paths['html']}")
    print(f"[run] data:       {csv_path}\n")
    print("Top 10 opportunities:")
    for i, r in enumerate(ranked[:10], 1):
        v, f, s = r.valuation, r.fundamentals, r.scorecard
        up = f"{v.upside*100:+.0f}%" if v.upside is not None else "  n/a"
        print(f"  {i:>2}. {f.name[:32]:32s} {f.symbol:13s} score {s.composite:.3f}  upside {up}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
