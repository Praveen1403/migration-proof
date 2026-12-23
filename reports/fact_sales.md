# fact_sales: automatic mismatch, corrected match

- Old job: `legacy/sql/fact_sales`
- Automatic conversion: `dbt/models/automatic/fact_sales.sql`, by **model**, 4 attempts (3 model calls)
- Corrected version: `dbt/models/corrected/fact_sales.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: the discount was rounded, not cut off, and divided as a double, which loses the last digits of very large amounts.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 971 vs 971; 0 missing, 0 extra, 54 changed; first difference (changed) in discount_cents: 5999999999999999 vs 6000000000000000; expected row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 5999999999999999, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999998, 'tax_cents': 3000000000000000}, actual row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 6000000000000000, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999997, 'tax_cents': 3000000000000000}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: match; rows 971 vs 971; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (2)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- stg_order_lines.qty, 9999999999999999: the old job fails: NumericValueOutOfRange: bigint out of range
- stg_coupons.percent_off, 9999999999999999: the old job fails: NumericValueOutOfRange: bigint out of range

## Not tested: no input can show it (1)

Also not part of the verdict.

- empty values in a join: "s"."order_id" = "l"."order_id": another inner join already drops rows with an empty order_id

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'stg_order_lines': 423, 'stg_orders': 404, 'dim_customer': 412, 'dim_product': 417, 'stg_coupons': 413, 'stg_order_charges': 421}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- empty values in a join: LEFT JOIN "dim_customer" AS "c" ON "c"."customer_id" = "o"."customer_id" (rows with no partner are dropped)
- empty values in a join: LEFT JOIN "dim_product" AS "p" ON "p"."sku" = "l"."sku" (rows with no partner are dropped)
- empty values in a join: LEFT JOIN "stg_coupons" AS "cp" ON "cp"."coupon_code" = "o"."coupon_code" (rows with no partner are dropped)
- empty values in a join: LEFT JOIN "stg_order_charges" AS "s" ON "s"."order_id" = "l"."order_id" AND "s"."line_no" = "l"."line_no" (rows with no partner are dropped)
- empty values in a join: "o"."order_id" = "l"."order_id" (empty equals empty)
- empty values in a join: "c"."customer_id" = "o"."customer_id" (empty equals empty)
- empty values in a join: "p"."sku" = "l"."sku" (empty equals empty)
- empty values in a join: "cp"."coupon_code" = "o"."coupon_code" (empty equals empty)
- empty values in a join: "s"."line_no" = "l"."line_no" (empty equals empty)
- rounding of halves: ROUND(("sales"."gross_cents" - "sales"."discount_cents") * 0.125) (to even)
- rounding of halves: ROUND(("sales"."gross_cents" - "sales"."discount_cents") * 0.125) (halves go up, also below zero)
- whole-number division: "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0) / 100 (rounded, not cut off)
- whole-number division: "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0) / 100 (rounded down, not toward zero)
- whole-number division: "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0) / 100 (through floating point)
- empty values in a join: COALESCE("cp"."percent_off", 0) (no fallback value)

## Attempts of the automatic conversion

### 1. sqlglot: mismatch

```sql
/* One row per order line. Discount is whole-number division; tax rounds halves away from zero. */
WITH "sales" AS (
  SELECT
    "l"."order_id" AS "order_id",
    "l"."line_no" AS "line_no",
    "o"."order_date" AS "date_day",
    "c"."customer_key" AS "customer_key",
    "p"."product_key" AS "product_key",
    "l"."qty" AS "qty",
    "l"."qty" * "l"."unit_price_cents" AS "gross_cents",
    CAST(TRUNC((
      "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0)
    ) / 100) AS BIGINT) AS "discount_cents",
    "l"."qty" * "p"."unit_cost_cents" AS "cost_cents",
    "s"."shipping_cents" AS "shipping_cents"
  FROM "stg_order_lines" AS "l"
  JOIN "stg_orders" AS "o"
    ON "o"."order_id" = "l"."order_id"
  LEFT JOIN "dim_customer" AS "c"
    ON "c"."customer_id" = "o"."customer_id"
  LEFT JOIN "dim_product" AS "p"
    ON "p"."sku" = "l"."sku"
  LEFT JOIN "stg_coupons" AS "cp"
    ON "cp"."coupon_code" = "o"."coupon_code"
  LEFT JOIN "stg_order_charges" AS "s"
    ON "s"."order_id" = "l"."order_id" AND "s"."line_no" = "l"."line_no"
)
SELECT
  "sales"."order_id" AS "order_id",
  "sales"."line_no" AS "line_no",
  "sales"."date_day" AS "date_day",
  "sales"."customer_key" AS "customer_key",
  "sales"."product_key" AS "product_key",
  "sales"."qty" AS "qty",
  "sales"."gross_cents" AS "gross_cents",
  "sales"."discount_cents" AS "discount_cents",
  "sales"."cost_cents" AS "cost_cents",
  "sales"."shipping_cents" AS "shipping_cents",
  "sales"."gross_cents" - "sales"."discount_cents" AS "net_cents",
  CAST(ROUND((
    "sales"."gross_cents" - "sales"."discount_cents"
  ) * 0.125) AS BIGINT) AS "tax_cents"
