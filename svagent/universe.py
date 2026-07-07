"""Build the investable universe of every listed NSE + BSE equity.

Sources (the exchanges' own published master files):
  * NSE : https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv
  * BSE : https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w (Equity, Active)

Dual-listed companies are deduplicated by ISIN; NSE is preferred as the primary
quote while the BSE scrip code is retained.
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, asdict
from typing import Optional

import requests

NSE_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
BSE_URL = (
    "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w"
    "?Group=&Scripcode=&industry=&segment=Equity&status=Active"
)
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


@dataclass
class Listing:
    isin: str
    name: str
    nse_symbol: Optional[str] = None
    bse_code: Optional[str] = None
    bse_id: Optional[str] = None
    exchanges: str = ""

    @property
    def primary_exchange(self) -> str:
        return "NSE" if self.nse_symbol else "BSE"

    @property
    def yahoo_symbol(self) -> str:
        if self.nse_symbol:
            return f"{self.nse_symbol}.NS"
        return f"{self.bse_code}.BO"


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": _UA, "Accept": "*/*"})
    return s


def fetch_nse(sess: Optional[requests.Session] = None, timeout: int = 30) -> list[Listing]:
    sess = sess or _session()
    r = sess.get(NSE_URL, timeout=timeout)
    r.raise_for_status()
    out: list[Listing] = []
    for row in csv.DictReader(io.StringIO(r.text)):
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        if row.get("SERIES") != "EQ":
            continue
        isin = row.get("ISIN NUMBER", "")
        if not isin:
            continue
        out.append(Listing(isin=isin, name=row.get("NAME OF COMPANY", ""),
                           nse_symbol=row.get("SYMBOL"), exchanges="NSE"))
    return out


def fetch_bse(sess: Optional[requests.Session] = None, timeout: int = 40) -> list[Listing]:
    sess = sess or _session()
    r = sess.get(BSE_URL, headers={"Referer": "https://www.bseindia.com/"},
                 timeout=timeout, allow_redirects=True)
    r.raise_for_status()
    out: list[Listing] = []
    for row in r.json():
        isin = (row.get("ISIN_NUMBER") or "").strip()
        if not isin:
            continue
        out.append(Listing(
            isin=isin,
            name=(row.get("Issuer_Name") or row.get("Scrip_Name") or "").strip(),
            bse_code=str(row.get("SCRIP_CD") or "").strip() or None,
            bse_id=(row.get("scrip_id") or "").strip() or None,
            exchanges="BSE",
        ))
    return out


def build_universe(include_bse: bool = True, verbose: bool = True) -> list[Listing]:
    sess = _session()
    by_isin: dict[str, Listing] = {}

    nse = fetch_nse(sess)
    if verbose:
        print(f"[universe] NSE EQ listings: {len(nse)}")
    for lst in nse:
        by_isin[lst.isin] = lst

    if include_bse:
        try:
            bse = fetch_bse(sess)
            if verbose:
                print(f"[universe] BSE active equities: {len(bse)}")
            merged = 0
            for lst in bse:
                cur = by_isin.get(lst.isin)
                if cur is None:
                    by_isin[lst.isin] = lst
                else:
                    cur.bse_code = cur.bse_code or lst.bse_code
                    cur.bse_id = cur.bse_id or lst.bse_id
                    cur.exchanges = "NSE,BSE"
                    merged += 1
            if verbose:
                print(f"[universe] dual-listed (merged by ISIN): {merged}")
        except Exception as exc:
            if verbose:
                print(f"[universe] WARNING: BSE fetch failed ({exc}); continuing NSE-only")

    universe = sorted(by_isin.values(), key=lambda l: l.name.lower())
    if verbose:
        print(f"[universe] total unique companies: {len(universe)}")
    return universe


def save_universe(universe: list[Listing], path: str) -> None:
    with open(path, "w") as fh:
        json.dump([asdict(l) for l in universe], fh, indent=2)


def load_universe(path: str) -> list[Listing]:
    with open(path) as fh:
        return [Listing(**row) for row in json.load(fh)]


if __name__ == "__main__":
    u = build_universe()
    print("sample:", u[0])
