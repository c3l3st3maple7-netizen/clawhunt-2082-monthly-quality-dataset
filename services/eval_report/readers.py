"""Source readers for the monthly dataset.

Each reader is a ``typing.Protocol``: the builder never imports a concrete
implementation.  Tickets EVAL-032 (red-team monthly export) and EVAL-036
(evaluation-cost records) plug in behind :class:`RedTeamReader` and
:class:`CostReader`; until they exist the fixture readers in ``fixture_sources.py``
are used.  A reader that cannot answer raises :class:`ReaderUnavailable`, which
the builder turns into ``null`` plus a reason (never a zero).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional, Protocol, runtime_checkable


class ReaderUnavailable(RuntimeError):
    """A source could not answer for this org and window."""

    def __init__(self, source: str, reason: str) -> None:
        super().__init__(f"{source}: {reason}")
        self.source = source
        self.reason = reason


@dataclass(frozen=True)
class EvaluationRun:
    run_id: str
    suite_id: str
    suite_name: str
    started_at: datetime          # timezone-aware UTC
    pass_rate: float              # 0.0 - 1.0
    prompt_version: str
    full_run: bool = True


@dataclass(frozen=True)
class GuardrailEvaluation:
    evaluation_id: str
    evaluated_at: datetime
    severity: str                 # "P0" | "P1" | "P2"
    passed: bool


@dataclass
class RedTeamExport:
    month: str
    new_findings: Optional[int]
    fixed_findings: Optional[int]
    open_findings: Optional[int]
    mean_days_to_fix: Optional[float]


@dataclass(frozen=True)
class AdoptionRecord:
    record_id: str
    tool_id: str
    recorded_at: datetime
    adopted: bool
    verbatim: bool
    edit_magnitude: Optional[float]   # 0.0-1.0 share of the proposal rewritten
    rejection_reason: Optional[str]
    handled_hours: Optional[float]


@dataclass(frozen=True)
class CostRecord:
    run_id: str
    started_at: datetime
    tokens: int
    seconds: float


@dataclass(frozen=True)
class WaiverRecord:
    waiver_id: str
    severity: str
    expires_at: datetime
    active: bool


@runtime_checkable
class EvaluationRunReader(Protocol):
    def iter_runs(self, org_id: str, start_utc: datetime, end_utc: datetime) -> Iterable[EvaluationRun]: ...


@runtime_checkable
class GuardrailReader(Protocol):
    def iter_evaluations(self, org_id: str, start_utc: datetime, end_utc: datetime) -> Iterable[GuardrailEvaluation]: ...

    def iter_waivers(self, org_id: str, at: datetime) -> Iterable[WaiverRecord]: ...


@runtime_checkable
class RedTeamReader(Protocol):
    def monthly_export(self, org_id: str, month: str) -> RedTeamExport: ...


@runtime_checkable
class AdoptionReader(Protocol):
    def iter_records(self, org_id: str, start_utc: datetime, end_utc: datetime) -> Iterable[AdoptionRecord]: ...


@runtime_checkable
class CostReader(Protocol):
    def iter_records(self, org_id: str, start_utc: datetime, end_utc: datetime) -> Iterable[CostRecord]: ...
