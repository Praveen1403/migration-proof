-- Corrected: a line with no updated_at counted as the newest, not the oldest; other blanks than spaces were kept.
-- One row per order line: the newest record wins, then the last load.
SELECT
    order_id,
    line_no,
    {{ python_upper(python_rstrip('sku')) }} AS sku,
    qty,
    unit_price_cents
FROM {{ ref('order_lines') }}
QUALIFY row_number() OVER (
    PARTITION BY order_id, line_no
    ORDER BY updated_at DESC NULLS LAST, load_id DESC NULLS LAST
) = 1
