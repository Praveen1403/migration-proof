# dim_date: automatic match, corrected match

- Old job: `legacy/sql/dim_date`
- Automatic conversion: `dbt/models/automatic/dim_date.sql`, by **model**, 2 attempts (1 model calls)
- Corrected version: none
- Reviewed by a person: no

## Verdict of the automatic conversion: match

From the output of `dbt run`.

- normal data: match; rows 226 vs 226; 0 missing, 0 extra, 0 changed
- edge data: match; rows 331 vs 331; 0 missing, 0 extra, 0 changed

## Verdict of the corrected version: match

The automatic version is the final one.

- normal data: match; rows 226 vs 226; 0 missing, 0 extra, 0 changed
- edge data: match; rows 331 vs 331; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (0)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- none

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'stg_orders': 176}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- duplicate keys: SELECT DISTINCT (every copy is kept)
- empty values in a group: one row per "stg_orders"."order_date" (the empty group is dropped)
- month end: DATE_TRUNC('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) (a month end moves to the next month)

## Attempts of the automatic conversion

### 1. sqlglot: failed

```sql
/* One row per day that has an order. */
SELECT DISTINCT
  "stg_orders"."order_date" AS "date_day",
  CAST(EXTRACT(YEAR FROM "stg_orders"."order_date") AS INT) AS "year",
  CAST(EXTRACT(MONTH FROM "stg_orders"."order_date") AS INT) AS "month",
  CAST((
    DATE_TRUNC('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) + INTERVAL '1 month - 1 day'
  ) AS DATE) AS "month_end",
  "stg_orders"."order_date" = CAST((
    DATE_TRUNC('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) + INTERVAL '1 month - 1 day'
  ) AS DATE) AS "is_month_end"
FROM "stg_orders" AS "stg_orders"
ORDER BY
  "date_day"
```

- failed: ConversionException: Conversion Error: Could not convert string '1 month - 1 day' to INTERVAL

LINE 7: ...('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) + INTERVAL '1 month - 1 day'
                                                                     ^^^^^^^^^^^^^^^^^^^^^^^^^^

### 2. model: match

```sql
/* One row per day that has an order. */
SELECT DISTINCT
  "stg_orders"."order_date" AS "date_day",
  CAST(EXTRACT(YEAR FROM "stg_orders"."order_date") AS INT) AS "year",
  CAST(EXTRACT(MONTH FROM "stg_orders"."order_date") AS INT) AS "month",
  CAST((
    DATE_TRUNC('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) + INTERVAL '1 month' - INTERVAL '1 day'
  ) AS DATE) AS "month_end",
  "stg_orders"."order_date" = CAST((
    DATE_TRUNC('MONTH', CAST("stg_orders"."order_date" AS TIMESTAMP)) + INTERVAL '1 month' - INTERVAL '1 day'
  ) AS DATE) AS "is_month_end"
FROM "stg_orders" AS "stg_orders"
ORDER BY
  "date_day"
```

- normal data: match; rows 226 vs 226; 0 missing, 0 extra, 0 changed
- edge data: match; rows 331 vs 331; 0 missing, 0 extra, 0 changed

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/dim_date.json`.
