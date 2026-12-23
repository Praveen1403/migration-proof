-- One row per order line. Discount is whole-number division; tax rounds halves away from zero.
WITH sales AS (
    SELECT
        l.order_id,
        l.line_no,
        o.order_date AS date_day,
        c.customer_key,
        p.product_key,
        l.qty,
        l.qty * l.unit_price_cents AS gross_cents,
        l.qty * l.unit_price_cents * coalesce(cp.percent_off, 0) / 100 AS discount_cents,
        l.qty * p.unit_cost_cents AS cost_cents,
        s.shipping_cents
    FROM stg_order_lines l
    JOIN stg_orders o ON o.order_id = l.order_id
    LEFT JOIN dim_customer c ON c.customer_id = o.customer_id
    LEFT JOIN dim_product p ON p.sku = l.sku
    LEFT JOIN stg_coupons cp ON cp.coupon_code = o.coupon_code
    LEFT JOIN stg_order_charges s ON s.order_id = l.order_id AND s.line_no = l.line_no
)
SELECT
    *,
    gross_cents - discount_cents AS net_cents,
    round((gross_cents - discount_cents) * 0.125)::bigint AS tax_cents
FROM sales
ORDER BY order_id, line_no
