"""HTTP 用戶端：每個網站各自限速、失敗自動重試。"""
from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlparse

import requests

import config

log = logging.getLogger("net")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 PokeCardPriceTracker/1.0 (personal use)"
)


class HttpError(Exception):
    def __init__(self, url: str, status: int | None, msg: str = ""):
        super().__init__(f"{status} {url} {msg}".strip())
        self.url = url
        self.status = status


class Client:
    def __init__(self) -> None:
        self._local = threading.local()
        self._locks: dict[str, threading.Lock] = {}
        self._next_ok: dict[str, float] = {}
        self._guard = threading.Lock()
        self.stats: dict[str, int] = {}

    def _session(self) -> requests.Session:
        s = getattr(self._local, "s", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "zh-TW,ja;q=0.8,en;q=0.6"})
            self._local.s = s
        return s

    def _wait_turn(self, host: str) -> None:
        with self._guard:
            lock = self._locks.setdefault(host, threading.Lock())
        interval = config.MIN_INTERVAL.get(host, config.DEFAULT_INTERVAL)
        with lock:
            now = time.monotonic()
            wait = self._next_ok.get(host, 0) - now
            if wait > 0:
                time.sleep(wait)
            self._next_ok[host] = time.monotonic() + interval

    def get(self, url: str, params: dict | None = None, headers: dict | None = None,
            kind: str = "json", retries: int = 4):
        host = urlparse(url).netloc
        last: Exception | None = None
        for attempt in range(retries):
            self._wait_turn(host)
            with self._guard:
                self.stats[host] = self.stats.get(host, 0) + 1
            try:
                r = self._session().get(url, params=params, headers=headers, timeout=30)
            except requests.RequestException as e:
                last = e
                time.sleep(3 * 2 ** attempt)
                continue
            if r.status_code == 200:
                if kind == "json":
                    try:
                        return r.json()
                    except ValueError as e:
                        raise HttpError(url, 200, "回應不是 JSON") from e
                return r.text
            if r.status_code in (429, 500, 502, 503, 504):
                last = HttpError(url, r.status_code)
                log.warning("%s 回應 %s，%s 秒後重試", host, r.status_code, 5 * 2 ** attempt)
                time.sleep(5 * 2 ** attempt)
                continue
            raise HttpError(url, r.status_code)
        if isinstance(last, HttpError):
            raise last
        raise HttpError(url, None, str(last))
