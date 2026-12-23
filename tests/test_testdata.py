"""The edge rows of each job: wrong migrations that pass on normal data must fail on them."""

from collections import Counter
from dataclasses import replace

import duckdb
import pandas as pd
import pytest
from test_compare import KEYS
from test_planted import COUPON, DAY, STATUS, between
from versions import RIGHT, swap

from legacy.run import JOBS, run_job
from proof import testdata
from proof.compare import compare
from proof.testdata import BLANKS, Change, Plan, build, build_text, normal_inputs

DIM_DATE = """
    SELECT DISTINCT order_date AS date_day, year(order_date)::integer AS year,
        month(order_date)::integer AS month, {end} AS month_end, order_date = {end} AS is_month_end
    FROM stg_orders {where}"""
CODE = between("stg_coupons", "translate(", " AS coupon_code")
SKU = between("stg_order_lines", "translate(", " AS sku")
DISCOUNT = between("fact_sales", "l.qty * l.unit_price_cents * coalesce", " AS discount_cents")
AMOUNT = DISCOUNT.removesuffix(" // 100")
TAX = "round((gross_cents - discount_cents) * 0.125)"
NULLS_LAST = "updated_at DESC NULLS LAST"

# job: wrong versions of the final model that look right on normal data
WRONG_VERSIONS = {
    "stg_customers": {
        "Postgres text unchanged": swap("stg_customers", " NULLS FIRST", ""),
        "no time zone": swap("stg_customers", "America/New_York", "UTC"),
        "no rtrim": swap("stg_customers", "rtrim(full_name, ' ')", "full_name"),
        "DuckDB rtrim": swap("stg_customers", "rtrim(full_name, ' ')", "rtrim(full_name)")},
    "stg_products": {
        "division cast back": swap("stg_products", "pack_cost_cents // pack_size",
                                   "(pack_cost_cents / pack_size)::bigint"),
        "division rounded down": swap("stg_products", "pack_cost_cents // pack_size",
                                      "floor(pack_cost_cents / pack_size)::bigint"),
        "Postgres sort unchanged": swap("stg_products", " NULLS FIRST", "")},
    "stg_orders": {
        "no time zone": swap("stg_orders", DAY, "ordered_at::date"),
        "winter offset all year": swap("stg_orders", f"{DAY} AS order_date", DAY.replace(
            "America/New_York", "Etc/GMT+5") + " AS order_date"),
        "status not cleaned": swap("stg_orders", STATUS, "status"),
        "empty status dropped": swap("stg_orders", f"{STATUS} IS DISTINCT FROM", f"{STATUS} <>"),
        "plain trim": swap("stg_orders", COUPON, "upper(trim(coupon_code))",
                           STATUS, "lower(trim(status))"),
        "DuckDB upper": swap("stg_orders", COUPON, COUPON.removeprefix("translate(").split(",\n")[0])},
    "stg_order_lines": {
        "empty updated_at wins": swap("stg_order_lines", NULLS_LAST, "updated_at DESC NULLS FIRST"),
        "updated_at ignored": swap("stg_order_lines", f"{NULLS_LAST}, ", ""),
        "duplicates kept": RIGHT["stg_order_lines"].split("QUALIFY")[0],
        "plain rtrim": swap("stg_order_lines", SKU, "upper(rtrim(sku))")},
    "stg_coupons": {
        "average, cast back": swap("stg_coupons", "sum(percent_off)::bigint // count(*)",
                                   "avg(percent_off)::bigint"),
        "code not trimmed": swap("stg_coupons", CODE, "upper(c.coupon_code)"),
        "DuckDB upper": swap("stg_coupons", CODE, "upper(rtrim(c.coupon_code, ' '))")},
    "dim_customer": {
        "empty country not matched": swap("dim_customer", "IS NOT DISTINCT FROM", "="),
        "no fallback region": swap("dim_customer", "coalesce(region, 'Unknown')", "region")},
    "dim_product": {
        "empty category counted": swap("dim_product", "WHEN p.category_code IS NOT NULL",
                                       "WHEN true"),
        "empty category not matched": swap("dim_product", "IS NOT DISTINCT FROM", "=")},
    "dim_date": {
        "no leap years": DIM_DATE.format(where="", end=(
            "(last_day(order_date) - CASE WHEN day(last_day(order_date)) = 29 THEN 1 ELSE 0 END)")),
        "empty date dropped": DIM_DATE.format(end="last_day(order_date)",
                                              where="WHERE order_date IS NOT NULL")},
    "stg_order_charges": {
        "halves away from zero": swap("stg_order_charges", "round_even(", "round("),
        "whole-number division": swap("stg_order_charges", "shipping_cents / c",
                                      "shipping_cents // c")},
    "fact_sales": {
        "division cast back": swap("fact_sales", DISCOUNT, f"({AMOUNT} / 100)::bigint"),
        "halves to even": swap("fact_sales", TAX, TAX.replace("round(", "round_even(", 1)[:-1]
                               + ", 0)"),
        "sale without customer dropped": swap("fact_sales", "LEFT JOIN dim_customer",
                                              "JOIN dim_customer"),
        "halves go up": swap("fact_sales", TAX,
                             "floor((gross_cents - discount_cents) * 0.125 + 0.5)"),
        "empty customer matched": swap("fact_sales", "c.customer_id = o.customer_id",
                                       "c.customer_id IS NOT DISTINCT FROM o.customer_id")},
}

