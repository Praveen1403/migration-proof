"""One row per order line: the newest record wins, an empty updated_at counts as oldest."""


def run(inputs):
    df = inputs["order_lines"].copy()
    df["sku"] = df["sku"].str.rstrip().str.upper()
    df = df.sort_values(["order_id", "line_no", "updated_at", "load_id"], na_position="first")
    df = df.drop_duplicates(["order_id", "line_no"], keep="last")
    return df[["order_id", "line_no", "sku", "qty", "unit_price_cents"]]
