"""balldontlie API client (free tier: 5 requests/minute). GET only.

The key travels only in the Authorization header, never in the URL, and is never put in
an error message. Errors raise BdlError so a failed fetch is visible to the caller.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional

import requests

BASE = "https://api.balldontlie.io/v1"
MIN_INTERVAL = 12.5      # seconds between requests: 5/min on the free tier, with margin
MAX_429 = 6              # consecutive 429s before giving up
PER_PAGE = 100
TIMEOUT = 30
KEY_ENV = "BALLDONTLIE_API_KEY"
KEY_FILE = Path(__file__).resolve().parent.parent / "data_local" / "balldontlie.key"


class BdlError(RuntimeError):
    pass


def load_bdl_key(env: Mapping[str, str] = os.environ, path: Path = KEY_FILE) -> str:
    key = (env.get(KEY_ENV) or "").strip()
    if key:
        return key
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    raise RuntimeError(f"balldontlie key missing: set {KEY_ENV} or create data_local/balldontlie.key")


class Client:
    def __init__(self, key: str, session=None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self._key = key
        self.session = session or requests.Session()
        self._sleep, self._clock = sleep, clock
        self._last: Optional[float] = None

    def _throttle(self) -> None:
        if self._last is not None:
            wait = MIN_INTERVAL - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    def get(self, path: str, params: dict) -> dict:
        url = f"{BASE}/{path.lstrip('/')}"
        for attempt in range(1, MAX_429 + 1):
            self._throttle()
            try:
                r = self.session.get(url, headers={"Authorization": self._key}, params=params,
                                     timeout=TIMEOUT)
            except requests.RequestException as exc:
                raise BdlError(f"balldontlie GET /{path} failed: {type(exc).__name__}") from None
            if r.status_code == 429:
                if attempt == MAX_429:
                    break
                self._sleep(60.0 * attempt)
                continue
            if r.status_code != 200:
                raise BdlError(f"balldontlie GET /{path} returned HTTP {r.status_code}")
            return r.json()
        raise BdlError(f"balldontlie GET /{path}: rate limited {MAX_429} times in a row")

    def iter_games(self, params: dict) -> Iterator[dict]:
        """Every game matching params, following next_cursor."""
        cursor = None
        while True:
            p = dict(params, per_page=PER_PAGE)
            if cursor is not None:
                p["cursor"] = cursor
            page = self.get("games", p)
            yield from page.get("data") or []
            cursor = (page.get("meta") or {}).get("next_cursor")
            if not cursor:
                return


def default_client() -> Client:
    return Client(load_bdl_key())
