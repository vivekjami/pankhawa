import os
from pathlib import Path
from typing import Any

import pytest

from pankhawa.publish import r2
from pankhawa.state import State


class FakeClient:
    def __init__(self) -> None:
        self.puts: list[dict[str, Any]] = []

    def put_object(self, **kwargs: Any) -> None:
        self.puts.append(kwargs)

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        for p in self.puts:
            if p["Key"] == kwargs["Key"]:
                return {"CacheControl": p["CacheControl"], "ContentType": p["ContentType"]}
        raise KeyError(kwargs["Key"])


def stage(root: Path, files: dict[str, bytes]) -> list[Path]:
    out = []
    for key, data in files.items():
        p = root / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        out.append(p)
    return out


FILES = {
    "v1/manifest.json": b'{"schema":1}',
    "v1/wind/ifs-20261206T00Z/meta.json": b"{}",
    "v1/wind/ifs-20261206T00Z/r25/p850/20261206T00Z.png": b"\x89PNG",
    "v1/skill/index.json": b'{"seasons":[]}',
    "tiles/southasia.pmtiles": b"pm",
}


def test_cache_control_rules() -> None:
    assert r2.cache_control("v1/manifest.json") == "public, max-age=60, stale-while-revalidate=300"
    hourly = ("v1/skill/index.json", "v1/tracks/index.json", "v1/sightings/2026-12-05.json")
    for k in hourly:
        assert r2.cache_control(k) == "public, max-age=3600" and not r2.is_immutable(k)
    for k in ("v1/wind/x/meta.json", "tiles/southasia.pmtiles", "v1/outlook/r/night1.png"):
        assert r2.cache_control(k) == "public, max-age=31536000, immutable"


def test_content_types() -> None:
    assert r2.content_type("a.json") == "application/json"
    assert r2.content_type("a.png") == "image/png"
    assert r2.content_type("a.pbf") == "application/x-protobuf"
    assert r2.content_type("a.unknown") == "application/octet-stream"


def test_manifest_uploaded_last_and_headers_set(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, FILES)
    res = r2.R2Publisher(client, "bkt", state, tmp_path).sync(paths)
    keys = [p["Key"] for p in client.puts]
    assert keys[-1] == "v1/manifest.json"
    assert keys[-2] == "v1/skill/index.json"
    assert sorted(res.uploaded) == sorted(FILES)
    by_key = {p["Key"]: p for p in client.puts}
    assert by_key["v1/manifest.json"]["CacheControl"] == r2.CACHE_MANIFEST
    assert by_key["tiles/southasia.pmtiles"]["CacheControl"] == r2.CACHE_IMMUTABLE
    assert by_key["v1/manifest.json"]["Bucket"] == "bkt"


def test_second_sync_is_a_noop(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, FILES)
    pub = r2.R2Publisher(client, "bkt", state, tmp_path)
    pub.sync(paths)
    n = len(client.puts)
    res = pub.sync(paths)
    assert len(client.puts) == n
    assert sorted(res.skipped) == sorted(FILES)


def test_manifest_reuploaded_when_changed(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, FILES)
    pub = r2.R2Publisher(client, "bkt", state, tmp_path)
    pub.sync(paths)
    (tmp_path / "v1/manifest.json").write_bytes(b'{"schema":1,"stale":false}')
    res = pub.sync(paths)
    assert res.uploaded == ["v1/manifest.json"]


def test_immutable_file_cannot_change(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, FILES)
    pub = r2.R2Publisher(client, "bkt", state, tmp_path)
    pub.sync(paths)
    (tmp_path / "v1/wind/ifs-20261206T00Z/meta.json").write_bytes(b'{"changed":true}')
    before = len(client.puts)
    with pytest.raises(r2.ImmutableChangedError):
        pub.sync(paths)
    assert len(client.puts) == before


def test_dry_run_uploads_and_records_nothing(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, FILES)
    res = r2.R2Publisher(client, "bkt", state, tmp_path, dry_run=True).sync(paths)
    assert client.puts == []
    assert sorted(res.would_upload) == sorted(FILES)
    assert state.published_paths() == []


def test_prefix_applies_to_keys_and_ledger(tmp_path: Path) -> None:
    client, state = FakeClient(), State()
    paths = stage(tmp_path, {"v1/manifest.json": b"{}"})
    r2.R2Publisher(client, "bkt", state, tmp_path, prefix="test/").sync(paths)
    assert client.puts[0]["Key"] == "test/v1/manifest.json"
    assert state.published_paths() == ["test/v1/manifest.json"]


@pytest.mark.skipif(not os.environ.get("R2_ACCOUNT_ID"), reason="needs real R2 credentials")
def test_integration_upload_and_read_back_headers(tmp_path: Path) -> None:
    """Uploads to the `test/` prefix of the real bucket and reads the headers back."""
    client = r2.make_client(
        os.environ["R2_ACCOUNT_ID"],
        os.environ["R2_ACCESS_KEY_ID"],
        os.environ["R2_SECRET_ACCESS_KEY"],
    )
    paths = stage(tmp_path, {"v1/manifest.json": b'{"schema":1}'})
    pub = r2.R2Publisher(
        client, os.environ.get("R2_BUCKET", "pankhawa-data"), State(), tmp_path, prefix="test/"
    )
    pub.sync(paths)
    head = client.head_object(Bucket=pub.bucket, Key="test/v1/manifest.json")
    assert head["CacheControl"] == r2.CACHE_MANIFEST
