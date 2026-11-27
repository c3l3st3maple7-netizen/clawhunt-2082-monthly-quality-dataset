"""Validate samples/dataset.sample.json against the MonthlyDataset schema.

Prints one line per check so the output can be pasted into a delivery log:

    python scripts/validate_sample.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


def registry() -> Registry:
    resources = []
    for path in sorted(SCHEMA_DIR.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        resources.append((document["$id"], Resource.from_contents(document)))
    return Registry().with_resources(resources)


def validate(sample_path: Path) -> int:
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    schema = json.loads((SCHEMA_DIR / "monthly_dataset.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, registry=registry())
    errors = sorted(validator.iter_errors(sample), key=lambda e: list(e.absolute_path))
    if errors:
        for error in errors:
            print(f"INVALID {'/'.join(map(str, error.absolute_path))}: {error.message}")
        return 1
    print(f"VALID {sample_path.relative_to(ROOT)} against monthly_dataset.schema.json")
    print(f"sections: {', '.join(k for k in ('capability', 'guardrails', 'red_team', 'adoption', 'cost'))}")
    print(f"missing entries: {len(sample['missing'])}  low_sample groups: {len(sample['low_sample_groups'])}")
    print(f"generated_at: {sample['generated_at']}  data_as_of: {sample['data_as_of']}")
    return 0


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "samples" / "dataset.sample.json"
    raise SystemExit(validate(target))