FROM "sales" AS "sales"
ORDER BY
  "sales"."order_id",
  "sales"."line_no"
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 971 vs 971; 0 missing, 0 extra, 23 changed; first difference (changed) in discount_cents: 5999999999999999 vs 6000000000000000; expected row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 5999999999999999, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999998, 'tax_cents': 3000000000000000}, actual row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 6000000000000000, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999997, 'tax_cents': 3000000000000000}

### 2. model: mismatch

```sql
/* One row per order line. Discount is whole-number division; tax rounds halves away from zero. */
WITH "sales" AS (
  SELECT
    "l"."order_id" AS "order_id",
    "l"."line_no" AS "line_no",
    "o"."order_date" AS "date_day",
    "c"."customer_key" AS "customer_key",
    "p"."product_key" AS "product_key",
    "l"."qty" AS "qty",
    "l"."qty" * "l"."unit_price_cents" AS "gross_cents",
    CAST((
      "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0)
    ) / 100 AS BIGINT) AS "discount_cents",
    "l"."qty" * "p"."unit_cost_cents" AS "cost_cents",
    "s"."shipping_cents" AS "shipping_cents"
  FROM "stg_order_lines" AS "l"
  JOIN "stg_orders" AS "o"
    ON "o"."order_id" = "l"."order_id"
  LEFT JOIN "dim_customer" AS "c"
    ON "c"."customer_id" = "o"."customer_id"
  LEFT JOIN "dim_product" AS "p"
    ON "p"."sku" = "l"."sku"
  LEFT JOIN "stg_coupons" AS "cp"
    ON "cp"."coupon_code" = "o"."coupon_code"
  LEFT JOIN "stg_order_charges" AS "s"
    ON "s"."order_id" = "l"."order_id" AND "s"."line_no" = "l"."line_no"
)
SELECT
  "sales"."order_id" AS "order_id",
  "sales"."line_no" AS "line_no",
  "sales"."date_day" AS "date_day",
  "sales"."customer_key" AS "customer_key",
  "sales"."product_key" AS "product_key",
  "sales"."qty" AS "qty",
  "sales"."gross_cents" AS "gross_cents",
  "sales"."discount_cents" AS "discount_cents",
  "sales"."cost_cents" AS "cost_cents",
  "sales"."shipping_cents" AS "shipping_cents",
  "sales"."gross_cents" - "sales"."discount_cents" AS "net_cents",
  CAST(ROUND((
    "sales"."gross_cents" - "sales"."discount_cents"
  ) * 0.125) AS BIGINT) AS "tax_cents"
FROM "sales" AS "sales"
ORDER BY
  "sales"."order_id",
  "sales"."line_no"
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 971 vs 971; 0 missing, 0 extra, 54 changed; first difference (changed) in discount_cents: 5999999999999999 vs 6000000000000000; expected row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 5999999999999999, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999998, 'tax_cents': 3000000000000000}, actual row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 6000000000000000, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999997, 'tax_cents': 3000000000000000}

### 3. model: mismatch

```sql
/* One row per order line. Discount is whole-number division; tax rounds halves away from zero. */
WITH "sales" AS (
  SELECT
    "l"."order_id" AS "order_id",
    "l"."line_no" AS "line_no",
    "o"."order_date" AS "date_day",
    "c"."customer_key" AS "customer_key",
    "p"."product_key" AS "product_key",
    "l"."qty" AS "qty",
    "l"."qty" * "l"."unit_price_cents" AS "gross_cents",
    CAST((
      "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0)
    ) / 100 AS BIGINT) AS "discount_cents",
    "l"."qty" * "p"."unit_cost_cents" AS "cost_cents",
    "s"."shipping_cents" AS "shipping_cents"
  FROM "stg_order_lines" AS "l"
  JOIN "stg_orders" AS "o"
    ON "o"."order_id" = "l"."order_id"
  LEFT JOIN "dim_customer" AS "c"
    ON "c"."customer_id" = "o"."customer_id"
  LEFT JOIN "dim_product" AS "p"
    ON "p"."sku" = "l"."sku"
  LEFT JOIN "stg_coupons" AS "cp"
    ON "cp"."coupon_code" = "o"."coupon_code"
  LEFT JOIN "stg_order_charges" AS "s"
    ON "s"."order_id" = "l"."order_id" AND "s"."line_no" = "l"."line_no"
)
SELECT
  "sales"."order_id" AS "order_id",
  "sales"."line_no" AS "line_no",
  "sales"."date_day" AS "date_day",
  "sales"."customer_key" AS "customer_key",
  "sales"."product_key" AS "product_key",
  "sales"."qty" AS "qty",
  "sales"."gross_cents" AS "gross_cents",
  "sales"."discount_cents" AS "discount_cents",
  "sales"."cost_cents" AS "cost_cents",
  "sales"."shipping_cents" AS "shipping_cents",
  "sales"."gross_cents" - "sales"."discount_cents" AS "net_cents",
  CAST(ROUND((
    "sales"."gross_cents" - "sales"."discount_cents"
  ) * 0.125, 0) AS BIGINT) AS "tax_cents"
