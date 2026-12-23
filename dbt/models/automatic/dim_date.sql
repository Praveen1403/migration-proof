-- depends_on: {{ ref('stg_orders') }}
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
