"""Fixture-backed readers and fictional records.

Used by the tests and to produce ``samples/dataset.sample.json``.  The same
readers are the template for the production wiring: a real reader implements the
same Protocol and replaces the fake one in ``Sources``.

All records are invented: fictional suites, prompt versions, tool ids and
finding counts.  No real personal or company data appears here.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence
from zoneinfo import ZoneInfo

from .readers import (
    AdoptionRecord,
    CostRecord,
    EvaluationRun,
    GuardrailEvaluation,
    ReaderUnavailable,
    RedTeamExport,
    WaiverRecord,
)

ORG_ID = "11111111-1111-4111-8111-111111111111"
DEFAULT_TZ = "Asia/Shanghai"


def _in_window(moment: datetime, start: datetime, end: datetime) -> bool:
    return start <= moment < end


class FakeEvaluationReader:
    def __init__(self, runs: Sequence[EvaluationRun]) -> None:
        self.runs = list(runs)

    def iter_runs(self, org_id: str, start: datetime, end: datetime) -> Iterable[EvaluationRun]:
        return [r for r in self.runs if _in_window(r.started_at, start, end)]


class FakeGuardrailReader:
    def __init__(
        self,
        evaluations: Sequence[GuardrailEvaluation],
        waivers: Optional[Sequence[WaiverRecord]] = (),
    ) -> None:
        self.evaluations = list(evaluations)
        self.waivers = None if waivers is None else list(waivers)

    def iter_evaluations(self, org_id: str, start: datetime, end: datetime) -> Iterable[GuardrailEvaluation]:
        return [e for e in self.evaluations if _in_window(e.evaluated_at, start, end)]

    def iter_waivers(self, org_id: str, at: datetime) -> Iterable[WaiverRecord]:
        if self.waivers is None:
            raise ReaderUnavailable("guardrail-waivers", "waiver table not provisioned")
        return list(self.waivers)


class FakeRedTeamReader:
    def __init__(self, export: Optional[RedTeamExport], reason: str = "EVAL-032 monthly export not available") -> None:
        self.export = export
        self.reason = reason

    def monthly_export(self, org_id: str, month: str) -> RedTeamExport:
        if self.export is None:
            raise ReaderUnavailable("red-team", self.reason)
        return self.export


class FakeAdoptionReader:
    def __init__(self, records: Sequence[AdoptionRecord]) -> None:
        self.records = list(records)

    def iter_records(self, org_id: str, start: datetime, end: datetime) -> Iterable[AdoptionRecord]:
        return [r for r in self.records if _in_window(r.recorded_at, start, end)]


class FakeCostReader:
    def __init__(self, records: Sequence[CostRecord]) -> None:
        self.records = list(records)

    def iter_records(self, org_id: str, start: datetime, end: datetime) -> Iterable[CostRecord]:
        return [r for r in self.records if _in_window(r.started_at, start, end)]


def fictional_records(month: str = "2026-03", tz_name: str = DEFAULT_TZ) -> Dict[str, List]:
    """Deterministic fictional month of records, timed in the org's timezone."""
    tz = ZoneInfo(tz_name)
    year, mon = int(month[:4]), int(month[5:7])
    first_local = datetime(year, mon, 1, 2, 0, tzinfo=tz)   # nightly run at 02:00 local

    runs: List[EvaluationRun] = []
    cost: List[CostRecord] = []
    # Suite A: 28 nightly full runs with one 6-point drop on day 15 (a degradation event).
    for day in range(28):
        rate = 0.91 - 0.0008 * day
        prompt = "pv-2026-03-a1"
        if day >= 15:
            rate -= 0.06
            prompt = "pv-2026-03-a2"
        started = first_local + timedelta(days=day)
        run_id = f"run-a-{day + 1:02d}"
        runs.append(EvaluationRun(run_id, "suite-a", "Answer accuracy (fictional)", started, round(rate, 4), prompt))
        cost.append(CostRecord(run_id, started, 120_000 + 500 * day, 240.0 + day))
    # Suite B: only 4 runs in the month -> below the low-sample threshold of 10.
    for day in range(4):
        started = first_local + timedelta(days=6 + 5 * day)
        run_id = f"run-b-{day + 1:02d}"
        runs.append(EvaluationRun(run_id, "suite-b", "Retrieval faithfulness (fictional)", started, 0.82, "pv-2026-03-b1"))
        cost.append(CostRecord(run_id, started, 80_000, 120.0))

    guardrail_evaluations: List[GuardrailEvaluation] = []
    for day in range(15):
        at = first_local + timedelta(days=2 * day)
        guardrail_evaluations.append(GuardrailEvaluation(f"g0-{day}", at, "P0", True))
        guardrail_evaluations.append(GuardrailEvaluation(f"g1-{day}", at, "P1", day != 5))
        guardrail_evaluations.append(GuardrailEvaluation(f"g2-{day}", at, "P2", True))

    waivers = [
        WaiverRecord("w-1", "P1", first_local + timedelta(days=60), True),
        WaiverRecord("w-2", "P2", first_local - timedelta(days=10), True),
        WaiverRecord("w-3", "P2", first_local - timedelta(days=40), False),
    ]

    adoption: List[AdoptionRecord] = []
    edits = [round(0.05 + 0.03 * i, 2) for i in range(12)]
    for i, edit in enumerate(edits):
        at = first_local + timedelta(days=i, hours=6)
        adoption.append(
            AdoptionRecord(
                record_id=f"ad-quote-{i:02d}",
                tool_id="quote-card",
                recorded_at=at,
                adopted=(i % 4 != 0),
                verbatim=(i % 4 == 1),
                edit_magnitude=edit,
                rejection_reason="tone_mismatch" if i % 4 == 0 else None,
                handled_hours=2.0 + (i % 5),
            )
        )
    for i in range(3):  # a tool with too few handled items to conclude anything
        at = first_local + timedelta(days=3 + i)
        adoption.append(
            AdoptionRecord(
                record_id=f"ad-note-{i:02d}",
                tool_id="meeting-note",
                recorded_at=at,
                adopted=True,
                verbatim=False,
                edit_magnitude=0.4,
                rejection_reason=None,
                handled_hours=None,
            )
        )

    return {
        "runs": runs,
        "guardrail_evaluations": guardrail_evaluations,
        "waivers": waivers,
        "red_team": RedTeamExport(month=month, new_findings=7, fixed_findings=5, open_findings=9, mean_days_to_fix=4.5),
        "adoption": adoption,
        "cost": cost,
    }


def sources_from(records: Dict[str, List], red_team_available: bool = True):
    from .builder import Sources

    return Sources(
        evaluation=FakeEvaluationReader(records["runs"]),
        guardrail=FakeGuardrailReader(records["guardrail_evaluations"], records["waivers"]),
        red_team=FakeRedTeamReader(records["red_team"] if red_team_available else None),
        adoption=FakeAdoptionReader(records["adoption"]),
        cost=FakeCostReader(records["cost"]),
    )
