-- Average discount per code. Rows with no code form their own group.
SELECT
    upper(rtrim(coupon_code)) AS coupon_code,
    (sum(percent_off)::bigint / count(*))::bigint AS percent_off,
    count(*) AS versions
FROM coupons
GROUP BY 1
ORDER BY 1