FROM "sales" AS "sales"
ORDER BY
  "sales"."order_id",
  "sales"."line_no"
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 971 vs 971; 0 missing, 0 extra, 54 changed; first difference (changed) in discount_cents: 5999999999999999 vs 6000000000000000; expected row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 5999999999999999, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999998, 'tax_cents': 3000000000000000}, actual row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 6000000000000000, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999997, 'tax_cents': 3000000000000000}

### 4. model: mismatch

```sql
/* One row per order line. Discount is whole-number division; tax rounds halves away from zero. */
WITH "sales" AS (
  SELECT
    "l"."order_id" AS "order_id",
    "l"."line_no" AS "line_no",
    "o"."order_date" AS "date_day",
    "c"."customer_key" AS "customer_key",
    "p"."product_key" AS "product_key",
    "l"."qty" AS "qty",
    "l"."qty" * "l"."unit_price_cents" AS "gross_cents",
    CAST((
      "l"."qty" * "l"."unit_price_cents" * COALESCE("cp"."percent_off", 0)
    ) / 100 AS BIGINT) AS "discount_cents",
    "l"."qty" * "p"."unit_cost_cents" AS "cost_cents",
    "s"."shipping_cents" AS "shipping_cents"
  FROM "stg_order_lines" AS "l"
  JOIN "stg_orders" AS "o"
    ON "o"."order_id" = "l"."order_id"
  LEFT JOIN "dim_customer" AS "c"
    ON "c"."customer_id" = "o"."customer_id"
  LEFT JOIN "dim_product" AS "p"
    ON "p"."sku" = "l"."sku"
  LEFT JOIN "stg_coupons" AS "cp"
    ON "cp"."coupon_code" = "o"."coupon_code"
  LEFT JOIN "stg_order_charges" AS "s"
    ON "s"."order_id" = "l"."order_id" AND "s"."line_no" = "l"."line_no"
)
SELECT
  "sales"."order_id" AS "order_id",
  "sales"."line_no" AS "line_no",
  "sales"."date_day" AS "date_day",
  "sales"."customer_key" AS "customer_key",
  "sales"."product_key" AS "product_key",
  "sales"."qty" AS "qty",
  "sales"."gross_cents" AS "gross_cents",
  "sales"."discount_cents" AS "discount_cents",
  "sales"."cost_cents" AS "cost_cents",
  "sales"."shipping_cents" AS "shipping_cents",
  "sales"."gross_cents" - "sales"."discount_cents" AS "net_cents",
  CAST(ROUND((
    "sales"."gross_cents" - "sales"."discount_cents"
  ) * 0.125) AS BIGINT) AS "tax_cents"
FROM "sales" AS "sales"
ORDER BY
  "sales"."order_id",
  "sales"."line_no"
```

- normal data: match; rows 544 vs 544; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 971 vs 971; 0 missing, 0 extra, 54 changed; first difference (changed) in discount_cents: 5999999999999999 vs 6000000000000000; expected row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 5999999999999999, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999998, 'tax_cents': 3000000000000000}, actual row {'order_id': 631, 'line_no': 631, 'date_day': datetime.date(2026, 5, 13), 'customer_key': 632, 'product_key': 635, 'qty': 3, 'gross_cents': 29999999999999997, 'discount_cents': 6000000000000000, 'cost_cents': 20400, 'shipping_cents': 1200, 'net_cents': 23999999999999997, 'tax_cents': 3000000000000000}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/fact_sales.json`.
