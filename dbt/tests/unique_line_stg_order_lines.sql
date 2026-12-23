-- one row per order line
SELECT order_id, line_no FROM {{ ref('stg_order_lines') }}
GROUP BY order_id, line_no
HAVING count(*) > 1 OR order_id IS NULL OR line_no IS NULL
