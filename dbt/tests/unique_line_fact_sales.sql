-- one row per order line
SELECT order_id, line_no FROM {{ ref('fact_sales') }}
GROUP BY order_id, line_no
HAVING count(*) > 1 OR order_id IS NULL OR line_no IS NULL
