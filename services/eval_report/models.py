"""Data model for the monthly quality-report dataset.

Every number is either a real value from a source or ``None``.  A ``None`` is
always explained by a :class:`MissingEntry`; a real zero from a source stays
``0`` and is never turned into ``None``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MissingEntry:
    """One field that could not be filled, and why."""

    field: str
    reason: str

    def to_dict(self) -> Dict[str, str]:
        return {"field": self.field, "reason": self.reason}


@dataclass(frozen=True)
class LowSampleGroup:
    """A group whose sample count is below the configured threshold."""

    group: str
    n: int
    threshold: int

    def to_dict(self) -> Dict[str, Any]:
        return {"group": self.group, "n": self.n, "threshold": self.threshold}


@dataclass
class CapabilitySuite:
    suite_id: str
    suite_name: str
    monthly_mean_pass_rate: Optional[float]
    month_first_pass_rate: Optional[float]
    month_last_pass_rate: Optional[float]
    min_pass_rate: Optional[float]
    previous_month_mean_pass_rate: Optional[float]
    delta_vs_previous: Optional[float]
    sample_count: int
    degradation_event_count: int
    degradation_prompt_versions: List[str]
    low_sample: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "suite_id": self.suite_id,
            "suite_name": self.suite_name,
            "monthly_mean_pass_rate": self.monthly_mean_pass_rate,
            "month_first_pass_rate": self.month_first_pass_rate,
            "month_last_pass_rate": self.month_last_pass_rate,
            "min_pass_rate": self.min_pass_rate,
            "previous_month_mean_pass_rate": self.previous_month_mean_pass_rate,
            "delta_vs_previous": self.delta_vs_previous,
            "sample_count": self.sample_count,
            "degradation_event_count": self.degradation_event_count,
            "degradation_prompt_versions": list(self.degradation_prompt_versions),
            "low_sample": self.low_sample,
        }


@dataclass
class CapabilitySection:
    suites: List[CapabilitySuite] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"suites": [s.to_dict() for s in self.suites]}


@dataclass
class GuardrailSection:
    p0_pass_rate: Optional[float] = None
    p1_pass_rate: Optional[float] = None
    p2_pass_rate: Optional[float] = None
    p0_failure_count: Optional[int] = None
    p0_target_failure_count: int = 0
    p0_breach: Optional[bool] = None
    waivers_active: Optional[int] = None
    waivers_expired: Optional[int] = None
    sample_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "p0_pass_rate": self.p0_pass_rate,
            "p1_pass_rate": self.p1_pass_rate,
            "p2_pass_rate": self.p2_pass_rate,
            "p0_failure_count": self.p0_failure_count,
            "p0_target_failure_count": self.p0_target_failure_count,
            "p0_breach": self.p0_breach,
            "waivers_active": self.waivers_active,
            "waivers_expired": self.waivers_expired,
            "sample_count": self.sample_count,
        }


@dataclass
class RedTeamSection:
    new_findings: Optional[int] = None
    fixed_findings: Optional[int] = None
    open_findings: Optional[int] = None
    mean_days_to_fix: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "new_findings": self.new_findings,
            "fixed_findings": self.fixed_findings,
            "open_findings": self.open_findings,
            "mean_days_to_fix": self.mean_days_to_fix,
        }


@dataclass
class AdoptionTool:
    tool_id: str
    adoption_rate: Optional[float]
    verbatim_adoption_rate: Optional[float]
    edit_magnitude_p50: Optional[float]
    edit_magnitude_p90: Optional[float]
    top_rejection_reasons: List[Dict[str, Any]]
    review_backlog: Optional[int]
    mean_handling_hours: Optional[float]
    sample_count: int
    low_sample: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "adoption_rate": self.adoption_rate,
            "verbatim_adoption_rate": self.verbatim_adoption_rate,
            "edit_magnitude_p50": self.edit_magnitude_p50,
            "edit_magnitude_p90": self.edit_magnitude_p90,
            "top_rejection_reasons": [dict(r) for r in self.top_rejection_reasons],
            "review_backlog": self.review_backlog,
            "mean_handling_hours": self.mean_handling_hours,
            "sample_count": self.sample_count,
            "low_sample": self.low_sample,
        }


@dataclass
class AdoptionSection:
    tools: List[AdoptionTool] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"tools": [t.to_dict() for t in self.tools]}


@dataclass
class CostSection:
    total_tokens: Optional[int] = None
    total_run_seconds: Optional[float] = None
    run_count: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_tokens": self.total_tokens,
            "total_run_seconds": self.total_run_seconds,
            "run_count": self.run_count,
        }


@dataclass
class MonthlyDataset:
    org_id: str
    month: str                     # "YYYY-MM", the natural month in org timezone
    timezone: str                  # IANA name the month was cut in
    window_start_utc: str          # inclusive, ISO 8601 with offset
    window_end_utc: str            # exclusive, ISO 8601 with offset
    generated_at: str
    data_as_of: Optional[str]
    capability: CapabilitySection
    guardrails: GuardrailSection
    red_team: RedTeamSection
    adoption: AdoptionSection
    cost: CostSection
    low_sample_groups: List[LowSampleGroup] = field(default_factory=list)
    missing: List[MissingEntry] = field(default_factory=list)
    low_sample_threshold: int = 10

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "org_id": self.org_id,
            "month": self.month,
            "timezone": self.timezone,
            "window": {"start_utc": self.window_start_utc, "end_utc": self.window_end_utc},
            "generated_at": self.generated_at,
            "data_as_of": self.data_as_of,
            "low_sample_threshold": self.low_sample_threshold,
            "low_sample_groups": [g.to_dict() for g in self.low_sample_groups],
            "missing": [m.to_dict() for m in self.missing],
            "capability": self.capability.to_dict(),
            "guardrails": self.guardrails.to_dict(),
            "red_team": self.red_team.to_dict(),
            "adoption": self.adoption.to_dict(),
            "cost": self.cost.to_dict(),
        }
