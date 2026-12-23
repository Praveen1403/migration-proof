-- depends_on: {{ ref('customers') }}
/* Latest record per customer. In Postgres, DESC puts an empty updated_at first. */
SELECT DISTINCT ON (customer_id)
  customer_id,
  lower(rtrim(email, ' ')) AS email,
  rtrim(full_name, ' ') AS full_name,
  upper(rtrim(country_code, ' ')) AS country_code,
  CAST((signup_at AT TIME ZONE 'America/New_York') AS DATE) AS signup_date
FROM customers
ORDER BY
  customer_id,
  updated_at DESC NULLS FIRST,
  load_id
