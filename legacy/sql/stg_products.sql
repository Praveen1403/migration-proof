-- One row per cleaned SKU, last load wins. Unit cost is whole-number division.
SELECT DISTINCT ON (upper(rtrim(sku)))
    upper(rtrim(sku)) AS sku,
    rtrim(product_name) AS product_name,
    category_code,
    pack_size,
    pack_cost_cents / pack_size AS unit_cost_cents
FROM products
ORDER BY upper(rtrim(sku)), load_id DESC
