-- depends_on: {{ ref('products') }}
/* One row per cleaned SKU, last load wins. Unit cost is whole-number division. */
SELECT DISTINCT ON (UPPER(RTRIM("products"."sku")))
  UPPER(RTRIM("products"."sku")) AS "sku",
  RTRIM("products"."product_name") AS "product_name",
  "products"."category_code" AS "category_code",
  "products"."pack_size" AS "pack_size",
  CAST("products"."pack_cost_cents" // "products"."pack_size" AS BIGINT) AS "unit_cost_cents"
FROM "products" AS "products"
ORDER BY
  UPPER(RTRIM("products"."sku")),
  "products"."load_id" DESC
