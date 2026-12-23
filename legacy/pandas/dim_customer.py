"""Customers with their region. pandas matches an empty country to the empty lookup row."""


def run(inputs):
    df = inputs["stg_customers"].merge(inputs["countries"], on="country_code", how="left")
    df["region"] = df["region"].fillna("Unknown")
    df = df.sort_values("customer_id")
    df.insert(0, "customer_key", range(1, len(df) + 1))
    return df[["customer_key", "customer_id", "email", "full_name", "country_code", "region",
               "signup_date"]]
