# stg_order_charges: automatic mismatch, corrected match

- Old job: `legacy/pandas/stg_order_charges`
- Automatic conversion: `dbt/models/automatic/stg_order_charges.sql`, by **model**, 4 attempts (4 model calls)
- Corrected version: `dbt/models/corrected/stg_order_charges.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: halves were rounded away from zero, not to the even number as numpy does.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 883 vs 883; 0 missing, 0 extra, 9 changed; first difference (changed) in shipping_cents: 600 vs 601; expected row {'order_id': 743, 'line_no': 744, 'shipping_cents': 600}, actual row {'order_id': 743, 'line_no': 744, 'shipping_cents': 601}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: match; rows 883 vs 883; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (4)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- stg_order_lines.order_id, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- stg_order_lines.line_no, NULL: the old job's output types change: line_no from int64 to double
- stg_orders.order_id, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- stg_orders.shipping_cents, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')

## Not tested: no input can show it (2)

Also not part of the verdict.

- empty values in a join: merge on order_id (empty never equals empty): the old job fails on such rows: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- empty values in a group: groupby order_id (empty values form a group): the old job fails on such rows: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'stg_order_lines': 342, 'stg_orders': 204}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- rounding of halves: (df["shipping_cents"] / lines).round() (away from zero)
- whole-number division: df["shipping_cents"] / lines (whole-number division instead)

## Attempts of the automatic conversion

### 1. model: mismatch

```sql
WITH order_lines_with_shipping AS (
    SELECT 
        ol.order_id,
        ol.line_no,
        ol.sku,
        ol.qty,
        ol.unit_price_cents,
        o.shipping_cents
    FROM 
        stg_order_lines ol
    JOIN 
        stg_orders o ON ol.order_id = o.order_id
),
line_counts AS (
    SELECT 
        order_id,
        COUNT(*) AS line_count
    FROM 
        order_lines_with_shipping
    GROUP BY 
        order_id
)
SELECT 
    olws.order_id,
    olws.line_no,
    ROUND(olws.shipping_cents / lc.line_count) AS shipping_cents
FROM 
    order_lines_with_shipping olws
JOIN 
    line_counts lc ON olws.order_id = lc.order_id
ORDER BY 
    olws.order_id, 
    olws.line_no;
```

- normal data: mismatch; rows 544 vs 544; type of shipping_cents: int64 vs double; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 883 vs 883; type of shipping_cents: int64 vs double; 0 missing, 0 extra, 12 changed; first difference (changed) in shipping_cents: 600 vs 601.0; expected row {'order_id': 743, 'line_no': 744, 'shipping_cents': 600}, actual row {'order_id': 743, 'line_no': 744, 'shipping_cents': 601.0}

### 2. model: mismatch

```sql
WITH order_lines_with_shipping AS (
    SELECT 
        ol.order_id,
        ol.line_no,
        ol.sku,
        ol.qty,
        ol.unit_price_cents,
        o.shipping_cents
    FROM 
        stg_order_lines ol
    JOIN 
        stg_orders o ON ol.order_id = o.order_id
),
line_counts AS (
    SELECT 
        order_id,
        COUNT(*) AS line_count
    FROM 
        order_lines_with_shipping
    GROUP BY 
        order_id
)
SELECT 
    olws.order_id,
    olws.line_no,
    CAST(ROUND(olws.shipping_cents / lc.line_count) AS BIGINT) AS shipping_cents
FROM 
    order_lines_with_shipping olws
JOIN 
    line_counts lc ON olws.order_id = lc.order_id
ORDER BY 
    olws.order_id, 
    olws.line_no;
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 883 vs 883; 0 missing, 0 extra, 9 changed; first difference (changed) in shipping_cents: 600 vs 601; expected row {'order_id': 743, 'line_no': 744, 'shipping_cents': 600}, actual row {'order_id': 743, 'line_no': 744, 'shipping_cents': 601}

### 3. model: mismatch

```sql
WITH order_lines_with_shipping AS (
    SELECT 
        ol.order_id,
        ol.line_no,
        ol.sku,
        ol.qty,
        ol.unit_price_cents,
        o.shipping_cents
    FROM 
        stg_order_lines ol
    JOIN 
        stg_orders o ON ol.order_id = o.order_id
),
line_counts AS (
    SELECT 
        order_id,
        COUNT(*) AS line_count
    FROM 
        order_lines_with_shipping
    GROUP BY 
        order_id
)
SELECT 
    olws.order_id,
    olws.line_no,
    CAST(ROUND(olws.shipping_cents / lc.line_count, 0) AS BIGINT) AS shipping_cents
FROM 
    order_lines_with_shipping olws
JOIN 
    line_counts lc ON olws.order_id = lc.order_id
ORDER BY 
    olws.order_id, 
    olws.line_no;
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 883 vs 883; 0 missing, 0 extra, 9 changed; first difference (changed) in shipping_cents: 600 vs 601; expected row {'order_id': 743, 'line_no': 744, 'shipping_cents': 600}, actual row {'order_id': 743, 'line_no': 744, 'shipping_cents': 601}

### 4. model: mismatch

```sql
WITH order_lines_with_shipping AS (
    SELECT 
        ol.order_id,
        ol.line_no,
        ol.sku,
        ol.qty,
        ol.unit_price_cents,
        o.shipping_cents
    FROM 
        stg_order_lines ol
    JOIN 
        stg_orders o ON ol.order_id = o.order_id
),
line_counts AS (
    SELECT 
        order_id,
        COUNT(*) AS line_count
    FROM 
        order_lines_with_shipping
    GROUP BY 
        order_id
)
SELECT 
    olws.order_id,
    olws.line_no,
    CAST(ROUND(olws.shipping_cents / lc.line_count, 0) AS BIGINT) AS shipping_cents
FROM 
    order_lines_with_shipping olws
JOIN 
    line_counts lc ON olws.order_id = lc.order_id
ORDER BY 
    olws.order_id, 
    olws.line_no;
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 883 vs 883; 0 missing, 0 extra, 9 changed; first difference (changed) in shipping_cents: 600 vs 601; expected row {'order_id': 743, 'line_no': 744, 'shipping_cents': 600}, actual row {'order_id': 743, 'line_no': 744, 'shipping_cents': 601}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_order_charges.json`.
