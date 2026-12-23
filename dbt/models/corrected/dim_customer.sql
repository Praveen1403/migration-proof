-- Corrected: customers with no country got 'Unknown', not the region of the empty lookup row.
-- pandas matches an empty country to the empty lookup row, so the join does too.
SELECT
    row_number() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    c.country_code,
    coalesce(region, 'Unknown') AS region,
    signup_date
FROM {{ ref('stg_customers') }} c
LEFT JOIN {{ ref('countries') }} n ON c.country_code IS NOT DISTINCT FROM n.country_code
