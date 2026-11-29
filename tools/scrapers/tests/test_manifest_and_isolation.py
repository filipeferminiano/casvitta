from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

import pytest

from casvitta_crawl.isolation import allowed_to_run, shared_secrets
from casvitta_crawl.manifest import MANIFEST, RunWriter

FIXTURE = Path(__file__).parent / "fixtures" / "manifest_v1.json"


def test_the_manifest_lists_every_file_with_its_hash(tmp_path: Path) -> None:
    writer = RunWriter(
        tmp_path, source="agency_site", kind="supply", operator="claude_code", scope={"a": 1}
    )
    writer.add_record({"source_url": "https://imob.example/1", "price_cents": 69_000_000})
    writer.add_record({"source_url": "https://imob.example/2", "price_cents": None})
    image = writer.add_image("../../foto 1.jpg", b"\xff\xd8fake")
    assert not (writer.folder / MANIFEST).exists()  # written last

    manifest = json.loads(writer.finish(pages_fetched=3).read_text())

    assert image == "images/foto 1.jpg"
    assert manifest["run_id"] == str(writer.run_id)
    assert manifest["pages_fetched"] == 3
    by_path = {f["path"]: f for f in manifest["files"]}
    assert by_path["records-0001.jsonl"]["records"] == 2
    for item in manifest["files"]:
        data = (writer.folder / item["path"]).read_bytes()
        assert item["sha256"] == hashlib.sha256(data).hexdigest()
        assert item["bytes"] == len(data)
    with pytest.raises(RuntimeError):
        writer.finish()


def test_the_fixture_has_the_same_shape_as_the_writer(tmp_path: Path) -> None:
    """apps/api/tests/test_supply_inbox.py parses this fixture with the API's model."""
    writer = RunWriter(
        tmp_path, source="agency_site", kind="supply", operator="claude_code", run_id=uuid.uuid4()
    )
    writer.add_record({"source_url": "https://imob.example/1"})
    written = json.loads(writer.finish().read_text())
    fixture = json.loads(FIXTURE.read_text())
    assert set(written) == set(fixture)
    assert set(written["files"][0]) == set(fixture["files"][0])


def test_isolation_refuses_api_secrets_unless_allowed() -> None:
    env = {"DATABASE_URL": "postgresql://x", "GOOGLE_ADS_REFRESH_TOKEN": "t", "EMPTY_KEY": ""}
    assert shared_secrets(env) == ["DATABASE_URL", "GOOGLE_ADS_REFRESH_TOKEN"]
    assert allowed_to_run(env) == (False, ["DATABASE_URL", "GOOGLE_ADS_REFRESH_TOKEN"])
    assert allowed_to_run({**env, "CRAWL_ALLOW_SHARED_HOST": "1"})[0] is True
    assert allowed_to_run({"SCRAPER_PROXIES": "http://p"}) == (True, [])
