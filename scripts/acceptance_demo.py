#!/usr/bin/env python3
"""Print the raw evidence for the four acceptance criteria in one run.

No network, no database, no bucket: everything here is fictional data, a frozen
clock and a temporary directory. The pytest suite asserts the same facts; this
script prints them for the delivery record.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from jsonschema import Draft202012Validator  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

from services.eval_report.builder import (  # noqa: E402
    archive_dataset,
    build_monthly_dataset,
    load_dataset,
)
from services.eval_report.fixture_sources import (  # noqa: E402
    DEFAULT_TZ,
    ORG_ID,
    fictional_records,
    sources_from,
)
from services.eval_report.readers import EvaluationRun  # noqa: E402
from services.eval_report.storage import LocalStorage  # noqa: E402

FROZEN_NOW = datetime(2026, 4, 1, 0, 30, tzinfo=timezone.utc)
SCHEMA_DIR = ROOT / "schemas"


def registry() -> Registry:
    resources = []
    for path in sorted(SCHEMA_DIR.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        resources.append((document["$id"], Resource.from_contents(document)))
    return Registry().with_resources(resources)


def validator_for(name: str) -> Draft202012Validator:
    document = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    return Draft202012Validator(document, registry=registry())


def build(month: str = "2026-03", tz_name: str = DEFAULT_TZ, red_team: bool = True):
    records = fictional_records(month=month, tz_name=tz_name)
    return build_monthly_dataset(
        ORG_ID,
        month,
        timezone_name=tz_name,
        sources=sources_from(records, red_team_available=red_team),
        clock=lambda: FROZEN_NOW,
    )


def ac1_schema() -> None:
    print("== AC1: a dataset built from fictional data passes JSON Schema validation")
    dataset = build().to_dict()
    errors = list(validator_for("monthly_dataset.schema.json").iter_errors(dataset))
    print(f"   built dataset  : {len(errors)} schema error(s), "
          f"sections={sorted(k for k in dataset if k in ('capability','guardrails','red_team','adoption','cost'))}")
    sample = json.loads((ROOT / "samples" / "dataset.sample.json").read_text(encoding="utf-8"))
    sample_errors = list(validator_for("monthly_dataset.schema.json").iter_errors(sample))
    print(f"   samples/dataset.sample.json : {len(sample_errors)} schema error(s)")


def _boundary_dataset(month: str, tz_name: str, moments):
    runs = [
        EvaluationRun(f"r-{index}", "suite-x", "Boundary suite", moment, 0.9, "pv-x")
        for index, moment in enumerate(moments)
    ]
    records = {
        "runs": runs,
        "guardrail_evaluations": [],
        "waivers": [],
        "red_team": None,
        "adoption": [],
        "cost": [],
    }
    return build_monthly_dataset(
        ORG_ID,
        month,
        timezone_name=tz_name,
        sources=sources_from(records, red_team_available=False),
        clock=lambda: FROZEN_NOW,
    )


def ac2_month_boundary() -> None:
    print("== AC2: events are attributed to the month cut in the org timezone (frozen clock)")
    cases = {
        "Asia/Shanghai": [
            datetime(2026, 2, 28, 15, 59, 59, tzinfo=timezone.utc),  # 23:59:59 local, Feb
            datetime(2026, 2, 28, 16, 0, 0, tzinfo=timezone.utc),    # 00:00:00 local, Mar
            datetime(2026, 3, 31, 15, 59, 59, tzinfo=timezone.utc),  # 23:59:59 local, Mar
            datetime(2026, 3, 31, 16, 0, 0, tzinfo=timezone.utc),    # 00:00:00 local, Apr
        ],
        "UTC": [
            datetime(2026, 2, 28, 23, 59, 59, tzinfo=timezone.utc),
            datetime(2026, 3, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 3, 31, 23, 59, 59, tzinfo=timezone.utc),
            datetime(2026, 4, 1, 0, 0, 0, tzinfo=timezone.utc),
        ],
        "America/New_York": [  # March 2026 contains the spring-forward on the 8th
            datetime(2026, 3, 1, 4, 59, 59, tzinfo=timezone.utc),
            datetime(2026, 3, 1, 5, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 3, 8, 6, 30, 0, tzinfo=timezone.utc),
            datetime(2026, 3, 9, 6, 30, 0, tzinfo=timezone.utc),
            datetime(2026, 4, 1, 3, 59, 59, tzinfo=timezone.utc),
            datetime(2026, 4, 1, 4, 0, 0, tzinfo=timezone.utc),
        ],
        "Asia/Kathmandu": [  # +05:45
            datetime(2026, 5, 31, 18, 14, 59, tzinfo=timezone.utc),
            datetime(2026, 5, 31, 18, 15, 0, tzinfo=timezone.utc),
            datetime(2026, 6, 30, 18, 14, 59, tzinfo=timezone.utc),
            datetime(2026, 6, 30, 18, 15, 0, tzinfo=timezone.utc),
        ],
    }
    months = {"Asia/Kathmandu": "2026-06"}
    for tz_name, moments in cases.items():
        month = months.get(tz_name, "2026-03")
        dataset = _boundary_dataset(month, tz_name, moments)
        suite = dataset.capability.suites[0]
        start = datetime.fromisoformat(dataset.window_start_utc)
        end = datetime.fromisoformat(dataset.window_end_utc)
        hours = (end - start).total_seconds() / 3600
        print(f"   {tz_name:<17} month={month} events_in_month={suite.sample_count}/{len(moments)} "
              f"window={dataset.window_start_utc}..{dataset.window_end_utc} ({hours:.0f}h)")


def ac3_missing_red_team() -> None:
    print("== AC3: without the EVAL-032 export the red-team fields are null, each with a reason")
    data = build(red_team=False).to_dict()
    print("   red_team = " + json.dumps(data["red_team"], ensure_ascii=False))
    for entry in data["missing"]:
        if entry["field"].startswith("red_team."):
            print(f"   missing  {entry['field']}: {entry['reason']}")


def ac4_archive() -> None:
    print("== AC4: the archive carries generated_at and data_as_of")
    dataset = build()
    with tempfile.TemporaryDirectory() as tmp:
        storage = LocalStorage(Path(tmp))
        key = archive_dataset(dataset, storage)
        payload = load_dataset(storage, key)
        print(f"   key          = {key}")
        print(f"   file written = {Path(tmp, key).exists()} (under a temporary root)")
        print(f"   generated_at = {payload['generated_at']}")
        print(f"   data_as_of   = {payload['data_as_of']}")
        print(f"   window       = {payload['window']}")
        print(f"   top-level keys = {sorted(payload)}")


def main() -> int:
    ac1_schema()
    print()
    ac2_month_boundary()
    print()
    ac3_missing_red_team()
    print()
    ac4_archive()
    print()
    print("all four acceptance criteria demonstrated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
