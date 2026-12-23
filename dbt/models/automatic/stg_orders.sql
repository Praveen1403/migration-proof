-- depends_on: {{ ref('orders') }}
WITH filtered_orders AS (
    SELECT
        order_id,
        customer_id,
        ordered_at AT TIME ZONE 'America/New_York' AS local_time,
        coupon_code,
        shipping_cents
    FROM
        orders
    WHERE
        TRIM(LOWER(status)) != 'cancelled'
),
normalized_orders AS (
    SELECT
        order_id,
        customer_id,
        local_time::DATE AS order_date,
        (local_time::DATE + INTERVAL '1 month' - INTERVAL '1 day')::DATE AS billing_date,
        TRIM(UPPER(coupon_code)) AS coupon_code,
        shipping_cents
    FROM
        filtered_orders
)
SELECT
    order_id,
    customer_id,
    order_date,
    billing_date,
    coupon_code,
    shipping_cents
FROM
    normalized_orders
ORDER BY
    order_id
