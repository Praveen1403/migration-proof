"""Products with their category. An empty category matches the lookup, but is not a group."""


def run(inputs):
    df = inputs["stg_products"].merge(inputs["categories"], on="category_code", how="left")
    # groupby drops empty keys, so those rows get no count
    df["category_size"] = df.groupby("category_code")["sku"].transform("size").astype("Int64")
    df = df.sort_values("sku")
    df.insert(0, "product_key", range(1, len(df) + 1))
    return df[["product_key", "sku", "product_name", "category_code", "category_name",
               "department", "category_size", "unit_cost_cents"]]
