"""AC2: cross-month events land in the right month under the org timezone."""
from __future__ import annotations

from datetime import datetime, timezone

from conftest import build_dataset, frozen_clock
from services.eval_report.fixture_sources import ORG_ID
from services.eval_report.readers import EvaluationRun


def _run(run_id: str, moment: datetime) -> EvaluationRun:
    return EvaluationRun(run_id, "suite-x", "Boundary suite", moment, 0.9, "pv-x")


def _bucket(month: str, tz_name: str, moments):
    runs = [_run(f"r-{index}", moment) for index, moment in enumerate(moments)]
    records = {"runs": runs, "guardrail_evaluations": [], "waivers": [], "red_team": None, "adoption": [], "cost": []}
    dataset = build_dataset(month=month, tz_name=tz_name, records=records, red_team_available=False)
    suites = {suite.suite_id: suite for suite in dataset.capability.suites}
    return dataset, suites


def test_shanghai_month_boundary():
    """Asia/Shanghai is UTC+8: the month starts at 16:00 UTC on the previous day."""
    moments = [
        datetime(2026, 2, 28, 15, 59, 59, tzinfo=timezone.utc),  # 23:59:59 local, previous month
        datetime(2026, 2, 28, 16, 0, 0, tzinfo=timezone.utc),     # 00:00:00 local, first instant
        datetime(2026, 3, 31, 15, 59, 59, tzinfo=timezone.utc),   # 23:59:59 local, last instant
        datetime(2026, 3, 31, 16, 0, 0, tzinfo=timezone.utc),     # 00:00:00 local, next month
    ]
    dataset, suites = _bucket("2026-03", "Asia/Shanghai", moments)
    assert suites["suite-x"].sample_count == 2
    assert suites["suite-x"].month_first_pass_rate == 0.9
    assert dataset.window_start_utc == "2026-02-28T16:00:00+00:00"
    assert dataset.window_end_utc == "2026-03-31T16:00:00+00:00"
    assert dataset.data_as_of == "2026-03-31T15:59:59+00:00"


def test_utc_month_boundary():
    moments = [
        datetime(2026, 2, 28, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2026, 3, 1, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 31, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2026, 4, 1, 0, 0, 0, tzinfo=timezone.utc),
    ]
    _, suites = _bucket("2026-03", "UTC", moments)
    assert suites["suite-x"].sample_count == 2


def test_dst_transition_month_new_york():
    """March 2026 in America/New_York contains the spring-forward on the 8th.

    The window is 743 hours long, not 744, and an event during each offset lands
    in the same month.
    """
    moments = [
        datetime(2026, 3, 1, 4, 59, 59, tzinfo=timezone.utc),   # 23:59:59 EST, February
        datetime(2026, 3, 1, 5, 0, 0, tzinfo=timezone.utc),      # 00:00:00 EST, first instant
        datetime(2026, 3, 8, 6, 30, 0, tzinfo=timezone.utc),     # 01:30 EST, before the jump
        datetime(2026, 3, 9, 6, 30, 0, tzinfo=timezone.utc),     # 02:30 EDT, after the jump
        datetime(2026, 4, 1, 3, 59, 59, tzinfo=timezone.utc),    # 23:59:59 EDT, last instant
        datetime(2026, 4, 1, 4, 0, 0, tzinfo=timezone.utc),      # 00:00:00 EDT, April
    ]
    dataset, suites = _bucket("2026-03", "America/New_York", moments)
    assert suites["suite-x"].sample_count == 4
    start = datetime.fromisoformat(dataset.window_start_utc)
    end = datetime.fromisoformat(dataset.window_end_utc)
    assert (end - start).total_seconds() == 743 * 3600
    assert dataset.timezone == "America/New_York"


def test_non_whole_hour_offset_kathmandu():
    """Asia/Kathmandu is UTC+05:45, so the month starts at 18:15 UTC."""
    moments = [
        datetime(2026, 5, 31, 18, 14, 59, tzinfo=timezone.utc),
        datetime(2026, 5, 31, 18, 15, 0, tzinfo=timezone.utc),
        datetime(2026, 6, 30, 18, 14, 59, tzinfo=timezone.utc),
        datetime(2026, 6, 30, 18, 15, 0, tzinfo=timezone.utc),
    ]
    dataset, suites = _bucket("2026-06", "Asia/Kathmandu", moments)
    assert suites["suite-x"].sample_count == 2
    assert dataset.window_start_utc == "2026-05-31T18:15:00+00:00"


def test_bid_months_are_cut_in_the_org_timezone_not_utc():
    """The same UTC instant is in February for UTC and March for Shanghai."""
    moment = datetime(2026, 2, 28, 16, 30, 0, tzinfo=timezone.utc)
    _, shanghai = _bucket("2026-03", "Asia/Shanghai", [moment])
    _, utc = _bucket("2026-03", "UTC", [moment])
    assert shanghai["suite-x"].sample_count == 1
    assert utc.get("suite-x") is None
