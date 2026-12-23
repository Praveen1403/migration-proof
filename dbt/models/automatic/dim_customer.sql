-- depends_on: {{ ref('stg_customers') }}
-- depends_on: {{ ref('countries') }}
WITH merged AS (
    SELECT 
        c.customer_id,
        c.email,
        c.full_name,
        c.country_code,
        c.signup_date,
        COALESCE(co.region, 'Unknown') AS region
    FROM 
        stg_customers c
    LEFT JOIN 
        countries co ON c.country_code = co.country_code
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    country_code,
    region,
    signup_date
FROM 
    merged
ORDER BY 
    customer_id
