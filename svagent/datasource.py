"""Yahoo Finance client (works for .NS and .BO): crumb handshake, cache,
rate-limiting, retry with backoff. Only the stdlib + `requests` are needed;
`requests` honours the environment proxy and CA bundle automatically.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import requests

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

_MODULES = ",".join([
    "price", "summaryDetail", "defaultKeyStatistics",
    "financialData", "summaryProfile",
])


@dataclass
class RateLimiter:
    min_interval: float
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _next_at: float = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_at:
                time.sleep(self._next_at - now)
                now = time.monotonic()
            self._next_at = now + self.min_interval


class YahooClient:
    def __init__(self, cache_dir: str, *, min_interval: float = 0.2,
                 retries: int = 4, cache_ttl_hours: float = 20.0):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.retries = retries
        self.cache_ttl = cache_ttl_hours * 3600
        self.limiter = RateLimiter(min_interval)
        self._crumb: Optional[str] = None
        self._crumb_lock = threading.Lock()
        self._local = threading.local()

    @property
    def session(self) -> requests.Session:
        s = getattr(self._local, "session", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"User-Agent": _UA, "Accept": "application/json,*/*"})
            self._local.session = s
        return s

    def _ensure_crumb(self, force: bool = False) -> str:
        with self._crumb_lock:
            if self._crumb and not force:
                return self._crumb
            sess = self.session
            try:
                sess.get("https://fc.yahoo.com", timeout=15)
            except requests.RequestException:
                pass
            r = sess.get("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=15)
            crumb = r.text.strip()
            if r.status_code != 200 or not crumb or "<" in crumb:
                raise RuntimeError(f"could not obtain Yahoo crumb (status {r.status_code})")
            self._crumb = crumb
            return crumb

    def _cache_path(self, key: str) -> str:
        safe = key.replace("/", "_").replace(":", "_")
        return os.path.join(self.cache_dir, f"{safe}.json")

    def _read_cache(self, key: str) -> Optional[dict]:
        path = self._cache_path(key)
        if not os.path.exists(path):
            return None
        if self.cache_ttl and (time.time() - os.path.getmtime(path)) > self.cache_ttl:
            return None
        try:
            with open(path) as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return None

    def _write_cache(self, key: str, payload: dict) -> None:
        try:
            with open(self._cache_path(key), "w") as fh:
                json.dump(payload, fh)
        except OSError:
            pass

    def _get(self, url: str, params: dict, *, needs_crumb: bool) -> Optional[dict]:
        backoff = 1.0
        for _ in range(self.retries):
            if needs_crumb:
                params = {**params, "crumb": self._ensure_crumb()}
            self.limiter.wait()
            try:
                r = self.session.get(url, params=params, timeout=25)
            except requests.RequestException:
                time.sleep(backoff); backoff *= 2; continue
            if r.status_code == 200:
                try:
                    return r.json()
                except json.JSONDecodeError:
                    return None
            if r.status_code == 401 and needs_crumb:
                self._ensure_crumb(force=True); continue
            if r.status_code in (429, 500, 502, 503):
                time.sleep(backoff); backoff *= 2; continue
            if r.status_code == 404:
                return None
            time.sleep(backoff); backoff *= 2
        return None

    def quote_summary(self, symbol: str, *, use_cache: bool = True) -> Optional[dict]:
        key = f"qs_{symbol}"
        if use_cache:
            cached = self._read_cache(key)
            if cached is not None:
                return cached or None
        url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{symbol}"
        data = self._get(url, {"modules": _MODULES}, needs_crumb=True)
        result = None
        if data and data.get("quoteSummary", {}).get("result"):
            result = data["quoteSummary"]["result"][0]
        self._write_cache(key, result or {})
        return result

    def chart(self, symbol: str, *, rng: str = "1y", interval: str = "1d",
              use_cache: bool = True) -> Optional[dict]:
        key = f"chart_{symbol}_{rng}_{interval}"
        if use_cache:
            cached = self._read_cache(key)
            if cached is not None:
                return cached or None
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        data = self._get(url, {"range": rng, "interval": interval}, needs_crumb=False)
        result = None
        if data and data.get("chart", {}).get("result"):
            result = data["chart"]["result"][0]
        self._write_cache(key, result or {})
        return result


def raw(node: Any, key: str, default: Any = None) -> Any:
    """Pull the numeric ``raw`` value out of Yahoo's boxed {raw, fmt} fields.

    Yahoo occasionally returns a bare string (e.g. "Infinity" or a formatted
    number) instead of a boxed numeric; coerce to float so downstream arithmetic
    and comparisons never hit a str/int TypeError. Non-numeric values become the
    default. (Used only for numeric fields — text fields are read via .get().)
    """
    if not isinstance(node, dict):
        return default
    v = node.get(key)
    if isinstance(v, dict):
        v = v.get("raw", default)
    if v is None or isinstance(v, bool):
        return default
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if f == f and f not in (float("inf"), float("-inf")) else default  # drop NaN/inf
