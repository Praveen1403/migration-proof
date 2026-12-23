-- One row per day that has an order.
SELECT DISTINCT
    order_date AS date_day,
    extract(year FROM order_date)::integer AS year,
    extract(month FROM order_date)::integer AS month,
    (date_trunc('month', order_date::timestamp) + interval '1 month - 1 day')::date AS month_end,
    order_date = (date_trunc('month', order_date::timestamp) + interval '1 month - 1 day')::date
        AS is_month_end
FROM stg_orders
ORDER BY date_day
