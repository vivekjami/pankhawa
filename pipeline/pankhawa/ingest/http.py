"""Small HTTP layer with retry and exponential back-off, injectable for tests.

S3 answers ``503 SlowDown`` under load (ADR-011), so every request retries.
"""

from __future__ import annotations

import logging
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

log = logging.getLogger("pankhawa.http")


class Http(Protocol):
    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes: ...
    def exists(self, url: str) -> bool: ...


class NotFound(Exception):
    pass


class UrllibHttp:
    def __init__(
        self,
        retries: int = 8,
        base_delay: float = 2.0,
        max_delay: float = 60.0,
        timeout: float = 60.0,
        sleep: Callable[[float], None] = time.sleep,
        user_agent: str = "pankhawa-pipeline",
    ) -> None:
        self.retries = retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.timeout = timeout
        self.sleep = sleep
        self.user_agent = user_agent

    def _request(self, url: str, method: str, headers: dict[str, str]) -> bytes:
        headers = {"User-Agent": self.user_agent, **headers}
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(url, method=method, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310
                    return bytes(r.read())
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):
                    raise NotFound(url) from e
                last = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
            if attempt < self.retries:
                delay = min(self.base_delay * (2**attempt), self.max_delay)
                delay += random.uniform(0, delay / 4)  # jitter  # noqa: S311
                log.warning("retrying %s in %.0fs after %s", url, delay, last)
                self.sleep(delay)
        raise ConnectionError(f"giving up on {url}: {last}") from last

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        headers = {}
        if byte_range is not None:
            end = "" if byte_range[1] is None else byte_range[1]
            headers["Range"] = f"bytes={byte_range[0]}-{end}"
        return self._request(url, "GET", headers)

    def get_with_headers(self, url: str, headers: dict[str, str]) -> bytes:
        return self._request(url, "GET", headers)

    def exists(self, url: str) -> bool:
        try:
            self._request(url, "HEAD", {})
        except NotFound:
            return False
        return True


def merge_ranges(spans: list[tuple[int, int | None]]) -> list[tuple[int, int | None]]:
    """Join byte spans that touch. A span is (start, end_inclusive); end None means "to EOF"."""
    out: list[tuple[int, int | None]] = []
    for start, end in sorted(spans, key=lambda s: s[0]):
        if out and out[-1][1] is not None and out[-1][1] + 1 == start:
            out[-1] = (out[-1][0], end)
        else:
            out.append((start, end))
    return out


def download_ranges(
    http: Http, url: str, ranges: list[tuple[int, int | None]], workers: int = 6
) -> bytes:
    """Fetch ranges in parallel (each request costs ~1.4 s of latency) and join in order."""
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(ranges)))) as pool:
        return b"".join(pool.map(lambda r: http.get(url, r), ranges))
