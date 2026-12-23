-- depends_on: {{ ref('stg_order_lines') }}
-- depends_on: {{ ref('stg_orders') }}
WITH order_lines_with_shipping AS (
    SELECT 
        ol.order_id,
        ol.line_no,
        ol.sku,
        ol.qty,
        ol.unit_price_cents,
        o.shipping_cents
    FROM 
        stg_order_lines ol
    JOIN 
        stg_orders o ON ol.order_id = o.order_id
),
line_counts AS (
    SELECT 
        order_id,
        COUNT(*) AS line_count
    FROM 
        order_lines_with_shipping
    GROUP BY 
        order_id
)
SELECT 
    olws.order_id,
    olws.line_no,
    CAST(ROUND(olws.shipping_cents / lc.line_count, 0) AS BIGINT) AS shipping_cents
FROM 
    order_lines_with_shipping olws
JOIN 
    line_counts lc ON olws.order_id = lc.order_id
ORDER BY 
    olws.order_id, 
    olws.line_no
