# stg_order_lines: automatic mismatch, corrected match

- Old job: `legacy/pandas/stg_order_lines`
- Automatic conversion: `dbt/models/automatic/stg_order_lines.sql`, by **model**, 4 attempts (4 model calls)
- Corrected version: `dbt/models/corrected/stg_order_lines.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: a line with no updated_at counted as the newest, not the oldest; other blanks than spaces were kept.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 808 vs 808; 0 missing, 0 extra, 17 changed; first difference (changed) in sku: 'SKU-0101' vs 'SKU-010'; expected row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-0101', 'qty': 6, 'unit_price_cents': 13601}, actual row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-010', 'qty': 5, 'unit_price_cents': 13600}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: match; rows 808 vs 808; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (5)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- order_lines.order_id, NULL: the old job's output types change: order_id from int64 to double
- order_lines.line_no, NULL: the old job's output types change: line_no from int64 to double
- order_lines.qty, NULL: the old job's output types change: qty from int64 to double
- order_lines.unit_price_cents, NULL: the old job's output types change: unit_price_cents from int64 to double
- order_lines, two rows with the same order_id and line_no and load_id: the old job's result depends on the order of its input rows

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'order_lines': 277}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- duplicate keys: df.drop_duplicates(["order_id", "line_no"], keep="last") (every copy is kept)
- duplicate keys: df.drop_duplicates(["order_id", "line_no"], keep="last") (the other copy is kept)
- empty sort order: sort by updated_at (empty values sort at the other end)
- duplicate keys: sort by updated_at (sorted the other way)
- duplicate keys: sort by updated_at (this sort column is ignored)
- empty sort order: sort by load_id (empty values sort at the other end)
- duplicate keys: sort by load_id (sorted the other way)
- upper or lower case: df["sku"].str.rstrip().str.upper() (no upper)
- upper or lower case: df["sku"].str.rstrip().str.upper() (only English letters change)
- upper or lower case: df["sku"].str.rstrip().str.upper() (DuckDB's letters)
- trailing spaces: df["sku"].str.rstrip() (no rstrip)
- trailing spaces: df["sku"].str.rstrip() (both ends)
- trailing spaces: df["sku"].str.rstrip() (only spaces)
- trailing spaces: df["sku"].str.rstrip() (wide spaces kept)

## Attempts of the automatic conversion

### 1. model: mismatch

```sql
WITH cleaned_order_lines AS (
    SELECT
        order_id,
        line_no,
        rtrim(upper(sku)) AS sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id
    FROM
        order_lines
)
SELECT
    order_id,
    line_no,
    sku,
    qty,
    unit_price_cents
FROM (
    SELECT
        order_id,
        line_no,
        sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id,
        ROW_NUMBER() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC NULLS FIRST, load_id DESC) AS rn
    FROM
        cleaned_order_lines
) ranked
WHERE
    rn = 1
ORDER BY
    order_id,
    line_no;
```

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 808 vs 808; 0 missing, 0 extra, 17 changed; first difference (changed) in sku: 'SKU-0101' vs 'SKU-010'; expected row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-0101', 'qty': 6, 'unit_price_cents': 13601}, actual row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-010', 'qty': 5, 'unit_price_cents': 13600}

### 2. model: mismatch

```sql
WITH cleaned_order_lines AS (
    SELECT
        order_id,
        line_no,
        rtrim(upper(sku)) AS sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id
    FROM
        order_lines
)
SELECT
    order_id,
    line_no,
    sku,
    qty,
    unit_price_cents
FROM (
    SELECT
        order_id,
        line_no,
        sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id,
        ROW_NUMBER() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC NULLS FIRST, load_id DESC) AS rn
    FROM
        cleaned_order_lines
) ranked
WHERE
    rn = 1
ORDER BY
    order_id,
    line_no;
```

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 808 vs 808; 0 missing, 0 extra, 17 changed; first difference (changed) in sku: 'SKU-0101' vs 'SKU-010'; expected row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-0101', 'qty': 6, 'unit_price_cents': 13601}, actual row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-010', 'qty': 5, 'unit_price_cents': 13600}

### 3. model: mismatch

```sql
WITH cleaned_order_lines AS (
    SELECT
        order_id,
        line_no,
        rtrim(upper(sku)) AS sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id
    FROM
        order_lines
)
SELECT
    order_id,
    line_no,
    sku,
    qty,
    unit_price_cents
FROM (
    SELECT
        order_id,
        line_no,
        sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id,
        ROW_NUMBER() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC NULLS FIRST, load_id DESC) AS rn
    FROM
        cleaned_order_lines
) ranked
WHERE
    rn = 1
ORDER BY
    order_id,
    line_no;
```

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 808 vs 808; 0 missing, 0 extra, 17 changed; first difference (changed) in sku: 'SKU-0101' vs 'SKU-010'; expected row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-0101', 'qty': 6, 'unit_price_cents': 13601}, actual row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-010', 'qty': 5, 'unit_price_cents': 13600}

### 4. model: mismatch

```sql
WITH cleaned_order_lines AS (
    SELECT
        order_id,
        line_no,
        rtrim(upper(sku)) AS sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id
    FROM
        order_lines
)
SELECT
    order_id,
    line_no,
    sku,
    qty,
    unit_price_cents
FROM (
    SELECT
        order_id,
        line_no,
        sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id,
        ROW_NUMBER() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC NULLS FIRST, load_id DESC) AS rn
    FROM
        cleaned_order_lines
) ranked
WHERE
    rn = 1
ORDER BY
    order_id,
    line_no;
```

- normal data: match; rows 599 vs 599; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 808 vs 808; 0 missing, 0 extra, 17 changed; first difference (changed) in sku: 'SKU-0101' vs 'SKU-010'; expected row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-0101', 'qty': 6, 'unit_price_cents': 13601}, actual row {'order_id': 1060, 'line_no': 1060, 'sku': 'SKU-010', 'qty': 5, 'unit_price_cents': 13600}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_order_lines.json`.