# Mistakes about something the old job never mentions: only the odd values in each column show them.
UNMENTIONED = {
    "stg_customers": {
        "empty email becomes text": swap(
            "stg_customers", "lower(rtrim(email, ' '))", "coalesce(lower(rtrim(email, ' ')), '')"),
        "no signup, no customer": swap("stg_customers", "FROM customers",
                                       "FROM customers WHERE signup_at IS NOT NULL"),
        "inner spaces joined": swap("stg_customers", "rtrim(full_name, ' ')",
                                    "regexp_replace(rtrim(full_name, ' '), ' +', ' ', 'g')"),
        "only positive customers": swap("stg_customers", "FROM customers",
                                        "FROM customers WHERE customer_id > 0"),
        "latest by day": swap("stg_customers", "updated_at DESC", "updated_at::date DESC")},
    "stg_products": {
        "last load without its sign": swap("stg_products", "load_id DESC", "abs(load_id) DESC"),
        "empty sku dropped": swap("stg_products", "FROM products",
                                  "FROM products WHERE sku <> '' OR sku IS NULL"),
        "category cleaned too": swap("stg_products", "category_code,",
                                     "upper(trim(category_code)) AS category_code,"),
        "no category becomes text": swap("stg_products", "category_code,",
                                         "coalesce(category_code, 'none') AS category_code,"),
        "no negative cost": swap("stg_products", "pack_cost_cents // pack_size",
                                 "greatest(pack_cost_cents, 0) // pack_size"),
        "division through a double": swap("stg_products", "pack_cost_cents // pack_size",
                                          "trunc(pack_cost_cents / pack_size)::bigint")},
    "stg_orders": {
        "no negative shipping": swap("stg_orders", " shipping_cents",
                                     " greatest(shipping_cents, 0) AS shipping_cents"),
        "canceled dropped too": swap("stg_orders", "WHERE lower",
                                     "WHERE status IS DISTINCT FROM 'canceled' AND lower"),
        "copies dropped": swap("stg_orders", "SELECT\n", "SELECT DISTINCT\n"),
        "blank coupon becomes empty": swap("stg_orders", COUPON, f"nullif({COUPON}, '')"),
        "nothing before 1970": swap("stg_orders", "WHERE lower",
                                    "WHERE ordered_at >= '1970-01-01' AND lower")},
    "stg_order_lines": {
        "last load as text": swap("stg_order_lines", "load_id DESC", "load_id::varchar DESC"),
        "only positive quantities": swap("stg_order_lines", "FROM order_lines",
                                         "FROM order_lines WHERE qty > 0"),
        "no sku, no line": swap("stg_order_lines", "FROM order_lines",
                                "FROM order_lines WHERE sku IS NOT NULL"),
        "latest by day": swap("stg_order_lines", "updated_at DESC", "updated_at::date DESC")},
    "stg_coupons": {
        "average of the filled ones": swap("stg_coupons", "// count(*)", "// count(percent_off)"),
        "average of the different ones": swap("stg_coupons", "sum(percent_off)",
                                              "sum(DISTINCT percent_off)"),
        "at most 100 percent": swap("stg_coupons", "sum(percent_off)",
                                    "sum(least(percent_off, 100))")},
    "dim_customer": {
        "country joined in any case": swap(
            "dim_customer", "c.country_code IS NOT DISTINCT FROM n.country_code",
            "upper(c.country_code) IS NOT DISTINCT FROM upper(n.country_code)"),
        "blank region is unknown": swap("dim_customer", "coalesce(region,",
                                        "coalesce(nullif(trim(region), ''),"),
        "copies of a country dropped": swap("dim_customer", "LEFT JOIN countries n",
                                            "LEFT JOIN (SELECT DISTINCT * FROM countries) n")},
    "dim_product": {
        "key ordered in lower case": swap("dim_product", "ORDER BY sku", "ORDER BY lower(sku)"),
        "category joined without spaces": swap(
            "dim_product", "p.category_code IS NOT DISTINCT FROM c.category_code",
            "trim(p.category_code) IS NOT DISTINCT FROM trim(c.category_code)"),
        "empty department becomes text": swap("dim_product", " department,",
                                              " coalesce(department, 'Other') AS department,")},
    "dim_date": {
        "every fourth year a leap year": DIM_DATE.format(where="", end=(
            "(last_day(order_date) + CASE WHEN month(order_date) = 2 AND year(order_date) IN "
            "(1900, 2100) THEN 1 ELSE 0 END)")),
        "nothing before 1970": DIM_DATE.format(end="last_day(order_date)", where=(
            "WHERE order_date >= '1970-01-01' OR order_date IS NULL")),
        "only orders with a customer": DIM_DATE.format(
            end="last_day(order_date)", where="WHERE customer_id IS NOT NULL")},
    "stg_order_charges": {
        "no negative shipping": swap("stg_order_charges", "(shipping_cents /",
                                     "(greatest(shipping_cents, 0) /"),
        "lines without a sku not counted": swap("stg_order_charges", "count(*) OVER (PARTITION BY order_id)",
                                                "greatest(count(sku) OVER (PARTITION BY order_id), 1)"),
        "copies of an order dropped": swap("stg_order_charges", "JOIN stg_orders",
                                           "JOIN (SELECT DISTINCT * FROM stg_orders)")},
    "fact_sales": {
        "empty quantity is zero": swap("fact_sales", "l.qty,", "coalesce(l.qty, 0) AS qty,"),
        "no lines worth nothing": swap("fact_sales", "FROM sales",
                                       "FROM sales WHERE gross_cents IS DISTINCT FROM 0"),
        "division through a double": swap(
            "fact_sales", DISCOUNT, f"trunc({AMOUNT} / 100)::bigint"),
        "coupon joined in any case": swap("fact_sales", "cp.coupon_code = o.coupon_code",
                                          "upper(cp.coupon_code) = upper(o.coupon_code)"),
        "empty shipping is zero": swap("fact_sales", "s.shipping_cents",
                                       "coalesce(s.shipping_cents, 0) AS shipping_cents"),
        "at most 100 percent": swap("fact_sales", "coalesce(cp.percent_off, 0)",
                                    "least(coalesce(cp.percent_off, 0), 100)")},
}
for job, wrong in UNMENTIONED.items():
    WRONG_VERSIONS[job].update(wrong)
