"""AC4: the archive carries generated_at and data_as_of, and is written atomically."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from conftest import FROZEN_NOW, build_dataset
from services.eval_report.builder import DatasetConfigError, archive_dataset, load_dataset
from services.eval_report.fixture_sources import ORG_ID
from services.eval_report.storage import LocalStorage


def test_archive_metadata(tmp_path):
    dataset = build_dataset()
    key = archive_dataset(dataset, LocalStorage(tmp_path))
    assert key == f"eval-reports/{ORG_ID}/2026-03/dataset.json"

    payload = load_dataset(LocalStorage(tmp_path), key)
    generated_at = datetime.fromisoformat(payload["generated_at"])
    data_as_of = datetime.fromisoformat(payload["data_as_of"])
    assert generated_at.isoformat() == FROZEN_NOW.isoformat()
    assert generated_at.utcoffset() is not None and data_as_of.utcoffset() is not None

    # data_as_of is the latest event included: the last guardrail evaluation of
    # the month, 2026-03-29 02:00 +08:00 == 2026-03-28T18:00Z.
    assert data_as_of == datetime.fromisoformat(dataset.data_as_of)
    assert data_as_of.astimezone(timezone.utc) == datetime(2026, 3, 28, 18, 0, tzinfo=timezone.utc)


def test_archive_is_written_to_the_expected_layout_and_is_valid_json(tmp_path):
    dataset = build_dataset()
    storage = LocalStorage(tmp_path)
    key = archive_dataset(dataset, storage)
    path = tmp_path / key
    assert path.exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["month"] == "2026-03" and payload["org_id"] == ORG_ID


def test_archive_replaces_previous_file_without_leaving_temp_files(tmp_path):
    dataset = build_dataset()
    storage = LocalStorage(tmp_path)
    archive_dataset(dataset, storage)
    archive_dataset(dataset, storage)
    leftovers = [p.name for p in (tmp_path / "eval-reports" / ORG_ID / "2026-03").iterdir() if p.name.startswith(".tmp-")]
    assert leftovers == []


def test_storage_rejects_keys_that_escape_the_root(tmp_path):
    storage = LocalStorage(tmp_path)
    for bad_key in ("../escape.json", "/absolute.json"):
        try:
            storage.write_atomic(bad_key, b"{}")
        except ValueError:
            continue
        raise AssertionError(f"{bad_key} was accepted")


def test_archive_rejects_an_org_id_that_would_escape_the_prefix(tmp_path):
    """The key is built from stored ids, so a bad id must not become a path."""
    storage = LocalStorage(tmp_path)
    for bad_org in ("..", "../../etc", "a/b", ""):
        dataset = build_dataset()
        dataset.org_id = bad_org
        try:
            archive_dataset(dataset, storage)
        except DatasetConfigError:
            continue
        raise AssertionError(f"org_id {bad_org!r} was accepted as an archive key")
    assert not list(tmp_path.glob("**/dataset.json")), "a rejected key must not write a file"
