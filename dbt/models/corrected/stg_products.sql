-- Corrected: rtrim also removed wide spaces, which merged SKUs that Postgres keeps apart; ß became ẞ; an empty load_id sorted last, not first.
-- One row per cleaned SKU, last load wins. // is whole-number division, as / is in Postgres.
WITH cleaned AS (
    SELECT *, {{ postgres_upper("rtrim(sku, ' ')") }} AS clean_sku
    FROM {{ ref('products') }}
)
SELECT DISTINCT ON (clean_sku)
    clean_sku AS sku,
    rtrim(product_name, ' ') AS product_name,
    category_code,
    pack_size,
    pack_cost_cents // pack_size AS unit_cost_cents
FROM cleaned
ORDER BY clean_sku, load_id DESC NULLS FIRST