WRONG = [(job, name) for job, wrong in WRONG_VERSIONS.items() for name in wrong]

# The least each job must show. The code may show more than this.
EXPECTED_EDGES = {
    "stg_customers": ["empty sort order", "time zone", "trailing spaces", "upper or lower case",
                      "duplicate keys"],
    "stg_products": ["whole-number division", "trailing spaces", "upper or lower case",
                     "duplicate keys"],
    "stg_orders": ["time zone", "month end", "trailing spaces", "upper or lower case"],
    "stg_order_lines": ["empty sort order", "trailing spaces", "upper or lower case",
                        "duplicate keys"],
    "stg_coupons": ["whole-number division", "empty values in a group", "trailing spaces",
                    "upper or lower case", "duplicate keys"],
    "dim_customer": ["empty values in a join"],
    "dim_product": ["empty values in a join", "empty values in a group"],
    "dim_date": ["month end"],
    "stg_order_charges": ["rounding of halves"],
    "fact_sales": ["whole-number division", "rounding of halves", "empty values in a join"],
}


@pytest.fixture(scope="module")
def data(conn):
    return {job: build(job, conn) for job in JOBS}


def verdict(job, sql, inputs, conn, not_covered=()):
    with duckdb.connect(config={"autoinstall_known_extensions": "false", "TimeZone": "UTC"}) as db:
        for name, table in inputs.items():
            db.register(name, table)
        new = db.sql(sql).to_arrow_table()
    result = compare(run_job(job, inputs, conn), new, key=KEYS[job])
    return replace(result, not_covered=not_covered)


