-- depends_on: {{ ref('stg_order_lines') }}
-- depends_on: {{ ref('stg_orders') }}
-- depends_on: {{ ref('dim_customer') }}
-- depends_on: {{ ref('dim_product') }}
-- depends_on: {{ ref('stg_coupons') }}
-- depends_on: {{ ref('stg_order_charges') }}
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
