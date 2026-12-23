# stg_coupons: automatic mismatch, corrected match

- Old job: `legacy/sql/stg_coupons`
- Automatic conversion: `dbt/models/automatic/stg_coupons.sql`, by **model**, 4 attempts (3 model calls)
- Corrected version: `dbt/models/corrected/stg_coupons.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: rtrim also removed wide spaces, which merged codes that Postgres keeps apart; ß became ẞ.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 288 vs 272; 18 missing, 2 extra, 16 changed; first difference (changed) in versions: 1 vs 2; expected row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 1}, actual row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 2}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: match; rows 288 vs 288; 0 missing, 0 extra, 0 changed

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

Edge rows added: {'coupons': 426}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- empty values in a group: one row per UPPER(RTRIM("coupons"."coupon_code")) (the empty group is dropped)
- duplicate keys: UPPER(RTRIM("coupons"."coupon_code")) (keys are compared before they are cleaned)
- upper or lower case: UPPER(RTRIM("coupons"."coupon_code")) (no upper)
- upper or lower case: UPPER(RTRIM("coupons"."coupon_code")) (only English letters change)
- upper or lower case: UPPER(RTRIM("coupons"."coupon_code")) (DuckDB's letters)
- duplicate keys: COUNT(*) (only one row per group)
- trailing spaces: RTRIM("coupons"."coupon_code") (no trim)
- trailing spaces: RTRIM("coupons"."coupon_code") (both ends)
- trailing spaces: RTRIM("coupons"."coupon_code") (tabs and newlines stripped too)
- trailing spaces: RTRIM("coupons"."coupon_code") (wide spaces stripped too)
- whole-number division: CAST(SUM("coupons"."percent_off") AS BIGINT) / COUNT(*) (rounded, not cut off)
- whole-number division: CAST(SUM("coupons"."percent_off") AS BIGINT) / COUNT(*) (rounded down, not toward zero)
- whole-number division: CAST(SUM("coupons"."percent_off") AS BIGINT) / COUNT(*) (through floating point)
- duplicate keys: SUM("coupons"."percent_off") (only one row per group)

## Attempts of the automatic conversion

### 1. sqlglot: mismatch

```sql
/* Average discount per code. Rows with no code form their own group. */
SELECT
  UPPER(RTRIM("coupons"."coupon_code")) AS "coupon_code",
  CAST((
    CAST(TRUNC(CAST(SUM("coupons"."percent_off") AS BIGINT) / COUNT(*)) AS BIGINT)
  ) AS BIGINT) AS "percent_off",
  COUNT(*) AS "versions"
FROM "coupons" AS "coupons"
GROUP BY
  UPPER(RTRIM("coupons"."coupon_code"))
ORDER BY
  "coupon_code"
```

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 288 vs 272; 18 missing, 2 extra, 36 changed; first difference (changed) in percent_off: 9999999999999999 vs 10000000000000000; expected row {'coupon_code': 'E101', 'percent_off': 9999999999999999, 'versions': 1}, actual row {'coupon_code': 'E101', 'percent_off': 10000000000000000, 'versions': 1}

### 2. model: mismatch

```sql
SELECT
    upper(rtrim(coupon_code)) AS coupon_code,
    (sum(percent_off) // count(*))::bigint AS percent_off,
    count(*) AS versions
FROM coupons
GROUP BY 1
ORDER BY 1
```

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 288 vs 272; 18 missing, 2 extra, 16 changed; first difference (changed) in versions: 1 vs 2; expected row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 1}, actual row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 2}

### 3. model: mismatch

```sql
SELECT
    upper(rtrim(coupon_code)) AS coupon_code,
    (sum(percent_off) // count(*))::bigint AS percent_off,
    count(*) AS versions
FROM coupons
GROUP BY upper(rtrim(coupon_code))
ORDER BY upper(rtrim(coupon_code))
```

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 288 vs 272; 18 missing, 2 extra, 16 changed; first difference (changed) in versions: 1 vs 2; expected row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 1}, actual row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 2}

### 4. model: mismatch

```sql
SELECT
    upper(rtrim(coupon_code)) AS coupon_code,
    (sum(percent_off) // count(*))::bigint AS percent_off,
    count(*) AS versions
FROM coupons
GROUP BY upper(rtrim(coupon_code))
ORDER BY upper(rtrim(coupon_code))
```

- normal data: match; rows 4 vs 4; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 288 vs 272; 18 missing, 2 extra, 16 changed; first difference (changed) in versions: 1 vs 2; expected row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 1}, actual row {'coupon_code': 'E187', 'percent_off': 5, 'versions': 2}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_coupons.json`.
