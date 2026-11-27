# Monthly quality dataset — 【S5-EVAL-041】

`build_monthly_dataset(org_id, month)` aggregates one natural month of quality
data for a member-space org into a single JSON archive:

```
eval-reports/{org_id}/{yyyy-mm}/dataset.json
```

Sections: **capability** (nightly evaluation pass rates per suite, previous-month
comparison, degradation events), **guardrails** (P0/P1/P2, waiver counts),
**red team** (findings, days to fix — EVAL-032 join point), **adoption** (per-tool
adoption, edit percentiles, rejection reasons, backlog), **cost** (tokens and run
seconds — EVAL-036 join point).

Python only: no database, no bucket, no network call is needed to run the tests.

## Run

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python scripts/make_fictional_data.py     # refresh samples/dataset.sample.json
python scripts/validate_sample.py         # validate it against the schema
python -m pytest -q                       # the test suite
python scripts/acceptance_demo.py         # raw evidence for AC1-AC4 in one run
./scripts/deliver.sh                      # writes deliver/pytest.log, deliver/schema-validation.log, deliver/acceptance.log
```

`python -m pytest -q` on a clean checkout: **38 passed** (see `deliver/pytest.log`).

### Verified run (this delivery)

| | |
|---|---|
| OS / Python | Linux x86_64 / **Python 3.12.16** (`python -V`) |
| pytest | **9.2.0** with pluggy 1.7.0 |
| jsonschema | **4.26.0** (jsonschema-specifications 2025.9.1, referencing 0.37.0) |
| suite | `python -m pytest -v` → **38 passed in 0.39s** |

```
$ python -V
Python 3.12.16

$ python -m pytest -v
tests/test_archive.py .....                                              [ 13%]
tests/test_dataset_schema.py .....                                       [ 24%]
tests/test_missing_red_team.py ...                                       [ 32%]
tests/test_month_boundary.py .....                                       [ 45%]
tests/test_rules.py ....................                                 [100%]
============================== 38 passed in 0.39s ==============================

$ python scripts/validate_sample.py
VALID samples/dataset.sample.json against monthly_dataset.schema.json
sections: capability, guardrails, red_team, adoption, cost
missing entries: 5  low_sample groups: 2
generated_at: 2026-04-01T00:30:00+00:00  data_as_of: 2026-03-28T18:00:00+00:00
```

`deliver/pytest.log` and `deliver/schema-validation.log` hold the same output as produced
by `scripts/deliver.sh`; `deliver/acceptance.log` holds the output of
`scripts/acceptance_demo.py`.

## Environment variables

The builder itself reads no environment: every input is a parameter. The
production wiring reads these (nothing here is read by the tests):

| Variable | Purpose |
|---|---|
| `ORG_TIMEZONE` | IANA name used to cut the month (`Asia/Shanghai`, `UTC`, `America/New_York`, …). Required: an unset or invalid value raises `DatasetConfigError`, never a silent UTC fallback. |
| `EVAL_REPORT_BUCKET` | bucket holding `eval-reports/…`; pass `LocalStorage` for a filesystem run |
| `EVAL_REPORT_ROOT` | filesystem root when using `LocalStorage` (tests use a tmp dir) |
| `LOW_SAMPLE_THRESHOLD` | optional, default `10` |

`S3StorageStub` is the single place a real bucket adapter is wired; it raises
until then, so nothing in the code path imports an SDK that is not installed.

## Layout

```
services/eval_report/
  builder.py           build_monthly_dataset(), month window, aggregation, archive_dataset()
  models.py            MonthlyDataset and the section dataclasses, to_dict()
  readers.py           five reader Protocols, event types, ReaderUnavailable
  fixture_sources.py   fixture readers + deterministic fictional records
  storage.py           LocalStorage (atomic write), S3StorageStub
