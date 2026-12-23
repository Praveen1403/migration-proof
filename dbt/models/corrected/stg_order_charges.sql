-- Corrected: halves were rounded away from zero, not to the even number as numpy does.
-- Split each order's shipping evenly over its lines.
SELECT
    order_id,
    line_no,
    round_even(shipping_cents / count(*) OVER (PARTITION BY order_id), 0)::bigint AS shipping_cents
FROM {{ ref('stg_order_lines') }}
JOIN {{ ref('stg_orders') }} USING (order_id)
