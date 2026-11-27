"""Refresh samples/dataset.sample.json from fictional data."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.eval_report.builder import build_monthly_dataset  # noqa: E402
from services.eval_report.fixture_sources import (  # noqa: E402
    DEFAULT_TZ,
    ORG_ID,
    fictional_records,
    sources_from,
)


def main() -> None:
    month = "2026-03"
    records = fictional_records(month=month, tz_name=DEFAULT_TZ)
    dataset = build_monthly_dataset(
        ORG_ID,
        month,
        timezone_name=DEFAULT_TZ,
        sources=sources_from(records),
        low_sample_threshold=10,
        clock=lambda: datetime(2026, 4, 1, 0, 30, tzinfo=timezone.utc),
    )
    target = ROOT / "samples" / "dataset.sample.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(dataset.to_dict(), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