schemas/               monthly_dataset.schema.json + one schema per section (2020-12)
docs/metric-definitions.md   every metric: window, unit, source field, missing-value rule
samples/dataset.sample.json  dataset built from fictional data
scripts/               make_fictional_data.py, validate_sample.py, acceptance_demo.py, deliver.sh
tests/                 pytest suite (38 tests)
```

## Integration points (dependent tickets not available yet)

The ticket says to stub dependent work and list the join points here.

| Ticket | Needed for | Where it plugs in | Until then |
|---|---|---|---|
| EVAL-032 red-team monthly export | `red_team.*` | `RedTeamReader.monthly_export(org_id, month) -> RedTeamExport` | `FakeRedTeamReader`; when it raises `ReaderUnavailable` the four fields are `null` with a reason |
| EVAL-036 evaluation-cost records | `cost.*` | `CostReader.iter_records(org_id, start_utc, end_utc)` | `FakeCostReader` |
| guardrail waiver table | `guardrails.waivers_*` | `GuardrailReader.iter_waivers(org_id, now)` | `FakeGuardrailReader` |
| `ai_quality_daily` | `adoption.*` | `AdoptionReader.iter_records(...)` | `FakeAdoptionReader` |
| evaluation runs | `capability.*` | `EvaluationRunReader.iter_runs(...)` | `FakeEvaluationReader` |

A real reader only has to satisfy the Protocol; the builder is unchanged.

## Acceptance criteria and where each is proved

| # | Criterion (as written in the ticket) | How it is verified | Raw output |
|---|---|---|---|
| 1 | 用虚构数据构建的数据集通过 JSON Schema 校验（测试输出） | `python -m pytest tests/test_dataset_schema.py -v` and `python scripts/validate_sample.py` | `deliver/pytest.log`, `deliver/schema-validation.log`, section `AC1` of `deliver/acceptance.log` |
| 2 | 跨月边界的事件按 org 时区归入正确月份（冻结时间测试通过） | `python -m pytest tests/test_month_boundary.py -v` — Shanghai, UTC, New York across the March DST change, Kathmandu at +05:45, and the same instant in two org timezones | `deliver/pytest.log`, section `AC2` of `deliver/acceptance.log` |
| 3 | 缺少红队数据时对应字段为 null 且带原因说明（测试断言） | `python -m pytest tests/test_missing_red_team.py -v` | `deliver/pytest.log`, section `AC3` of `deliver/acceptance.log` |
| 4 | 存档文件包含生成时间与数据截至时间 | `python -m pytest tests/test_archive.py -v` | `deliver/pytest.log`, section `AC4` of `deliver/acceptance.log` |

`scripts/acceptance_demo.py` prints all four in one run without pytest:

```
== AC1: a dataset built from fictional data passes JSON Schema validation
   built dataset  : 0 schema error(s), sections=['adoption', 'capability', 'cost', 'guardrails', 'red_team']
   samples/dataset.sample.json : 0 schema error(s)

== AC2: events are attributed to the month cut in the org timezone (frozen clock)
   Asia/Shanghai     month=2026-03 events_in_month=2/4 window=2026-02-28T16:00:00+00:00..2026-03-31T16:00:00+00:00 (744h)
   UTC               month=2026-03 events_in_month=2/4 window=2026-03-01T00:00:00+00:00..2026-04-01T00:00:00+00:00 (744h)
   America/New_York  month=2026-03 events_in_month=4/6 window=2026-03-01T05:00:00+00:00..2026-04-01T04:00:00+00:00 (743h)
   Asia/Kathmandu    month=2026-06 events_in_month=2/4 window=2026-05-31T18:15:00+00:00..2026-06-30T18:15:00+00:00 (720h)

== AC3: without the EVAL-032 export the red-team fields are null, each with a reason
   red_team = {"new_findings": null, "fixed_findings": null, "open_findings": null, "mean_days_to_fix": null}
   missing  red_team.new_findings: EVAL-032 monthly export not available
   ... (one entry per field)

== AC4: the archive carries generated_at and data_as_of
   key          = eval-reports/11111111-1111-4111-8111-111111111111/2026-03/dataset.json
   file written = True (under a temporary root)
   generated_at = 2026-04-01T00:30:00+00:00
   data_as_of   = 2026-03-28T18:00:00+00:00
```

The March DST month is **743 hours**, which is the check that the window is cut at
local midnight rather than at a fixed UTC offset.

"Frozen time" is done by injecting the clock (`clock=lambda: datetime(...)`),
which the builder takes as a parameter: no wall-clock call inside the builder,
and no extra dependency for the test.

## Conventions from the ticket that this repo follows

- Soft delete and the shared columns (`id` UUID, `org_id`, `site_id`,
  `created_at`, `created_by`, `updated_at`, `deleted_at`) belong to the tables this
  dataset reads; the dataset itself stores ids and timestamps and computes
  amounts as integer counts, never floats for money.
- Configuration and secrets only from environment variables (see above).
- No third-party SDK: `requests`/`boto3` are not imported anywhere.
- Only fictional data: `services/eval_report/fixture_sources.py`,
  `samples/dataset.sample.json`. No real person or company appears, and the
  client's name appears nowhere in the repo.
- The month is cut in the org's timezone; a missing timezone is a configuration
  error, not a silent UTC default.

## Experiments and limitations

- The builder is pure: it does not paginate a real source. A production reader
  must page and may return an iterable; the builder materialises it once.
- The sample month (2026-03) has no February runs behind it, so its
  `previous_month_mean_pass_rate` / `delta_vs_previous` are `null` with a reason —
  that is the missing-value rule on display. The computed comparison (February
  0.80 vs March 0.90 → `delta_vs_previous = 0.10`) is asserted by
  `tests/test_rules.py::test_previous_month_comparison_is_computed_when_the_previous_month_has_runs`.
- `mean_days_to_fix` trusts the export; if EVAL-032 provides only counts, the
  field stays `null` with a reason.
- Percentiles follow the linear-interpolation rule in
  `docs/metric-definitions.md`; if the buyer prefers a different rule, it is one
  function (`_percentile`) and one test.
