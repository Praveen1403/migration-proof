-- Corrected: products with no category were dropped.
-- pandas matches an empty category to the empty lookup row, but gives such products no count.
SELECT
    row_number() OVER (ORDER BY sku) AS product_key,
    sku,
    product_name,
    p.category_code,
    category_name,
    department,
    CASE WHEN p.category_code IS NOT NULL
        THEN count(*) OVER (PARTITION BY p.category_code) END AS category_size,
    unit_cost_cents
FROM {{ ref('stg_products') }} p
LEFT JOIN {{ ref('categories') }} c ON p.category_code IS NOT DISTINCT FROM c.category_code
