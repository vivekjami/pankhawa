"""eBird API 2.0 client (P1-SIGHT-02): recent observations per region, 1 request per second.

Needs ``EBIRD_API_KEY``. Only what the sightings job needs; nothing is stored raw.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterable, Iterator
from typing import Any, Protocol

log = logging.getLogger("pankhawa.ebird")

API = "https://api.ebird.org/v2"
MIN_INTERVAL = 1.0  # seconds between requests (A§12.1)


class HeaderHttp(Protocol):
    def get_with_headers(self, url: str, headers: dict[str, str]) -> bytes: ...


class EBird:
    def __init__(
        self,
        http: HeaderHttp,
        api_key: str,
        interval: float = MIN_INTERVAL,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not api_key:
            raise ValueError("EBIRD_API_KEY is not set")
        self.http = http
        self.key = api_key
        self.interval = interval
        self._sleep = sleep
        self._clock = clock
        self._last = -1e9

    def _throttle(self) -> None:
        wait = self._last + self.interval - self._clock()
        if wait > 0:
            self._sleep(wait)
        self._last = self._clock()

    def recent(self, region: str, back: int = 7, max_results: int = 10000) -> list[dict[str, Any]]:
        """Recent observations in a region (``IN-MH``, ``NP``...). ``back`` is days, 1-30."""
        self._throttle()
        url = f"{API}/data/obs/{region}/recent?back={back}&maxResults={max_results}&detail=simple"
        body = self.http.get_with_headers(url, {"X-eBirdApiToken": self.key})
        data = json.loads(body)
        if not isinstance(data, list):
            raise ValueError(f"eBird {region}: unexpected response")
        return data

    def recent_many(
        self, regions: Iterable[str], back: int = 7
    ) -> Iterator[tuple[str, list[dict[str, Any]]]]:
        """Yield (region, observations). A region that fails is logged and skipped."""
        for r in regions:
            try:
                yield r, self.recent(r, back)
            except (ConnectionError, ValueError) as e:
                log.warning("eBird region %s skipped: %s", r, e)
