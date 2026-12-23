"""Split each order's shipping evenly over its lines. numpy rounds halves to even."""


def run(inputs):
    df = inputs["stg_order_lines"].merge(
        inputs["stg_orders"][["order_id", "shipping_cents"]], on="order_id")
    lines = df.groupby("order_id")["line_no"].transform("size")
    df["shipping_cents"] = (df["shipping_cents"] / lines).round().astype("int64")
    return df[["order_id", "line_no", "shipping_cents"]].sort_values(["order_id", "line_no"])