@pytest.mark.parametrize("job", JOBS)
def test_every_edge_case_is_reached(job, data):
    edge = data[job]
    print(f"\n{job}: edge rows {edge.edge_rows}")
    for title in ("covered", "not_covered", "impossible"):
        print(*(f"  {title}: {label}" for label in getattr(edge, title)), sep="\n")
    assert edge.not_covered == ()
    reached = {label.split(":")[0] for label in edge.covered}
    assert set(EXPECTED_EDGES[job]) <= reached


@pytest.mark.parametrize("job", JOBS)
def test_rows_are_the_same_each_time_and_respect_the_tables(job, data, conn):
    edge, normal = data[job], normal_inputs(job)
    again = build(job, conn)
    assert again == edge
    for name, table in edge.inputs.items():
        assert table.schema == normal[name].schema
        # an edge row may take the place of the one empty row in a lookup table
        kept, rows = table.to_pylist(), normal[name].to_pylist()
        assert all(None in row.values() for row in rows if row not in kept)
        # a lookup table has a key twice at most: more would multiply the joined rows
        if name in KEYS and name != JOBS[job][1][0]:
            keys = zip(*(table[c].to_pylist() for c in KEYS[name]))
            assert max(Counter(keys).values()) <= 2, name
    assert sum(edge.edge_rows.values()) > 0


@pytest.mark.parametrize("job", JOBS)
def test_the_final_model_matches(job, data, conn):
    result = verdict(job, RIGHT[job], data[job].inputs, conn, data[job].not_covered)
    assert str(result).startswith("match; "), result


@pytest.mark.parametrize("job, name", WRONG)
def test_wrong_migration_passes_on_normal_data_and_fails_on_edge_rows(job, name, data, conn):
    sql = WRONG_VERSIONS[job][name]
    assert verdict(job, sql, normal_inputs(job), conn).verdict == "match"
    result = verdict(job, sql, data[job].inputs, conn, data[job].not_covered)
    print(f"\n{job}, {name}: {result}")
    assert result.verdict == "mismatch"
    assert not result.type_differences


def test_rows_that_never_reach_the_code_are_not_covered(conn):
    """The messy emails are in the input, but the result does not depend on them."""
    normal = normal_inputs("stg_customers")
    text = """WITH c AS (SELECT customer_id, rtrim(email) AS email FROM customers)
              SELECT customer_id FROM c"""
    edge = build_text("sql", text, normal, conn)
    assert any(v and v.endswith(" ") for v in edge.inputs["customers"]["email"].to_pylist())
    assert edge.covered == () and len(edge.not_covered) == 4
    assert all(label.startswith("trailing spaces") for label in edge.not_covered)
    edge = build_text("pandas", """def run(inputs):
    df = inputs["customers"].copy()
    df["email"] = df["email"].str.rstrip()
    return df[["customer_id"]]""", normal)
    assert edge.covered == () and len(edge.not_covered) == 4


def test_blanks_are_all_that_pandas_strips():
    chars = [chr(i) for i in range(1, 0x110000) if not 0xD800 <= i <= 0xDFFF]
    stripped = pd.Series(["x" + c for c in chars]).str.rstrip()
    assert {c for c, v in zip(chars, stripped) if v == "x"} == set(BLANKS) | {" "}


@pytest.mark.parametrize("job", ["stg_orders", "stg_order_lines"])
def test_edge_rows_hold_every_blank(job, data):
    table = next(iter(data[job].inputs.values()))
    column = "status" if job == "stg_orders" else "sku"
    values = [v for v in table[column].to_pylist() if v]
    for blank in BLANKS:
        assert any(v.startswith(blank) for v in values), hex(ord(blank))
        assert any(v.endswith(blank) for v in values), hex(ord(blank))


