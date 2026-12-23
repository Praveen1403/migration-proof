-- depends_on: {{ ref('order_lines') }}
WITH cleaned_order_lines AS (
    SELECT
        order_id,
        line_no,
        rtrim(upper(sku)) AS sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id
    FROM
        order_lines
)
SELECT
    order_id,
    line_no,
    sku,
    qty,
    unit_price_cents
FROM (
    SELECT
        order_id,
        line_no,
        sku,
        qty,
        unit_price_cents,
        updated_at,
        load_id,
        ROW_NUMBER() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC NULLS FIRST, load_id DESC) AS rn
    FROM
        cleaned_order_lines
) ranked
WHERE
    rn = 1
ORDER BY
    order_id,
    line_no
