"""Each edge case: the real old job against two DuckDB versions of it, on seed plus edge rows.

The careful version must match. The naive one, a mistake a real migration makes, must not.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from versions import RIGHT, swap

from legacy.run import EXPECTED_DIR, JOBS, SEED_DIR, run_job
from proof.compare import compare

def between(job, start, end):
    """The part of a final model from `start` to just before `end`."""
    return start + RIGHT[job].split(start, 1)[1].split(end, 1)[0]


COUPON = between("stg_orders", "translate(", " AS coupon_code")
STATUS = between("stg_orders", "lower(", " IS DISTINCT")
DAY = "(ordered_at AT TIME ZONE 'America/New_York')::date"


def ts(*parts):
    return datetime(*parts, tzinfo=UTC)


def order(**changes):
    return {"orders": [dict(order_id=9001, customer_id=1, ordered_at=ts(2026, 3, 10, 15),
                            status="paid", coupon_code=None, shipping_cents=0) | changes]}


def line(**changes):
    return dict(load_id=90001, order_id=9001, line_no=1, sku="A", qty=1, unit_price_cents=1,
                updated_at=ts(2026, 1, 1)) | changes


ODD_PACK = {"products": [dict(load_id=9001, sku="ZZ", product_name="Z", category_code=None,
                              pack_size=4, pack_cost_cents=7)]}
NO_CATEGORY = dict(product_name="Z", category_code=None, pack_size=1, unit_cost_cents=1)

# id: job, key, edge rows, naive SQL, first difference (kind, column, old, new)
CASES = {
    "whole-number division, cast back": (
        "stg_products", ["sku"], ODD_PACK,
        swap("stg_products", "pack_cost_cents // pack_size", "(pack_cost_cents / pack_size)::bigint"),
        ("changed", "unit_cost_cents", 1, 2)),
    "whole-number division, left as is": (
        "stg_products", ["sku"], ODD_PACK,
        swap("stg_products", "pack_cost_cents // pack_size", "pack_cost_cents / pack_size"),
        ("changed", "unit_cost_cents", 1, 1.75)),
    "rounding of halves": (
        "stg_order_charges", ["order_id", "line_no"],
        {"stg_order_lines": [dict(order_id=9001, line_no=n, sku="A", qty=1, unit_price_cents=1)
                             for n in (1, 2)],
         "stg_orders": [dict(order_id=9001, customer_id=1, order_date=date(2026, 1, 1),
                             billing_date=date(2026, 1, 31), coupon_code=None,
                             shipping_cents=5)]},
        swap("stg_order_charges", "round_even(", "round("),
        ("changed", "shipping_cents", 2, 3)),
    "empty values in a join": (
        "dim_customer", ["customer_id"],
        {"stg_customers": [dict(customer_id=9001, email="a", full_name="a", country_code=None,
                                signup_date=date(2026, 1, 1))]},
        swap("dim_customer", "IS NOT DISTINCT FROM", "="),
        ("changed", "region", "Unassigned", "Unknown")),
    "empty values in a group": (
        "dim_product", ["sku"],
        {"stg_products": [NO_CATEGORY | {"sku": "ZZ1"}, NO_CATEGORY | {"sku": "ZZ2"}]},
        swap("dim_product", "WHEN p.category_code IS NOT NULL", "WHEN true"),
        ("changed", "category_size", None, 2)),
    "empty sort order": (  # the naive version is the Postgres text, unchanged
        "stg_customers", ["customer_id"],
        {"customers": [dict(load_id=9000 + n, customer_id=9001, email=e, full_name="A",
                            country_code="GB", signup_at=ts(2026, 1, 1), updated_at=u)
                       for n, (e, u) in enumerate([("old@x", ts(2026, 5, 1)), ("empty@x", None)])]},
        swap("stg_customers", " NULLS FIRST", ""),
        ("changed", "email", "empty@x", "old@x")),
    "time zone": (
        "stg_orders", ["order_id"], order(ordered_at=ts(2026, 3, 1, 3)),
        swap("stg_orders", DAY, "ordered_at::date"),
        ("changed", "order_date", date(2026, 2, 28), date(2026, 3, 1))),
    "month end": (  # MonthEnd(1) instead of MonthEnd(0): a month end jumps to the next one
        "stg_orders", ["order_id"], order(ordered_at=ts(2026, 2, 28, 15)),
        swap("stg_orders", f"last_day({DAY})", f"last_day({DAY} + 1)"),
        ("changed", "billing_date", date(2026, 3, 31), date(2026, 4, 30))),
    "trailing spaces": (
        "stg_orders", ["order_id"], order(coupon_code="SAVE5 "),
        swap("stg_orders", COUPON, "upper(coupon_code)"),
        ("changed", "coupon_code", "SAVE5", "SAVE5 ")),
    "upper or lower case": (
        "stg_orders", ["order_id"], order(coupon_code="save5"),
        swap("stg_orders", COUPON, "trim(coupon_code)"),
        ("changed", "coupon_code", "SAVE5", "save5")),
    "messy text in a filter": (
        "stg_orders", ["order_id"], order(status=" Cancelled"),
        swap("stg_orders", STATUS, "status"),
        ("extra", None, None, None)),
    "duplicate keys": (
        "stg_order_lines", ["order_id", "line_no"],
        {"order_lines": [line(), line(load_id=90002, qty=9, updated_at=ts(2026, 1, 2))]},
        RIGHT["stg_order_lines"].split("QUALIFY")[0],
        ("extra", None, None, None)),
}


@pytest.mark.parametrize("case", CASES)
def test_naive_migration_is_caught(case, conn):
    job, key, edge_rows, naive, first = CASES[case]
    inputs = {}
    for name in JOBS[job][1]:
        path = SEED_DIR / f"{name}.parquet"
        table = pq.read_table(path if path.exists() else EXPECTED_DIR / f"{name}.parquet")
        extra = pa.Table.from_pylist(edge_rows.get(name, []), schema=table.schema)
        inputs[name] = pa.concat_tables([table, extra])
    old = run_job(job, inputs, conn)
    with duckdb.connect(config={"autoinstall_known_extensions": "false", "TimeZone": "UTC"}) as db:
        for name, table in inputs.items():
            db.register(name, table)
        good, bad = db.sql(RIGHT[job]).to_arrow_table(), db.sql(naive).to_arrow_table()

    for k in (key, None):
        assert str(compare(old, good, key=k)).startswith("match; ")
        assert compare(old, bad, key=k).verdict == "mismatch"
    result = compare(old, bad, key=key)
    print(f"\n{case}: {result}")
    d = result.first_difference
    assert (d["kind"], d["column"], d["expected"], d["actual"]) == first


def test_decimal_from_round_is_a_type_difference():
    """DuckDB's round() and sum() return decimals where the old job has whole numbers."""
    old = pq.read_table(EXPECTED_DIR / "fact_sales.parquet")
    i = old.column_names.index("tax_cents")
    new = old.set_column(i, "tax_cents", old["tax_cents"].cast(pa.decimal128(38, 0)))
    result = compare(old, new, key=["order_id", "line_no"])
    assert result.type_differences == (("tax_cents", "int64", "decimal128(38, 0)"),)
    assert (result.verdict, result.changed_rows) == ("mismatch", 0)
    assert isinstance(new["tax_cents"][0].as_py(), Decimal)
