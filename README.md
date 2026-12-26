# Migration Proof

[![Tests](https://github.com/Praveen1403/migration-proof/actions/workflows/test.yml/badge.svg)](https://github.com/Praveen1403/migration-proof/actions/workflows/test.yml)

**Convert old pandas and Postgres SQL jobs to dbt, then compare the new output with the old one, row by row.**

If the outputs differ, the report shows the first row that does. In this project the automatic conversion got 1 of 10 jobs right. The check found what was wrong in the other 9, and the corrected versions match.

## Why this matters

A converted job can look right. It runs, its row counts fit and its dbt tests pass. It can still give different numbers, because Postgres, pandas and DuckDB disagree on division, rounding, empty values, sort order and time zones. This project makes "the migration is correct" something you can check.

The 10 jobs (5 SQL, 5 pandas) build a small star schema. All were written for this project.

## Requirements

- [uv](https://docs.astral.sh/uv/) 0.13
- `make`
- Docker, for the Postgres database that the old SQL jobs run on
- No model and no GPU: the model's answers are recorded in `reports/calls/`

| System | Status |
|---|---|
| macOS | Developed and tested here (Apple silicon) |
| Linux | The tests, the verdicts and the Airflow run are repeated on every push |
| Windows | Not tested. Use [WSL 2](https://learn.microsoft.com/windows/wsl/install) and clone the project into its own file system, not under `/mnt/c` |

## Quick start

Run every command from the project folder.

```sh
REPLAY=1 make prove-all   # repeat all verdicts; rewrites reports/ and dbt/models/automatic/ with the same content
make test                 # 249 tests
make airflow              # run the final dbt models and their tests in Airflow (no Docker needed)
make automatic            # the same dbt tests on the automatic conversions (no Docker needed)
```

Results are in [reports/summary.md](reports/summary.md), one report per job. The first run downloads Python packages and the Postgres image. In a git clone, `git status` should show no changes afterwards.

`make prove JOB=dim_product` (with `REPLAY=1`) repeats one job. It leaves the other reports alone, and removes the summary if that no longer fits.

### Live run with the model (optional)

Install [Ollama](https://ollama.com), then:

```sh
ollama pull qwen2.5-coder:14b
make prove-all
```

The recorded answers came from digest `9ec8897f747e...` with temperature 0 and seed 42. A live run can answer differently, and it overwrites `reports/` and `dbt/models/automatic/`. The corrected versions are never written by a run.

## Results

| Job | Old job | Automatic conversion | Corrected version | What was wrong, and is corrected |
|---|---|---|---|---|
| stg_customers | SQL | mismatch | match | the letter ß in a country code became ẞ |
| stg_products | SQL | mismatch | match | wide spaces were removed too, which merged SKUs; ß; an empty `load_id` sorted last |
| stg_orders | pandas | mismatch | match | wrong month end; orders with no status were dropped; some blanks were kept |
| stg_order_lines | pandas | mismatch | match | a line with no `updated_at` counted as the newest; some blanks were kept |
| stg_coupons | SQL | mismatch | match | wide spaces were removed too, which merged codes; ß |
| dim_customer | pandas | mismatch | match | customers with no country got the wrong region |
| dim_product | pandas | mismatch | match | products with no category were dropped |
| dim_date | SQL | match | (automatic version used) | nothing |
| stg_order_charges | pandas | mismatch | match | halves were rounded away from zero, not to even |
| fact_sales | SQL | mismatch | match | the discount was rounded, not cut off, and lost digits on very large amounts |

**Automatic conversion: 1 match, 9 mismatch.** It is sqlglot, then a small local model with 3 retries. The failures are of three kinds: plain mistakes (`stg_orders` is wrong in 261 of its 269 normal rows), empty values handled the wrong way, and rare input such as ß, wide spaces or amounts above 9,000,000,000,000,000. In `stg_customers`, only ß is wrong: 2 of 376 rows. Only `stg_orders` differs on normal data.

**Final models: 10 match** (9 corrected versions, and the automatic `dim_date`). Corrected with AI help, not yet reviewed by a person. They went through the same proof as the automatic ones, but they were written with its findings and test rows known, so their `match` is not an independent check.

The SQL is in [dbt/models/automatic/](dbt/models/automatic/) and [dbt/models/corrected/](dbt/models/corrected/). Functions that differ between DuckDB and the old engines are in one commented file, [dbt/macros/old_engines.sql](dbt/macros/old_engines.sql). One of them, `python_upper`, holds a list of 75 rare letters that only matters if such a letter is in a SKU or coupon code.

## Example of a mismatch

From [reports/dim_product.md](reports/dim_product.md), automatic conversion. The old pandas job calls a product with no category `Uncategorised`. The converted model drops the product:

```
normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
edge data:   mismatch; rows 176 vs 169; 7 missing, 0 extra, 1 changed
```

On the normal data it looks perfect. Only the edge data, which has products without a category, shows the difference.

## A green dbt test is not a match

`make automatic` runs the 10 automatic conversions on the seed data, then 29 dbt tests (keys, fact-to-dimension links, accepted values). **All 29 pass**, although 9 of the 10 are a `mismatch`:

- The automatic `dim_product` passes `not_null` on `category_name`, although it drops every product without a category. The seed data has no such product, so the test has nothing to catch.
- The automatic `stg_orders` passes its tests while `billing_date` is wrong in 261 of its 269 rows (see [its report](reports/stg_orders.md)). No test there knows what the old job returned.

dbt tests check the shape of the output. Only the comparison with the old job says whether it is the same.

## The Airflow DAG

`dags/migration_proof.py` has three tasks: load the seed files, run the 10 final models, and run the dbt tests. Only the first may read files. A failing test fails the DAG. It runs the final models: the 9 corrected ones and the automatic `dim_date`. Each model was proven on the old jobs' inputs, not on the output of the new models before it.

`make airflow` uses `airflow dags test`, with no scheduler or web server. Airflow and dbt have separate environments. Everything Airflow writes is in `.work/`, and usage statistics are off.

## How the proof works

```
old job ─┬→ run on test data ───────────────────────┐
         └→ convert (sqlglot, or the model) → dbt ──┴→ compare → match / mismatch / not_proven
```

SQL jobs go through sqlglot first; the model gets pandas jobs and SQL that sqlglot could not get right. The model never decides a verdict: only `proof/compare.py` does. Its output is treated as untrusted: one `SELECT` that reads only the job's input tables and calls only functions on a fixed list. It runs with DuckDB's file and network access off and its settings locked, here and in Airflow. An output of more than 100,000 rows is refused. On a mismatch the model sees the first differing row and tries again, up to 3 times. After that the job is corrected in `dbt/models/corrected/`, and that version gets the same proof.

## How the test data is built

- **Normal data:** fixed, made-up seed files in `data/seed/`, deliberately clean. The old jobs' saved outputs are in `data/expected/`.
- **Edge data, from the job's code:** `proof/testdata.py` reads each job's filters, joins, divisions, rounding and text cleaning, and adds rows that hit them: halves, whole numbers too large for a double, empty values, odd spaces, duplicate keys, month ends and time zones. To show that a row really tests something, it runs a slightly wrong copy of the old job and checks that the output changes.
- **Edge data, whatever the code says:** a conversion can also be wrong about something the old job never mentions. So every input column gets, one at a time:
  - NULL
  - text: empty, only spaces, other case, a space before, a space after, two spaces inside, and near misses of a text the job's filter compares with (`canceled`)
  - numbers: 0, -7, -3000000000, 3000000000 and 9999999999999999
  - dates: 28 February 1900 and 2100, a leap day, the last and the first day of a year
- Every table also gets two equal rows, and two rows with the same key.

**Not tested:** some of these rows are left out because the old job fails on them, changes its output types, or gives a result that depends on row order. Then there is no right answer. Examples: `pack_size` 0 in `stg_products` (division by zero) and an empty `shipping_cents` in `stg_order_charges`. Every report lists them, and so does [reports/summary.md](reports/summary.md). They do not change the verdict.

## Limits

- **A `match` is not a mathematical proof.** It holds for the data tested, nothing more.
- Values other than the ones above, and two odd values in the same row, are only tested where the job's code asks for them.
- When several odd keys clean up to the same key and one row is kept, only the kept row is really tested.
- Row order and column order are ignored: a table has no fixed row order, and dbt models are read by column name. The old jobs' final sort is not checked. A different column order is shown in the report.
- 10 small sample jobs. No Talend, stored procedures, Spark or cloud warehouses.

## License

This project: [MIT](LICENSE). Main dependencies:

| Part | Version | License |
|---|---|---|
| dbt-core / dbt-duckdb | 1.12.8 / 1.12.0 | Apache-2.0 |
| Airflow | 3.4.1 | Apache-2.0 |
| DuckDB | 2.0.1 | MIT |
| pandas | 3.1.2 | BSD-3 |
| pyarrow | 27.0.0 | Apache-2.0 |
| sqlglot | 30.41.0 | MIT |
| psycopg | 3.3.10 | LGPL-3.0 |
| Postgres | 17 | PostgreSQL |
| `qwen2.5-coder:14b` (not included) | | Apache-2.0 |

dbt-core also lists `dbt-core-experimental-parser`, a prebuilt dbt 2 program. It is left out here (see `pyproject.toml`): dbt 1.12 runs it only with `--use-v2-parser`, its package declares Apache-2.0 but ships no license file, and installing it downloads a 140 MB binary from GitHub. This table does not cover every indirect dependency.
