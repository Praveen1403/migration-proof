-- Corrected: rtrim also removed wide spaces, which merged codes that Postgres keeps apart; ß became ẞ.
-- Average discount per code. Rows with no code form their own group.
SELECT
    {{ postgres_upper("rtrim(c.coupon_code, ' ')") }} AS coupon_code,
    sum(percent_off)::bigint // count(*) AS percent_off,
    count(*) AS versions
FROM {{ ref('coupons') }} c
GROUP BY 1