@pytest.mark.parametrize("kind, text", [
    ("sql", "SELECT CASE WHEN customer_id > 1 THEN 1 END::bigint AS x FROM customers"),
    ("sql", "SELECT customer_id FROM customers WHERE email = 'a' OR customer_id > 0"),
    ("sql", "SELECT customer_id FROM customers ORDER BY updated_at LIMIT 5"),
    ("sql", "SELECT rtrim(email, 'm') AS email FROM customers"),
    ("sql", "SELECT signup_at::date AS d FROM customers"),
    ("sql", "SELECT (customer_id * 0.5)::bigint AS x FROM customers"),
    ("sql", "SELECT count(DISTINCT email) AS n FROM customers"),
    ("sql", "SELECT initcap(email) AS email FROM customers"),
    ("sql", "SELECT a.email FROM customers a JOIN customers b ON a.customer_id = b.customer_id"),
    ("pandas", "def run(inputs):\n    return inputs['customers'].head(5)"),
    ("pandas", "def run(inputs):\n    return inputs['customers'].drop_duplicates('email')"),
    ("pandas", "def run(inputs):\n    df = inputs['customers']\n"
               "    return df[df['email'].str.contains('user')]"),
    ("pandas", "def run(inputs):\n    df = inputs['customers']\n"
               "    df['load_id'] = (df['load_id'] / 2).astype('int64')\n    return df"),
    ("pandas", "def run(inputs):\n    df = inputs['customers']\n"
               "    return df[df['customer_id'] > 5]"),
])
def test_code_that_is_not_understood_is_never_covered(kind, text, conn):
    normal = normal_inputs("stg_customers")
    edge = build_text(kind, text, normal, conn)
    print(edge.not_covered)
    assert any(label.startswith("not understood") for label in edge.not_covered)
    same = compare(normal["customers"], normal["customers"])
    assert replace(same, not_covered=edge.not_covered).verdict == "not_proven"


def test_what_the_old_job_refuses_is_listed(data):
    expected = {
        "stg_products": ["products.pack_size, 0: the old job fails: DivisionByZero"],
        "stg_order_charges": ["stg_orders.shipping_cents, NULL: the old job fails"],
        "stg_orders": ["orders.customer_id, NULL: the old job's output types change"],
        "stg_customers": ["customers, two rows with the same customer_id and load_id: the old "
                          "job's result depends on the order"]}
    for job, starts in expected.items():
        for start in starts:
            assert any(line.startswith(start) for line in data[job].not_tested), start


def with_changes(monkeypatch, *changes):
    """read_pandas, with these wrong versions instead of its own."""
    real = testdata.read_pandas

    def read(text, schemas):
        plan = real(text, schemas)
        plan.changes = list(changes)
        return plan
    monkeypatch.setattr(testdata, "read_pandas", read)


COPY = "def run(inputs):\n    return inputs['customers'].copy()"


def test_a_crash_or_another_type_proves_nothing(monkeypatch):
    with_changes(monkeypatch,
                 Change("crash", ("def run(inputs):\n    raise ValueError",)),
                 Change("type", (COPY + ".astype({'load_id': 'float64'})",)),
                 Change("fewer", (COPY + "[1:]",)))
    edge = build_text("pandas", COPY, normal_inputs("stg_customers"))
    assert edge.not_covered == ("crash", "type") and edge.covered == ("fewer",)


def test_impossible_only_when_the_old_job_fails(monkeypatch):
    recipe = ("empty", (("customers", "customer_id"),))
    same = COPY + ".copy()"
    with_changes(monkeypatch, Change("same", (same,), (recipe,)),
                 Change("two ways", (same,), (recipe, ("plain",))))
    edge = build_text("pandas", COPY, normal_inputs("stg_customers"))
    assert edge.impossible == () and edge.not_covered == ("same", "two ways")  # types change
    fails = COPY.replace(".copy()", ".astype({'customer_id': 'int64'})")
    monkeypatch.setattr(testdata, "read_pandas", lambda text, schemas: Plan(
        text=text, root="customers", changes=[Change("same", (fails,), (recipe,)),
                                              Change("two ways", (fails,), (recipe, ("plain",)))]))
    edge = build_text("pandas", fails, normal_inputs("stg_customers"))
    assert [i.split(":")[0] for i in edge.impossible] == ["same"]
    assert edge.not_covered == ("two ways",)


def test_a_job_changed_by_sqlglot_is_an_error(monkeypatch, conn):
    real = testdata.read_sql

    def read(text, schemas):
        plan = real(text, schemas)
        plan.text += " LIMIT 1"
        return plan
    monkeypatch.setattr(testdata, "read_sql", read)
    with pytest.raises(ValueError, match="sqlglot changed the job"):
        build("stg_customers", conn)


def test_no_rows_is_an_error(conn):
    normal = normal_inputs("stg_customers")
    text = "SELECT customer_id FROM customers"
    with pytest.raises(ValueError, match="no rows in customers"):
        build_text("sql", text, {"customers": normal["customers"].slice(0, 0)}, conn)
