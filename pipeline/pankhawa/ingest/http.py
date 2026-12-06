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
from typing import Protocol

log = logging.getLogger("pankhawa.http")


class Http(Protocol):
    def get(self, url: str, byte_range: tuple[int, int] | None = None) -> bytes: ...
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

    def get(self, url: str, byte_range: tuple[int, int] | None = None) -> bytes:
        headers = {}
        if byte_range is not None:
            headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        return self._request(url, "GET", headers)

    def exists(self, url: str) -> bool:
        try:
            self._request(url, "HEAD", {})
        except NotFound:
            return False
        return True
