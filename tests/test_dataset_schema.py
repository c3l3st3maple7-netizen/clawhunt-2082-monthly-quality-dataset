"""AC1: the dataset built from fictional data passes JSON Schema validation."""
from __future__ import annotations

from conftest import build_dataset, validator_for

SECTION_SCHEMAS = {
    "capability": "section-capability.schema.json",
    "guardrails": "section-guardrails.schema.json",
    "red_team": "section-red_team.schema.json",
    "adoption": "section-adoption.schema.json",
    "cost": "section-cost.schema.json",
}


def test_dataset_matches_schema():
    data = build_dataset().to_dict()
    validator = validator_for("monthly_dataset.schema.json")
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
    assert errors == [], [f"{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in errors]


def test_each_section_matches_its_own_schema():
    data = build_dataset().to_dict()
    for section, schema_file in SECTION_SCHEMAS.items():
        validator = validator_for(schema_file)
        errors = list(validator.iter_errors(data[section]))
        assert errors == [], f"{section}: {[e.message for e in errors]}"


def test_committed_sample_is_current(sample):
    """samples/dataset.sample.json is what this code produces today."""
    assert sample == build_dataset().to_dict()


def test_published_sample_matches_schema(sample):
    validator = validator_for("monthly_dataset.schema.json")
    assert list(validator.iter_errors(sample)) == []


def test_every_null_is_explained_in_missing(sample):
    """The dataset contract: every null carries a written reason."""
    leaves = {entry["field"].split(".")[-1] for entry in sample["missing"]}

    def walk(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                yield from walk(value, f"{path}.{key}".lstrip("."))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from walk(value, f"{path}[{index}]")
        elif node is None:
            yield path

    unexplained = [field for field in walk(sample) if field.split(".")[-1] not in leaves]
    assert unexplained == [], unexplained
