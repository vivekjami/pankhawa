"""Upload staged files to Cloudflare R2 (ARCHITECTURE §7.4, §8.2).

Rules enforced here:
- Cache headers by path pattern (§8.2).
- Immutable files first, mutable index files next, ``v1/manifest.json`` LAST, so a visitor
  never sees a manifest pointing at files that are not there yet.
- Immutable paths are never overwritten with different content (new data means a new path).
- Files whose sha256 is already recorded in the state ledger are skipped.
- ``dry_run`` uploads nothing and records nothing.
"""

from __future__ import annotations

import hashlib
import mimetypes
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pankhawa.state import State

MANIFEST_KEY = "v1/manifest.json"
HOURLY_KEYS = frozenset({"v1/skill/index.json", "v1/tracks/index.json", "v1/species/index.json"})

CACHE_MANIFEST = "public, max-age=60, stale-while-revalidate=300"
CACHE_INDEX = "public, max-age=3600"
CACHE_IMMUTABLE = "public, max-age=31536000, immutable"

_EXTRA_TYPES = {
    ".pmtiles": "application/octet-stream",
    ".pbf": "application/x-protobuf",
    ".fgb": "application/octet-stream",
    ".json": "application/json",
    ".png": "image/png",
}


class S3Client(Protocol):
    def put_object(self, **kwargs: Any) -> Any: ...
    def head_object(self, **kwargs: Any) -> Any: ...


class ImmutableChangedError(RuntimeError):
    """An immutable path already published with different content."""


# Daily files that a later run the same day may replace (sightings run twice a day).
REPLACEABLE_PREFIXES = ("v1/sightings/",)


def cache_control(key: str) -> str:
    if key == MANIFEST_KEY:
        return CACHE_MANIFEST
    if key in HOURLY_KEYS or key.startswith(REPLACEABLE_PREFIXES):
        return CACHE_INDEX
    return CACHE_IMMUTABLE


def is_immutable(key: str) -> bool:
    return cache_control(key) == CACHE_IMMUTABLE


def content_type(key: str) -> str:
    suffix = Path(key).suffix.lower()
    return _EXTRA_TYPES.get(suffix) or mimetypes.guess_type(key)[0] or "application/octet-stream"


def upload_order(key: str) -> tuple[int, str]:
    """Immutable files, then hourly indexes, then the manifest; alphabetical inside a group."""
    group = 2 if key == MANIFEST_KEY else 1 if key in HOURLY_KEYS else 0
    return group, key


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class SyncResult:
    uploaded: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    would_upload: list[str] = field(default_factory=list)


class R2Publisher:
    def __init__(
        self,
        client: S3Client,
        bucket: str,
        state: State,
        root: Path,
        dry_run: bool = False,
        prefix: str = "",
    ) -> None:
        self.client = client
        self.bucket = bucket
        self.state = state
        self.root = root
        self.dry_run = dry_run
        self.prefix = prefix  # for example "test/" in integration tests

    def key_for(self, path: Path) -> str:
        return path.resolve().relative_to(self.root.resolve()).as_posix()

    def sync(self, paths: Iterable[Path]) -> SyncResult:
        """Upload the given files (absolute, under ``root``) in the safe order."""
        items = sorted(((self.key_for(p), p) for p in paths), key=lambda kp: upload_order(kp[0]))
        result = SyncResult()
        for key, path in items:
            digest = sha256_file(path)
            ledger_key = self.prefix + key
            if self.state.is_published(ledger_key, digest):
                result.skipped.append(key)
                continue
            previous = self.state.published_sha(ledger_key)
            if previous is not None and is_immutable(key):
                raise ImmutableChangedError(
                    f"{key} is immutable and already published with different content"
                )
            if self.dry_run:
                result.would_upload.append(key)
                continue
            self.client.put_object(
                Bucket=self.bucket,
                Key=ledger_key,
                Body=path.read_bytes(),
                ContentType=content_type(key),
                CacheControl=cache_control(key),
                Metadata={"sha256": digest},
            )
            self.state.mark_published(ledger_key, digest)
            result.uploaded.append(key)
        return result


def make_client(account_id: str, access_key_id: str, secret_access_key: str) -> S3Client:
    import boto3

    client: S3Client = boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        region_name="auto",
    )
    return client
