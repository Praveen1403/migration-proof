# stg_orders: automatic mismatch, corrected match

- Old job: `legacy/pandas/stg_orders`
- Automatic conversion: `dbt/models/automatic/stg_orders.sql`, by **model**, 4 attempts (4 model calls)
- Corrected version: `dbt/models/corrected/stg_orders.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: billing_date was a month after the order, not the month end; orders without a status were dropped; other blanks than spaces were kept.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: mismatch; rows 269 vs 269; 0 missing, 0 extra, 261 changed; first difference (changed) in billing_date: datetime.date(2026, 2, 28) vs datetime.date(2026, 3, 23); expected row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 2, 28), 'coupon_code': None, 'shipping_cents': 1800}, actual row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 3, 23), 'coupon_code': None, 'shipping_cents': 1800}
- edge data: mismatch; rows 452 vs 474; 2 missing, 24 extra, 437 changed; first difference (changed) in billing_date: datetime.date(2026, 5, 31) vs datetime.date(2026, 6, 12); expected row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 5, 31), 'coupon_code': 'VIP20', 'shipping_cents': 1200}, actual row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 6, 12), 'coupon_code': 'VIP20', 'shipping_cents': 1200}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 269 vs 269; 0 missing, 0 extra, 0 changed
- edge data: match; rows 452 vs 452; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (3)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- orders.order_id, NULL: the old job's output types change: order_id from int64 to double
- orders.customer_id, NULL: the old job's output types change: customer_id from int64 to double
- orders.shipping_cents, NULL: the old job's output types change: shipping_cents from int64 to double

## Not tested: no input can show it (1)

Also not part of the verdict.

- upper or lower case: df["status"].str.strip().str.lower(): non-English letters can't change a comparison with 'cancelled'

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'orders': 242}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- upper or lower case: df["coupon_code"].str.strip().str.upper() (no upper)
- upper or lower case: df["coupon_code"].str.strip().str.upper() (only English letters change)
- upper or lower case: df["coupon_code"].str.strip().str.upper() (DuckDB's letters)
- upper or lower case: df["status"].str.strip().str.lower() (no lower)
- trailing spaces: df["status"].str.strip() (no strip)
- trailing spaces: df["status"].str.strip() (only the start)
- trailing spaces: df["status"].str.strip() (only the end)
- trailing spaces: df["status"].str.strip() (only spaces at the start)
- trailing spaces: df["status"].str.strip() (only spaces at the end)
- trailing spaces: df["status"].str.strip() (only spaces)
- trailing spaces: df["status"].str.strip() (wide spaces kept)
- trailing spaces: df["coupon_code"].str.strip() (no strip)
- trailing spaces: df["coupon_code"].str.strip() (only the start)
- trailing spaces: df["coupon_code"].str.strip() (only the end)
- trailing spaces: df["coupon_code"].str.strip() (only spaces at the start)
- trailing spaces: df["coupon_code"].str.strip() (only spaces at the end)
- trailing spaces: df["coupon_code"].str.strip() (only spaces)
- trailing spaces: df["coupon_code"].str.strip() (wide spaces kept)
- time zone: df["ordered_at"].dt.tz_convert("America/New_York") (UTC)
- time zone: df["ordered_at"].dt.tz_convert("America/New_York") (Etc/GMT+5)
- time zone: df["ordered_at"].dt.tz_convert("America/New_York") (Etc/GMT+4)
- month end: local + MonthEnd(0) (a month end moves to the next month)
- empty values in a filter: df["status"].str.strip().str.lower() != "cancelled" (rows with an empty value are dropped)

## Attempts of the automatic conversion

### 1. model: mismatch

```sql
WITH filtered_orders AS (
    SELECT
        order_id,
        customer_id,
        ordered_at AT TIME ZONE 'America/New_York' AS local_time,
        coupon_code,
        shipping_cents
    FROM
        orders
    WHERE
        TRIM(LOWER(status)) != 'cancelled'
),
normalized_orders AS (
    SELECT
        order_id,
        customer_id,
        local_time::DATE AS order_date,
        (local_time::DATE + INTERVAL '1 month' - INTERVAL '1 day')::DATE AS billing_date,
        TRIM(UPPER(coupon_code)) AS coupon_code,
        shipping_cents
    FROM
        filtered_orders
)
SELECT
    order_id,
    customer_id,
    order_date,
    billing_date,
    coupon_code,
    shipping_cents
FROM
    normalized_orders
ORDER BY
    order_id;
