-- depends_on: {{ ref('coupons') }}
SELECT
    upper(rtrim(coupon_code)) AS coupon_code,
    (sum(percent_off) // count(*))::bigint AS percent_off,
    count(*) AS versions
FROM coupons
GROUP BY upper(rtrim(coupon_code))
ORDER BY upper(rtrim(coupon_code))
