-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('categories') }}
WITH merged AS (
    SELECT 
        p.sku, 
        p.product_name, 
        p.category_code, 
        p.pack_size, 
        p.unit_cost_cents,
        c.category_name, 
        c.department
    FROM 
        stg_products p
    LEFT JOIN 
        categories c ON p.category_code = c.category_code
),
ranked AS (
    SELECT 
        *,
        ROW_NUMBER() OVER (ORDER BY sku) AS product_key,
        COUNT(sku) OVER (PARTITION BY category_code) AS category_size
    FROM 
        merged
)
SELECT 
    product_key, 
    sku, 
    product_name, 
    category_code, 
    category_name, 
    department, 
    category_size, 
    unit_cost_cents
FROM 
    ranked
WHERE 
    category_code IS NOT NULL
ORDER BY 
    sku