```

- normal data: mismatch; rows 269 vs 269; 0 missing, 0 extra, 261 changed; first difference (changed) in billing_date: datetime.date(2026, 2, 28) vs datetime.date(2026, 3, 23); expected row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 2, 28), 'coupon_code': None, 'shipping_cents': 1800}, actual row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 3, 23), 'coupon_code': None, 'shipping_cents': 1800}
- edge data: mismatch; rows 452 vs 474; 2 missing, 24 extra, 437 changed; first difference (changed) in billing_date: datetime.date(2026, 5, 31) vs datetime.date(2026, 6, 12); expected row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 5, 31), 'coupon_code': 'VIP20', 'shipping_cents': 1200}, actual row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 6, 12), 'coupon_code': 'VIP20', 'shipping_cents': 1200}

### 2. model: mismatch

```sql
WITH filtered_orders AS (
    SELECT
        order_id,
        customer_id,
        ordered_at AT TIME ZONE 'America/New_York' AS local_time,
        coupon_code,
        shipping_cents
    FROM
        orders
    WHERE
        TRIM(LOWER(status)) != 'cancelled'
),
normalized_orders AS (
    SELECT
        order_id,
        customer_id,
        local_time::DATE AS order_date,
        (local_time::DATE + INTERVAL '1 month' - INTERVAL '1 day')::DATE AS billing_date,
        TRIM(UPPER(coupon_code)) AS coupon_code,
        shipping_cents
    FROM
        filtered_orders
)
SELECT
    order_id,
    customer_id,
    order_date,
    billing_date,
    coupon_code,
    shipping_cents
FROM
    normalized_orders
ORDER BY
    order_id;
```

- normal data: mismatch; rows 269 vs 269; 0 missing, 0 extra, 261 changed; first difference (changed) in billing_date: datetime.date(2026, 2, 28) vs datetime.date(2026, 3, 23); expected row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 2, 28), 'coupon_code': None, 'shipping_cents': 1800}, actual row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 3, 23), 'coupon_code': None, 'shipping_cents': 1800}
- edge data: mismatch; rows 452 vs 474; 2 missing, 24 extra, 437 changed; first difference (changed) in billing_date: datetime.date(2026, 5, 31) vs datetime.date(2026, 6, 12); expected row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 5, 31), 'coupon_code': 'VIP20', 'shipping_cents': 1200}, actual row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 6, 12), 'coupon_code': 'VIP20', 'shipping_cents': 1200}

### 3. model: mismatch

```sql
WITH filtered_orders AS (
    SELECT
        order_id,
        customer_id,
        ordered_at AT TIME ZONE 'America/New_York' AS local_time,
        coupon_code,
        shipping_cents
    FROM
        orders
    WHERE
        TRIM(LOWER(status)) != 'cancelled'
),
normalized_orders AS (
    SELECT
        order_id,
        customer_id,
        local_time::DATE AS order_date,
        (local_time::DATE + INTERVAL '1 month' - INTERVAL '1 day')::DATE AS billing_date,
        TRIM(UPPER(coupon_code)) AS coupon_code,
        shipping_cents
    FROM
        filtered_orders
)
SELECT
    order_id,
    customer_id,
    order_date,
    billing_date,
    coupon_code,
    shipping_cents
FROM
    normalized_orders
ORDER BY
    order_id;
```

- normal data: mismatch; rows 269 vs 269; 0 missing, 0 extra, 261 changed; first difference (changed) in billing_date: datetime.date(2026, 2, 28) vs datetime.date(2026, 3, 23); expected row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 2, 28), 'coupon_code': None, 'shipping_cents': 1800}, actual row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 3, 23), 'coupon_code': None, 'shipping_cents': 1800}
- edge data: mismatch; rows 452 vs 474; 2 missing, 24 extra, 437 changed; first difference (changed) in billing_date: datetime.date(2026, 5, 31) vs datetime.date(2026, 6, 12); expected row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 5, 31), 'coupon_code': 'VIP20', 'shipping_cents': 1200}, actual row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 6, 12), 'coupon_code': 'VIP20', 'shipping_cents': 1200}

### 4. model: mismatch

```sql
WITH filtered_orders AS (
    SELECT
        order_id,
        customer_id,
        ordered_at AT TIME ZONE 'America/New_York' AS local_time,
        coupon_code,
        shipping_cents
    FROM
        orders
    WHERE
        TRIM(LOWER(status)) != 'cancelled'
),
normalized_orders AS (
    SELECT
        order_id,
        customer_id,
        local_time::DATE AS order_date,
        (local_time::DATE + INTERVAL '1 month' - INTERVAL '1 day')::DATE AS billing_date,
        TRIM(UPPER(coupon_code)) AS coupon_code,
        shipping_cents
    FROM
        filtered_orders
)
SELECT
    order_id,
    customer_id,
    order_date,
    billing_date,
    coupon_code,
    shipping_cents
FROM
    normalized_orders
ORDER BY
    order_id;
```

- normal data: mismatch; rows 269 vs 269; 0 missing, 0 extra, 261 changed; first difference (changed) in billing_date: datetime.date(2026, 2, 28) vs datetime.date(2026, 3, 23); expected row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 2, 28), 'coupon_code': None, 'shipping_cents': 1800}, actual row {'order_id': 1, 'customer_id': 31, 'order_date': datetime.date(2026, 2, 24), 'billing_date': datetime.date(2026, 3, 23), 'coupon_code': None, 'shipping_cents': 1800}
- edge data: mismatch; rows 452 vs 474; 2 missing, 24 extra, 437 changed; first difference (changed) in billing_date: datetime.date(2026, 5, 31) vs datetime.date(2026, 6, 12); expected row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 5, 31), 'coupon_code': 'VIP20', 'shipping_cents': 1200}, actual row {'order_id': -3000000000, 'customer_id': 38, 'order_date': datetime.date(2026, 5, 13), 'billing_date': datetime.date(2026, 6, 12), 'coupon_code': 'VIP20', 'shipping_cents': 1200}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_orders.json`.
