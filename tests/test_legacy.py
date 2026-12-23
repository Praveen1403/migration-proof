"""Pins down what each old job does on a few hand-made edge rows, so the edge table stays true."""

from datetime import UTC, date, datetime

import pyarrow as pa
import pyarrow.parquet as pq

from legacy.run import JOBS, SEED_DIR, run_job


def run(name, conn, **rows):
    """Run one job on the given rows; column types come from the seed or saved tables."""
    inputs = {}
    for table in JOBS[name][1]:
        path = SEED_DIR / f"{table}.parquet"
        if not path.exists():
            path = SEED_DIR.parent / "expected" / f"{table}.parquet"
        inputs[table] = pa.Table.from_pylist(rows[table], schema=pq.read_schema(path))
    return run_job(name, inputs, conn).to_pylist()


def ts(*parts):
    return datetime(*parts, tzinfo=UTC)


def customer(load_id, updated_at, email="A@X.com  "):
    return dict(load_id=load_id, customer_id=1, email=email, full_name="Ann ", country_code="gb ",
                signup_at=ts(2026, 3, 1, 2), updated_at=updated_at)


def test_customers_empty_sorts_first_and_time_zone(conn):
    [row] = run("stg_customers", conn, customers=[
        customer(1, ts(2026, 5, 1)), customer(2, None, "New@X.com ")])
    assert (row["email"], row["country_code"]) == ("new@x.com", "GB")
    assert row["signup_date"] == date(2026, 2, 28)


def test_products_integer_division_and_messy_sku(conn):
    base = dict(product_name="P", category_code=None, pack_size=4)
    [row] = run("stg_products", conn, products=[
        dict(base, load_id=1, sku="sku-1 ", pack_cost_cents=100),
        dict(base, load_id=2, sku="SKU-1", pack_cost_cents=7)])
    assert (row["sku"], row["unit_cost_cents"]) == ("SKU-1", 1)


def test_orders_time_zone_month_end_and_case(conn):
    base = dict(customer_id=1, coupon_code=" save5 ", shipping_cents=0)
    [row] = run("stg_orders", conn, orders=[
        dict(base, order_id=1, ordered_at=ts(2026, 3, 1, 3), status="paid"),
        dict(base, order_id=2, ordered_at=ts(2026, 3, 1, 3), status=" Cancelled ")])
    assert (row["order_date"], row["billing_date"]) == (date(2026, 2, 28), date(2026, 2, 28))
    assert row["coupon_code"] == "SAVE5"


def test_order_lines_duplicate_and_empty_sorts_oldest(conn):
    base = dict(order_id=1, line_no=1, unit_price_cents=1)
    [row] = run("stg_order_lines", conn, order_lines=[
        dict(base, load_id=1, sku="a ", qty=2, updated_at=ts(2026, 1, 1)),
        dict(base, load_id=2, sku="a", qty=9, updated_at=None)])
    assert (row["sku"], row["qty"]) == ("A", 2)


def test_coupons_empty_group_and_integer_division(conn):
    rows = run("stg_coupons", conn, coupons=[
        dict(coupon_code=c, percent_off=p, load_id=i)
        for i, (c, p) in enumerate([("a", 5), ("A ", 10), (None, 1)])])
    assert [(r["coupon_code"], r["percent_off"]) for r in rows] == [("A", 7), (None, 1)]


def test_dimensions_match_empty_keys(conn):
    [c] = run("dim_customer", conn,
              stg_customers=[dict(customer_id=1, email="a", full_name="a", country_code=None,
                                  signup_date=date(2026, 1, 1))],
              countries=[dict(country_code=None, region="Unassigned")])
    assert c["region"] == "Unassigned"
    [p] = run("dim_product", conn,
              stg_products=[dict(sku="A", product_name="a", category_code=None, pack_size=1,
                                 unit_cost_cents=1)],
              categories=[dict(category_code=None, category_name="None", department="Other")])
    assert (p["category_name"], p["category_size"]) == ("None", None)


def test_date_month_end(conn):
    order = dict(customer_id=1, billing_date=date(2028, 2, 29), coupon_code=None, shipping_cents=0)
    [row] = run("dim_date", conn,
                stg_orders=[dict(order, order_id=1, order_date=date(2028, 2, 29))])
    assert row["month_end"] == date(2028, 2, 29) and row["is_month_end"]


def test_charges_round_half_to_even(conn):
    rows = run("stg_order_charges", conn,
               stg_order_lines=[dict(order_id=o, line_no=n, sku="A", qty=1, unit_price_cents=1)
                                for o in (1, 2) for n in (1, 2)],
               stg_orders=[dict(order_id=o, customer_id=1, order_date=date(2026, 1, 1),
                                billing_date=date(2026, 1, 31), coupon_code=None,
                                shipping_cents=s) for o, s in ((1, 5), (2, 7))])
    assert [r["shipping_cents"] for r in rows] == [2, 2, 4, 4]


def test_fact_rounding_division_and_empty_join(conn):
    [row] = run("fact_sales", conn,
                stg_order_lines=[dict(order_id=1, line_no=1, sku="A", qty=1, unit_price_cents=105)],
                stg_orders=[dict(order_id=1, customer_id=1, order_date=date(2026, 1, 1),
                                 billing_date=date(2026, 1, 31), coupon_code=None,
                                 shipping_cents=0)],
                dim_customer=[], dim_product=[], stg_order_charges=[],
                # an empty code must not match the empty coupon row
                stg_coupons=[dict(coupon_code=None, percent_off=50, versions=1)])
    assert (row["discount_cents"], row["customer_key"]) == (0, None)
    assert row["tax_cents"] == 13  # 105 * 0.125 = 13.125
    [half] = run("fact_sales", conn,
                 stg_order_lines=[dict(order_id=1, line_no=1, sku="A", qty=1, unit_price_cents=20)],
                 stg_orders=[dict(order_id=1, customer_id=1, order_date=date(2026, 1, 1),
                                  billing_date=date(2026, 1, 31), coupon_code="X",
                                  shipping_cents=0)],
                 dim_customer=[], dim_product=[], stg_order_charges=[],
                 stg_coupons=[dict(coupon_code="X", percent_off=4, versions=1)])
    assert (half["discount_cents"], half["tax_cents"]) == (0, 3)  # 0.8 -> 0, 2.5 -> 3
