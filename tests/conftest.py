"""Shared helpers for the test suite."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.eval_report.builder import build_monthly_dataset  # noqa: E402
from services.eval_report.fixture_sources import (  # noqa: E402
    DEFAULT_TZ,
    ORG_ID,
    fictional_records,
    sources_from,
)

SCHEMA_DIR = ROOT / "schemas"
FROZEN_NOW = datetime(2026, 4, 1, 0, 30, tzinfo=timezone.utc)


def frozen_clock() -> datetime:
    return FROZEN_NOW


def build_dataset(
    month: str = "2026-03",
    tz_name: str = DEFAULT_TZ,
    *,
    records: Optional[Dict[str, Any]] = None,
    red_team_available: bool = True,
    low_sample_threshold: int = 10,
    clock=frozen_clock,
    org_id: str = ORG_ID,
):
    records = records if records is not None else fictional_records(month=month, tz_name=tz_name)
    return build_monthly_dataset(
        org_id,
        month,
        timezone_name=tz_name,
        sources=sources_from(records, red_team_available=red_team_available),
        low_sample_threshold=low_sample_threshold,
        clock=clock,
    )


def _registry() -> Registry:
    resources = []
    for path in sorted(SCHEMA_DIR.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        resources.append((document["$id"], Resource.from_contents(document)))
    return Registry().with_resources(resources)


def validator_for(schema_file: str) -> Draft202012Validator:
    document = json.loads((SCHEMA_DIR / schema_file).read_text(encoding="utf-8"))
    return Draft202012Validator(document, registry=_registry())


@pytest.fixture
def dataset():
    return build_dataset()


@pytest.fixture
def sample() -> Dict[str, Any]:
    return json.loads((ROOT / "samples" / "dataset.sample.json").read_text(encoding="utf-8"))
