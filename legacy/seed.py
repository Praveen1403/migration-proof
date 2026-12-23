"""Ordinary, clean data with a fixed seed. Edge-case rows are built later (Phase 3).

Money is in cents. Amounts are multiples that divide exactly, and times are far
from midnight, so that normal data does not trigger the edge cases by accident.
"""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

SEED_DIR = Path(__file__).resolve().parents[1] / "data" / "seed"
TS = pa.timestamp("us", tz="UTC")
INT, TEXT = pa.int64(), pa.string()


def build():
    rng = random.Random(20261222)
    when = lambda: datetime(2025, 1, 1, tzinfo=UTC) + timedelta(
        days=rng.randrange(700), hours=rng.randrange(12, 21), minutes=rng.randrange(60))

    # (None, ...) rows are the old system's fallback entries.
    countries = [("US", "Americas"), ("BR", "Americas"), ("GB", "Europe"),
                 ("DE", "Europe"), ("IN", "Asia"), (None, "Unassigned")]
    categories = [("HW", "Hardware", "Goods"), ("SW", "Software", "Digital"),
                  ("SV", "Services", "Digital"), (None, "Uncategorised", "Other")]
    coupons = [("SAVE5", 5, 1), ("SAVE10", 10, 2), ("VIP20", 20, 3), (None, 0, 4)]

    customers = []
    for i in range(1, 41):
        signup = when()
        customers.append((i, i, f"user{i}@example.com", f"Customer {i:02d}",
                          rng.choice(countries[:-1])[0], signup, signup + timedelta(days=30)))

    products, price = [], {}
    for i in range(1, 26):
        sku, pack = f"SKU-{i:03d}", rng.choice([1, 4, 6, 12])
        price[sku] = 800 * rng.randrange(2, 30)
        products.append((i, sku, f"Product {i:02d}", rng.choice(categories[:-1])[0],
                         pack, pack * price[sku] // 2))

    orders, lines, load_id = [], [], 0
    for order_id in range(1, 301):
        ordered = when()
        n = rng.randrange(1, 4)
        orders.append((order_id, rng.randrange(1, 41), ordered,
                       rng.choice(["shipped"] * 8 + ["paid", "cancelled"]),
                       rng.choice([None] * 7 + ["SAVE5", "SAVE10", "VIP20"]),
                       600 * rng.randrange(0, 4)))
        for line_no, sku in enumerate(rng.sample(sorted(price), n), 1):
            load_id += 1
            lines.append((load_id, order_id, line_no, sku, rng.randrange(1, 6), price[sku], ordered))

    return {
        "countries": (countries, [("country_code", TEXT), ("region", TEXT)]),
        "categories": (categories, [("category_code", TEXT), ("category_name", TEXT),
                                    ("department", TEXT)]),
        "coupons": (coupons, [("coupon_code", TEXT), ("percent_off", INT), ("load_id", INT)]),
        "customers": (customers, [("load_id", INT), ("customer_id", INT), ("email", TEXT),
                                  ("full_name", TEXT), ("country_code", TEXT),
                                  ("signup_at", TS), ("updated_at", TS)]),
        "products": (products, [("load_id", INT), ("sku", TEXT), ("product_name", TEXT),
                                ("category_code", TEXT), ("pack_size", INT),
                                ("pack_cost_cents", INT)]),
        "orders": (orders, [("order_id", INT), ("customer_id", INT), ("ordered_at", TS),
                            ("status", TEXT), ("coupon_code", TEXT), ("shipping_cents", INT)]),
        "order_lines": (lines, [("load_id", INT), ("order_id", INT), ("line_no", INT),
                                ("sku", TEXT), ("qty", INT), ("unit_price_cents", INT),
                                ("updated_at", TS)]),
    }


if __name__ == "__main__":
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    for name, (rows, fields) in build().items():
        columns = [pa.array([r[i] for r in rows], type=t) for i, (_, t) in enumerate(fields)]
        pq.write_table(pa.table(columns, schema=pa.schema(fields)), SEED_DIR / f"{name}.parquet")
        print(f"{name}: {len(rows)} rows")
