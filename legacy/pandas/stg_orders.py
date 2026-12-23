"""Drop cancelled orders, and date each order in New York time."""

from pandas.tseries.offsets import MonthEnd


def run(inputs):
    df = inputs["orders"]
    df = df[df["status"].str.strip().str.lower() != "cancelled"].copy()
    local = df["ordered_at"].dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    df["order_date"] = local.dt.date
    # MonthEnd(0) keeps a date that is already a month end
    df["billing_date"] = (local + MonthEnd(0)).dt.date
    df["coupon_code"] = df["coupon_code"].str.strip().str.upper()
    columns = ["order_id", "customer_id", "order_date", "billing_date", "coupon_code",
               "shipping_cents"]
    return df[columns].sort_values("order_id")
