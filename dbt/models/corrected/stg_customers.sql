-- Corrected: the country's letter ß became ẞ, which Postgres does not do.
-- Latest record per customer. As in Postgres, an empty updated_at counts as the latest.
SELECT DISTINCT ON (customer_id)
    customer_id,
    lower(rtrim(email, ' ')) AS email,
    rtrim(full_name, ' ') AS full_name,
    {{ postgres_upper("rtrim(country_code, ' ')") }} AS country_code,
    (signup_at AT TIME ZONE 'America/New_York')::date AS signup_date
FROM {{ ref('customers') }}
ORDER BY customer_id, updated_at DESC NULLS FIRST, load_id
