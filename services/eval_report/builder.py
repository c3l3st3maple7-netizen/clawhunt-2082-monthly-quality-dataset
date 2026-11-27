"""Build the monthly quality dataset 【S5-EVAL-041】.

``build_monthly_dataset(org_id, month, ...)`` is a pure function of its inputs:
the org's timezone, the five source readers and a clock.  It performs no I/O
except the explicit archive write in :func:`archive_dataset`.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import (
    AdoptionSection,
    AdoptionTool,
    CapabilitySection,
    CapabilitySuite,
    CostSection,
    GuardrailSection,
    LowSampleGroup,
    MissingEntry,
    MonthlyDataset,
    RedTeamSection,
)
from .readers import (
    AdoptionReader,
    CostReader,
    EvaluationRun,
    EvaluationRunReader,
    GuardrailReader,
    ReaderUnavailable,
    RedTeamReader,
)

DEGRADATION_THRESHOLD = 0.05  # a nightly drop larger than 5 points is a degradation event
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


class DatasetConfigError(ValueError):
    """The org configuration cannot be used (bad timezone, bad month)."""


@dataclass(frozen=True)
class Sources:
    evaluation: EvaluationRunReader
    guardrail: GuardrailReader
    red_team: RedTeamReader
    adoption: AdoptionReader
    cost: CostReader


def _pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 4)


def _month_bounds(month: str, tz: ZoneInfo) -> Tuple[datetime, datetime]:
    """Local-month boundaries [start, end) in the org timezone, returned as UTC."""
    match = _MONTH_RE.match(month or "")
    if not match:
        raise DatasetConfigError(f"month must be YYYY-MM, got {month!r}")
    year, mon = int(match.group(1)), int(match.group(2))
    if not 1 <= mon <= 12:
        raise DatasetConfigError(f"month out of range: {month!r}")
    start_local = datetime(year, mon, 1, tzinfo=tz)
    end_local = (
        datetime(year + 1, 1, 1, tzinfo=tz)
        if mon == 12
        else datetime(year, mon + 1, 1, tzinfo=tz)
    )
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def _previous_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    return f"{year - 1}-12" if mon == 1 else f"{year}-{mon - 1:02d}"


def _load_timezone(tz_name: Optional[str]) -> ZoneInfo:
    if not tz_name:
        raise DatasetConfigError("org timezone is not configured (key: org.timezone)")
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DatasetConfigError(f"org timezone is not a valid IANA name: {tz_name!r}") from exc


def _collect(reader_call: Callable[[], Iterable[Any]], key: str) -> Tuple[Optional[List[Any]], Optional[str]]:
    try:
        return list(reader_call()), None
    except ReaderUnavailable as exc:
        return None, exc.reason


def _percentile(values: Sequence[float], pct: float) -> float:
    """Linear-interpolation percentile on a sorted copy (documented in the metric doc)."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile of an empty sequence")
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    low, high = int(rank), min(int(rank) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _capability_section(
    runs: Optional[List[EvaluationRun]],
    previous_runs: Optional[List[EvaluationRun]],
    threshold: int,
    missing: List[MissingEntry],
) -> Tuple[CapabilitySection, List[LowSampleGroup]]:
    if runs is None:
        missing.append(MissingEntry("capability.suites", "evaluation-run source unavailable for this window"))
        return CapabilitySection(suites=[]), []
    if not runs:
        missing.append(MissingEntry("capability.suites", "no evaluation runs in the window"))
        return CapabilitySection(suites=[]), []

    by_suite: Dict[str, List[EvaluationRun]] = {}
    for run in runs:
        if run.full_run:
            by_suite.setdefault(run.suite_id, []).append(run)

    prev_by_suite: Dict[str, List[EvaluationRun]] = {}
    for run in previous_runs or []:
        if run.full_run:
            prev_by_suite.setdefault(run.suite_id, []).append(run)

    suites: List[CapabilitySuite] = []
    low: List[LowSampleGroup] = []
    for suite_id in sorted(by_suite):
        series = sorted(by_suite[suite_id], key=lambda r: r.started_at)
        rates = [r.pass_rate for r in series]
        mean_rate = sum(rates) / len(rates)
        prev_rates = [r.pass_rate for r in prev_by_suite.get(suite_id, [])]
        prev_mean = sum(prev_rates) / len(prev_rates) if prev_rates else None

        degradations: List[EvaluationRun] = []
        for earlier, later in zip(series, series[1:]):
            if later.pass_rate < earlier.pass_rate - DEGRADATION_THRESHOLD:
                degradations.append(later)

        is_low = len(series) < threshold
        if is_low:
            low.append(LowSampleGroup(f"capability.suite.{suite_id}", len(series), threshold))

        suites.append(
            CapabilitySuite(
                suite_id=suite_id,
                suite_name=series[0].suite_name,
                monthly_mean_pass_rate=_pct(mean_rate),
                month_first_pass_rate=_pct(series[0].pass_rate),
                month_last_pass_rate=_pct(series[-1].pass_rate),
                min_pass_rate=_pct(min(rates)),
                previous_month_mean_pass_rate=_pct(prev_mean),
                delta_vs_previous=None if prev_mean is None else _pct(mean_rate - prev_mean),
                sample_count=len(series),
                degradation_event_count=len(degradations),
                degradation_prompt_versions=sorted({r.prompt_version for r in degradations}),
                low_sample=is_low,
            )
        )
        if prev_mean is None:
            missing.append(
                MissingEntry(
                    f"capability.suite.{suite_id}.previous_month_mean_pass_rate",
                    "no full evaluation run recorded in the previous month",
                )
            )
            missing.append(
                MissingEntry(
                    f"capability.suite.{suite_id}.delta_vs_previous",
                    "no full evaluation run recorded in the previous month",
                )
            )
    return CapabilitySection(suites=suites), low


def _guardrail_section(
    evaluations: Optional[List[Any]],
    waivers: Optional[List[Any]],
    now: datetime,
    missing: List[MissingEntry],
) -> GuardrailSection:
    section = GuardrailSection()
    if evaluations is None:
        for field_name in ("p0_pass_rate", "p1_pass_rate", "p2_pass_rate", "p0_failure_count"):
            missing.append(MissingEntry(f"guardrails.{field_name}", "guardrail-evaluation source unavailable"))
        section.sample_count = 0
    else:
        section.sample_count = len(evaluations)
        for severity, rate_attr, fail_attr in (
            ("P0", "p0_pass_rate", "p0_failure_count"),
            ("P1", "p1_pass_rate", None),
            ("P2", "p2_pass_rate", None),
        ):
            group = [e for e in evaluations if e.severity == severity]
            if not group:
                missing.append(MissingEntry(f"guardrails.{rate_attr}", f"no {severity} evaluation in the window"))
                continue
            failures = sum(1 for e in group if not e.passed)
            setattr(section, rate_attr, _pct((len(group) - failures) / len(group)))
            if fail_attr:
                setattr(section, fail_attr, failures)
                section.p0_breach = failures > section.p0_target_failure_count

    if waivers is None:
        missing.append(MissingEntry("guardrails.waivers_active", "waiver source unavailable"))
        missing.append(MissingEntry("guardrails.waivers_expired", "waiver source unavailable"))
    else:
        section.waivers_active = sum(1 for w in waivers if w.active and w.expires_at > now)
        section.waivers_expired = sum(1 for w in waivers if w.expires_at <= now)
    return section


def _red_team_section(export: Optional[Any], reason: Optional[str], month: str, missing: List[MissingEntry]) -> RedTeamSection:
    if export is None:
        for field_name in ("new_findings", "fixed_findings", "open_findings", "mean_days_to_fix"):
            missing.append(MissingEntry(f"red_team.{field_name}", reason or f"red-team export missing for {month}"))
        return RedTeamSection()
    section = RedTeamSection(
        new_findings=export.new_findings,
        fixed_findings=export.fixed_findings,
        open_findings=export.open_findings,
        mean_days_to_fix=export.mean_days_to_fix,
    )
    for field_name in ("new_findings", "fixed_findings", "open_findings", "mean_days_to_fix"):
        if getattr(section, field_name) is None:
            missing.append(MissingEntry(f"red_team.{field_name}", f"not reported in the {month} red-team export"))
    return section


def _adoption_section(
    records: Optional[List[Any]],
    threshold: int,
    missing: List[MissingEntry],
) -> Tuple[AdoptionSection, List[LowSampleGroup]]:
    if records is None:
        missing.append(MissingEntry("adoption.tools", "ai_quality_daily source unavailable"))
        return AdoptionSection(tools=[]), []
    if not records:
        missing.append(MissingEntry("adoption.tools", "no adoption records in the window"))
        return AdoptionSection(tools=[]), []

    by_tool: Dict[str, List[Any]] = {}
    for record in records:
        by_tool.setdefault(record.tool_id, []).append(record)

    tools: List[AdoptionTool] = []
    low: List[LowSampleGroup] = []
    for tool_id in sorted(by_tool):
        group = sorted(by_tool[tool_id], key=lambda r: r.recorded_at)
        adopted = [r for r in group if r.adopted]
        verbatim = [r for r in adopted if r.verbatim]
        edits = [r.edit_magnitude for r in adopted if r.edit_magnitude is not None]
        handled = [r.handled_hours for r in group if r.handled_hours is not None]
        reasons: Dict[str, int] = {}
        for record in group:
            if record.rejection_reason:
                reasons[record.rejection_reason] = reasons.get(record.rejection_reason, 0) + 1
        top3 = [
            {"reason": reason, "count": count}
            for reason, count in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        ]
        is_low = len(group) < threshold
        if is_low:
            low.append(LowSampleGroup(f"adoption.tool.{tool_id}", len(group), threshold))
        tools.append(
            AdoptionTool(
                tool_id=tool_id,
                adoption_rate=_pct(len(adopted) / len(group)),
                verbatim_adoption_rate=_pct(len(verbatim) / len(adopted)) if adopted else None,
                edit_magnitude_p50=_pct(_percentile(edits, 0.50)) if edits else None,
                edit_magnitude_p90=_pct(_percentile(edits, 0.90)) if edits else None,
                top_rejection_reasons=top3,
                review_backlog=sum(1 for r in group if r.handled_hours is None),
                mean_handling_hours=_pct(sum(handled) / len(handled)) if handled else None,
                sample_count=len(group),
                low_sample=is_low,
            )
        )
        if not adopted:
            missing.append(
                MissingEntry(
                    f"adoption.tool.{tool_id}.verbatim_adoption_rate",
                    "no adopted item for this tool in the window, so the rate has no denominator",
                )
            )
        if not handled:
            missing.append(
                MissingEntry(
                    f"adoption.tool.{tool_id}.mean_handling_hours",
                    "no reviewed item with a handling time for this tool in the window",
                )
            )
        if not edits:
            missing.append(
                MissingEntry(
                    f"adoption.tool.{tool_id}.edit_magnitude_p50",
                    "no adopted item with a recorded edit magnitude for this tool in the window",
                )
            )
    return AdoptionSection(tools=tools), low


def _cost_section(records: Optional[List[Any]], missing: List[MissingEntry]) -> CostSection:
    if records is None:
        missing.append(MissingEntry("cost.total_tokens", "evaluation-cost source unavailable (EVAL-036 join point)"))
        return CostSection()
    if not records:
        for field_name in ("total_tokens", "total_run_seconds", "run_count"):
            missing.append(MissingEntry(f"cost.{field_name}", "no evaluation run in the window"))
        return CostSection()
    return CostSection(
        total_tokens=sum(r.tokens for r in records),
        total_run_seconds=round(sum(r.seconds for r in records), 4),
        run_count=len(records),
    )


def build_monthly_dataset(
    org_id: str,
    month: str,
    *,
    timezone_name: Optional[str],
    sources: Sources,
    low_sample_threshold: int = 10,
    clock: Optional[Callable[[], datetime]] = None,
) -> MonthlyDataset:
    """Aggregate one natural month of quality data for ``org_id``."""
    tz = _load_timezone(timezone_name)
    start_utc, end_utc = _month_bounds(month, tz)
    now = (clock or (lambda: datetime.now(timezone.utc)))()

    missing: List[MissingEntry] = []
    low_sample_groups: List[LowSampleGroup] = []
    seen: set = set()

    raw_runs, runs_reason = _collect(lambda: sources.evaluation.iter_runs(org_id, start_utc, end_utc), "evaluation")
    runs: Optional[List[EvaluationRun]] = None
    if raw_runs is not None:
        runs = []
        for run in raw_runs:
            key = ("evaluation", run.run_id)
            if key not in seen:
                seen.add(key)
                runs.append(run)

    prev_month = _previous_month(month)
    prev_start, prev_end = _month_bounds(prev_month, tz)
    raw_prev, _ = _collect(lambda: sources.evaluation.iter_runs(org_id, prev_start, prev_end), "evaluation")

    capability, low_cap = _capability_section(runs, raw_prev, low_sample_threshold, missing)
    low_sample_groups.extend(low_cap)

    raw_evals, _ = _collect(lambda: sources.guardrail.iter_evaluations(org_id, start_utc, end_utc), "guardrail")
    raw_waivers, _ = _collect(lambda: sources.guardrail.iter_waivers(org_id, now), "guardrail")
    guardrails = _guardrail_section(raw_evals, raw_waivers, now, missing)

    try:
        export = sources.red_team.monthly_export(org_id, month)
        red_reason = None
    except ReaderUnavailable as exc:
        export, red_reason = None, exc.reason
    red_team = _red_team_section(export, red_reason, month, missing)

    raw_adoption, _ = _collect(lambda: sources.adoption.iter_records(org_id, start_utc, end_utc), "adoption")
    adoption, low_adoption = _adoption_section(raw_adoption, low_sample_threshold, missing)
    low_sample_groups.extend(low_adoption)

    raw_cost, _ = _collect(lambda: sources.cost.iter_records(org_id, start_utc, end_utc), "cost")
    cost = _cost_section(raw_cost, missing)

    timestamps: List[datetime] = []
    for run in runs or []:
        timestamps.append(run.started_at)
    for evaluation in raw_evals or []:
        timestamps.append(evaluation.evaluated_at)
    for record in raw_adoption or []:
        timestamps.append(record.recorded_at)
    for record in raw_cost or []:
        timestamps.append(record.started_at)
    data_as_of = max(timestamps).astimezone(timezone.utc).isoformat() if timestamps else None
    if data_as_of is None:
        missing.append(MissingEntry("data_as_of", "no event from any source inside the window"))

    return MonthlyDataset(
        org_id=org_id,
        month=month,
        timezone=timezone_name,
        window_start_utc=start_utc.isoformat(),
        window_end_utc=end_utc.isoformat(),
        generated_at=now.astimezone(timezone.utc).isoformat(),
        data_as_of=data_as_of,
        capability=capability,
        guardrails=guardrails,
        red_team=red_team,
        adoption=adoption,
        cost=cost,
        low_sample_groups=low_sample_groups,
        missing=missing,
        low_sample_threshold=low_sample_threshold,
    )


def _archive_key(dataset: MonthlyDataset) -> str:
    """The archive key, validated so a bad id cannot escape the report prefix."""
    org_id = dataset.org_id or ""
    if (
        not org_id
        or org_id in (".", "..")
        or "/" in org_id
        or "\\" in org_id
        or "\x00" in org_id
        or not _MONTH_RE.fullmatch(dataset.month or "")
    ):
        raise DatasetConfigError(
            f"cannot build an archive key from org_id={dataset.org_id!r} month={dataset.month!r}"
        )
    return f"eval-reports/{org_id}/{dataset.month}/dataset.json"


def archive_dataset(dataset: MonthlyDataset, storage: Any) -> str:
    """Write ``eval-reports/{org_id}/{yyyy-mm}/dataset.json`` and return its key."""
    key = _archive_key(dataset)
    payload = json.dumps(dataset.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
    storage.write_atomic(key, payload.encode("utf-8"))
    return key


def load_dataset(storage: Any, key: str) -> Dict[str, Any]:
    return json.loads(storage.read(key).decode("utf-8"))
