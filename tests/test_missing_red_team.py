"""AC3: when the red-team export is missing, its fields are null with a reason."""
from __future__ import annotations

from conftest import build_dataset, validator_for


def test_missing_red_team_export():
    dataset = build_dataset(red_team_available=False)
    data = dataset.to_dict()

    assert data["red_team"] == {
        "new_findings": None,
        "fixed_findings": None,
        "open_findings": None,
        "mean_days_to_fix": None,
    }
    reasons = {entry["field"]: entry["reason"] for entry in data["missing"]}
    for field_name in ("new_findings", "fixed_findings", "open_findings", "mean_days_to_fix"):
        key = f"red_team.{field_name}"
        assert key in reasons, key
        assert reasons[key].strip(), f"{key} has an empty reason"

    assert all(value != 0 for value in data["red_team"].values()), "a missing source must not be reported as 0"
    validator = validator_for("monthly_dataset.schema.json")
    assert list(validator.iter_errors(data)) == []


def test_missing_red_team_reason_names_the_ticket():
    dataset = build_dataset(red_team_available=False)
    reasons = {entry["field"]: entry["reason"] for entry in dataset.to_dict()["missing"]}
    assert "EVAL-032" in reasons["red_team.new_findings"]


def test_present_red_team_export_has_no_red_team_missing_entries():
    dataset = build_dataset(red_team_available=True)
    assert dataset.to_dict()["red_team"]["new_findings"] == 7
    assert [m for m in dataset.to_dict()["missing"] if m["field"].startswith("red_team.")] == []
