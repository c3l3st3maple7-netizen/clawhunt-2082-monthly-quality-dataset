# Metric definitions — monthly quality dataset 【S5-EVAL-041】

Every number in `dataset.json` is defined here: its window, its unit, its source
field, and what happens when the source cannot answer. The dataset never turns a
missing value into `0`; a `0` in the file means the source returned a real zero.

## 0. Conventions

- **Window.** One natural month in the org's configured IANA timezone
  (`org.timezone`), half-open: `[YYYY-MM-01T00:00 local, next-month-01T00:00 local)`.
  Both bounds are stored as UTC in `window.start_utc` / `window.end_utc`.
- **Bucketing.** Every event is bucketed by converting its stored UTC timestamp
  into the org timezone and testing membership in the local window. An event at
  `00:00:00` local on the 1st belongs to the new month.
- **DST.** Month boundaries are built as local midnights, so a month containing a
  spring-forward is 743 hours long and one containing a fall-back is 745.
- **Rates.** Fractions in `[0, 1]`, rounded to 4 decimals (half-up via Python's
  `round`). `0.8713` in the file is `87.13%`.
- **Counts.** Integers.
- **Deduplication.** Events are de-duplicated by `(source, id)` before aggregation.
- **Missing values.** `null`, plus one entry in `missing` with
  `{field, reason}`. The field name is dotted and, for per-group values, carries
  the group id (`adoption.tool.quote-card.mean_handling_hours`).
- **Low sample.** A group with fewer than `low_sample_threshold` (default 10)
  observations is listed in `low_sample_groups` with `n` and the threshold, and
  its row carries `low_sample: true`. The dataset lists those numbers and draws
  no conclusion from them.

## 1. `capability` — nightly full evaluation runs

Source reader: `EvaluationRunReader` (`evaluation_runs`).

Only runs with `full_run = true` count; partial or smoke runs are excluded
because their denominators differ.

| Field | Definition |
|---|---|
| `sample_count` | number of full runs of that suite inside the window |
| `monthly_mean_pass_rate` | arithmetic mean of `pass_rate` over those runs |
| `month_first_pass_rate` | `pass_rate` of the earliest run in the window |
| `month_last_pass_rate` | `pass_rate` of the latest run in the window |
| `min_pass_rate` | minimum `pass_rate` in the window |
| `previous_month_mean_pass_rate` | same mean computed over the previous natural month, in the same org timezone; `null` when that month has no full run |
| `delta_vs_previous` | `monthly_mean_pass_rate - previous_month_mean_pass_rate`; `null` when either side is `null` |
| `degradation_event_count` | number of consecutive-run pairs inside the window where `pass_rate` fell by more than `DEGRADATION_THRESHOLD` (0.05) |
| `degradation_prompt_versions` | sorted unique `prompt_version` of the *later* run of each such pair |

A degradation event is relative to the suite's own previous run, not to the
monthly mean, so a gradual drift below 5 points per night produces no event even
if the month ends much lower than it started.

## 2. `guardrails` — P0/P1/P2 evaluations

Source reader: `GuardrailReader` (`guardrail_evaluations`, `waivers`).

| Field | Definition |
|---|---|
| `p0_pass_rate` / `p1_pass_rate` / `p2_pass_rate` | passed ÷ total evaluations of that severity in the window |
| `p0_failure_count` | number of P0 evaluations that did not pass; the ticket's target is `0` |
| `p0_target_failure_count` | the target, `0` |
| `p0_breach` | `true` when `p0_failure_count > p0_target_failure_count` |
| `waivers_active` | waivers that are `active` and whose `expires_at` is in the future at generation time |
| `waivers_expired` | waivers whose `expires_at` is at or before generation time |
| `sample_count` | P0 + P1 + P2 evaluations inside the window |

A severity with no evaluation in the window gives `null` plus a reason, not
`0%`: no data and a perfect score must not look the same.

## 3. `red_team` — findings from the EVAL-032 monthly export

Source reader: `RedTeamReader.monthly_export(org_id, month)` — the join point for
ticket **EVAL-032**. Fields: `new_findings`, `fixed_findings`, `open_findings`,
`mean_days_to_fix` (mean of `fixed_at - found_at` over findings fixed in the
window, in days).

When the export is unavailable, all four fields are `null` and each one has a
`missing` entry naming the source and the month.

## 4. `adoption` — per tool, from `ai_quality_daily`

Source reader: `AdoptionReader` (`ai_quality_daily`).

| Field | Definition |
|---|---|
| `adoption_rate` | adopted ÷ all records for the tool in the window |
| `verbatim_adoption_rate` | verbatim ÷ adopted (of the adopted items, how many were used unchanged); `null` when nothing was adopted |
| `edit_magnitude_p50` / `edit_magnitude_p90` | percentiles of `edit_magnitude` over adopted items, linear interpolation (see below) |
| `top_rejection_reasons` | up to 3 `{reason, count}` pairs, highest count first, ties broken alphabetically |
| `review_backlog` | records still open at the end of the window (`handled_hours is null`) |
| `mean_handling_hours` | mean `handled_hours` over reviewed items |

**Percentile rule (open decision, resolved here):** linear interpolation between
order statistics — for `n` sorted values and percentile `p`, rank `= (n-1)*p`,
linear between `floor(rank)` and `ceil(rank)`. `n = 1` returns the single value.
This is the same rule as `numpy.percentile`'s default and is covered by
`test_percentile_uses_linear_interpolation`.

## 5. `cost` — evaluation spend from EVAL-036 records

Source reader: `CostReader` — the join point for ticket **EVAL-036**.
`total_tokens` (sum of `tokens`), `total_run_seconds` (sum of `seconds`, 4
decimals), `run_count`. With no run in the window all three are `null` with a
reason, not `0`.

## 6. Envelope

| Field | Definition |
|---|---|
| `generated_at` | clock time of the build, UTC, ISO 8601 with offset |
| `data_as_of` | maximum timestamp among the events actually included, UTC, ISO 8601 with offset; `null` with a reason when the window has no event at all |
| `low_sample_threshold` | threshold in force for this build |
| `low_sample_groups` | `{group, n, threshold}` for every group below the threshold |
| `missing` | `{field, reason}` for every `null` in the document |

The archive key `eval-reports/{org_id}/{yyyy-mm}/dataset.json` is validated before
it is built: an `org_id` that is empty, `.`, `..` or contains a separator, and a
`month` that is not `YYYY-MM`, raise `DatasetConfigError` instead of writing
somewhere else in the bucket (`test_archive_rejects_an_org_id_that_would_escape_the_prefix`).
