"""Aggregation rules and the edge cases the ticket leaves to the implementation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import FROZEN_NOW, build_dataset, validator_for
from services.eval_report.builder import DEGRADATION_THRESHOLD, DatasetConfigError, _percentile
from services.eval_report.fixture_sources import ORG_ID, fictional_records
from services.eval_report.readers import EvaluationRun


def _records(runs=(), guardrails=(), waivers=(), red_team=None, adoption=(), cost=()):
    return {
        "runs": list(runs),
        "guardrail_evaluations": list(guardrails),
        "waivers": list(waivers),
        "red_team": red_team,
        "adoption": list(adoption),
        "cost": list(cost),
    }


def test_empty_month_is_valid_and_explains_every_null():
    dataset = build_dataset(records=_records(), red_team_available=False)
    data = dataset.to_dict()
    assert list(validator_for("monthly_dataset.schema.json").iter_errors(data)) == []
    assert data["capability"]["suites"] == []
    assert data["adoption"]["tools"] == []
    assert data["cost"] == {"total_tokens": None, "total_run_seconds": None, "run_count": None}
    assert data["data_as_of"] is None

    fields = {entry["field"] for entry in data["missing"]}
    assert {"capability.suites", "adoption.tools", "cost.total_tokens", "data_as_of"} <= fields
    assert all(entry["reason"].strip() for entry in data["missing"])


def test_missing_timezone_is_a_config_error_not_a_silent_utc_fallback():
    with pytest.raises(DatasetConfigError) as excinfo:
        build_dataset(tz_name=None, records=_records())
    assert "org.timezone" in str(excinfo.value)


def test_invalid_timezone_is_a_config_error():
    with pytest.raises(DatasetConfigError) as excinfo:
        build_dataset(tz_name="Mars/Olympus_Mons", records=_records())
    assert "Mars/Olympus_Mons" in str(excinfo.value)


@pytest.mark.parametrize("month", ["2026-13", "2026-3", "March 2026", ""])
def test_bad_month_is_a_config_error(month):
    with pytest.raises(DatasetConfigError):
        build_dataset(month=month, records=_records())


def test_low_sample_group_is_marked_and_carries_no_conclusion():
    dataset = build_dataset()
    suites = {suite.suite_id: suite for suite in dataset.capability.suites}
    assert suites["suite-b"].sample_count == 4
    assert suites["suite-b"].low_sample is True
    groups = [group.group for group in dataset.low_sample_groups]
    assert "capability.suite.suite-b" in groups
    assert "capability.suite.suite-a" not in groups


def test_group_exactly_at_the_threshold_is_not_low_sample():
    tz = timezone.utc
    runs = [
        EvaluationRun(f"r{i}", "suite-c", "Suite C", datetime(2026, 3, 1 + i, 2, tzinfo=tz), 0.8, "pv-c")
        for i in range(3)
    ]
    dataset = build_dataset(records=_records(runs=runs), low_sample_threshold=3, red_team_available=False)
    suite = {s.suite_id: s for s in dataset.capability.suites}["suite-c"]
    assert suite.sample_count == 3 and suite.low_sample is False


def test_degradation_events_are_counted_with_their_prompt_versions():
    dataset = build_dataset()
    suite = {s.suite_id: s for s in dataset.capability.suites}["suite-a"]
    assert suite.degradation_event_count == 1
    assert suite.degradation_prompt_versions == ["pv-2026-03-a2"]
    assert suite.monthly_mean_pass_rate is not None
    # a drop smaller than the threshold is not an event
    assert DEGRADATION_THRESHOLD == 0.05


def test_previous_month_comparison_is_computed_when_the_previous_month_has_runs():
    tz = timezone.utc
    runs = [EvaluationRun(f"mar-{i}", "suite-d", "Suite D", datetime(2026, 3, 1 + i, 2, tzinfo=tz), 0.9, "pv") for i in range(3)]
    runs += [EvaluationRun(f"feb-{i}", "suite-d", "Suite D", datetime(2026, 2, 1 + i, 2, tzinfo=tz), 0.8, "pv") for i in range(3)]
    dataset = build_dataset(records=_records(runs=runs), red_team_available=False)
    suite = {s.suite_id: s for s in dataset.capability.suites}["suite-d"]
    assert suite.previous_month_mean_pass_rate == pytest.approx(0.8)
    assert suite.delta_vs_previous == pytest.approx(0.1, abs=1e-6)


def test_missing_previous_month_gives_a_null_delta_with_a_reason():
    dataset = build_dataset()
    suite = {s.suite_id: s for s in dataset.capability.suites}["suite-a"]
    assert suite.delta_vs_previous is None
    fields = {entry.field for entry in dataset.missing}
    assert "capability.suite.suite-a.delta_vs_previous" in fields


def test_a_real_zero_stays_zero_and_is_not_turned_into_null():
    dataset = build_dataset()
    assert dataset.guardrails.p0_failure_count == 0
    assert dataset.guardrails.p0_breach is False
    assert dataset.guardrails.p0_pass_rate == 1.0


def test_guardrail_waivers_are_split_by_expiry():
    dataset = build_dataset()
    assert dataset.guardrails.waivers_active == 1
    assert dataset.guardrails.waivers_expired == 2


def test_adoption_rates_and_percentiles():
    dataset = build_dataset()
    tool = {t.tool_id: t for t in dataset.adoption.tools}["quote-card"]
    assert tool.sample_count == 12
    assert tool.adoption_rate == pytest.approx(0.75)
    assert tool.verbatim_adoption_rate == pytest.approx(round(3 / 9, 4))
    assert tool.edit_magnitude_p50 == pytest.approx(0.23)
    assert tool.top_rejection_reasons == [{"reason": "tone_mismatch", "count": 3}]
    assert tool.review_backlog == 0


def test_tool_with_no_adopted_item_explains_the_missing_rate():
    tz = timezone.utc
    records = fictional_records()
    from services.eval_report.readers import AdoptionRecord

    records["adoption"] = [
        AdoptionRecord("x1", "tool-z", datetime(2026, 3, 2, 3, tzinfo=tz), False, False, None, "off_topic", 4.0),
        AdoptionRecord("x2", "tool-z", datetime(2026, 3, 3, 3, tzinfo=tz), False, False, None, "off_topic", None),
    ]
    dataset = build_dataset(records=records, red_team_available=False)
    tool = {t.tool_id: t for t in dataset.adoption.tools}["tool-z"]
    assert tool.adoption_rate == 0.0          # a real zero, not null
    assert tool.verbatim_adoption_rate is None
    fields = {entry.field for entry in dataset.missing}
    assert "adoption.tool.tool-z.verbatim_adoption_rate" in fields


def test_duplicate_event_ids_are_counted_once():
    tz = timezone.utc
    run = EvaluationRun("dup-1", "suite-e", "Suite E", datetime(2026, 3, 5, 2, tzinfo=tz), 0.7, "pv-e")
    dataset = build_dataset(records=_records(runs=[run, run]), red_team_available=False)
    suite = {s.suite_id: s for s in dataset.capability.suites}["suite-e"]
    assert suite.sample_count == 1


def test_data_as_of_is_the_latest_event_across_sources():
    dataset = build_dataset()
    records = fictional_records()
    moments = [r.started_at for r in records["runs"]]
    moments += [e.evaluated_at for e in records["guardrail_evaluations"]]
    moments += [a.recorded_at for a in records["adoption"]]
    moments += [c.started_at for c in records["cost"]]
    assert dataset.data_as_of == max(moments).astimezone(timezone.utc).isoformat()


def test_percentile_uses_linear_interpolation():
    assert _percentile([0.0, 1.0], 0.5) == pytest.approx(0.5)
    assert _percentile([0.0, 1.0], 0.9) == pytest.approx(0.9)
    assert _percentile([0.4], 0.9) == 0.4


def test_generated_at_comes_from_the_injected_clock():
    dataset = build_dataset()
    assert dataset.generated_at == FROZEN_NOW.isoformat()
