-- Corrected: billing_date was a month after the order, not the month end; orders without a status were dropped; other blanks than spaces were kept.
-- Drop cancelled orders, and date each order in New York time.
SELECT
    order_id,
    customer_id,
    (ordered_at AT TIME ZONE 'America/New_York')::date AS order_date,
    last_day((ordered_at AT TIME ZONE 'America/New_York')::date) AS billing_date,
    {{ python_upper(python_strip('coupon_code')) }} AS coupon_code,
    shipping_cents
FROM {{ ref('orders') }}
-- IS DISTINCT FROM keeps orders with no status, as pandas does
WHERE lower({{ python_strip('status') }}) IS DISTINCT FROM 'cancelled'
