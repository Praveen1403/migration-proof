"""Run the 10 old jobs twice, and check both runs against the saved outputs.

The second run shuffles every input, so a job that depends on row order fails.
`--save` writes the outputs, only for jobs that have none yet.
"""

import importlib.util
import random
import sys
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
SEED_DIR, EXPECTED_DIR = ROOT / "data" / "seed", ROOT / "data" / "expected"
DSN = "host=127.0.0.1 port=55417 user=postgres password=legacy dbname=postgres"

# In run order. A job's output table has the job's name.
JOBS = {
    "stg_customers": ("sql", ["customers"]),
    "stg_products": ("sql", ["products"]),
    "stg_orders": ("pandas", ["orders"]),
    "stg_order_lines": ("pandas", ["order_lines"]),
    "stg_coupons": ("sql", ["coupons"]),
    "dim_customer": ("pandas", ["stg_customers", "countries"]),
    "dim_product": ("pandas", ["stg_products", "categories"]),
    "dim_date": ("sql", ["stg_orders"]),
    "stg_order_charges": ("pandas", ["stg_order_lines", "stg_orders"]),
    "fact_sales": ("sql", ["stg_order_lines", "stg_orders", "dim_customer", "dim_product",
                           "stg_coupons", "stg_order_charges"]),
}

PG_TYPES = {pa.int64(): "bigint", pa.int32(): "integer", pa.string(): "text",
            pa.bool_(): "boolean", pa.date32(): "date", pa.float64(): "double precision",
            pa.timestamp("us", tz="UTC"): "timestamptz"}
# By Postgres type OID. A job that returns anything else must cast it.
ARROW_TYPES = {16: pa.bool_(), 20: pa.int64(), 23: pa.int32(), 25: pa.string(),
               701: pa.float64(), 1043: pa.string(), 1082: pa.date32(),
               1184: pa.timestamp("us", tz="UTC")}


def connect():
    return psycopg.connect(DSN, options="-c TimeZone=UTC")


def run_sql(name, inputs, conn):
    query = (ROOT / "legacy" / "sql" / f"{name}.sql").read_text()
    with conn.transaction(force_rollback=True), conn.cursor() as cur:
        for table_name, table in inputs.items():
            columns = sql.SQL(", ").join(
                sql.SQL("{} {}").format(sql.Identifier(f.name), sql.SQL(PG_TYPES[f.type]))
                for f in table.schema)
            cur.execute(sql.SQL("CREATE TEMP TABLE {} ({})").format(
                sql.Identifier(table_name), columns))
            with cur.copy(sql.SQL("COPY {} FROM STDIN").format(sql.Identifier(table_name))) as copy:
                for row in table.to_pylist():
                    copy.write_row(list(row.values()))
        cur.execute(query)
        schema = pa.schema([(c.name, ARROW_TYPES[c.type_code]) for c in cur.description])
        rows = cur.fetchall()
    return pa.table([pa.array([r[i] for r in rows], type=f.type) for i, f in enumerate(schema)],
                    schema=schema)


def run_pandas(name, inputs):
    spec = importlib.util.spec_from_file_location(name, ROOT / "legacy" / "pandas" / f"{name}.py")
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    result = job.run({k: v.to_pandas() for k, v in inputs.items()})
    table = pa.Table.from_pandas(result, preserve_index=False).replace_schema_metadata()
    # pandas 3 strings arrive as large_string; keep one string type everywhere
    return table.cast(pa.schema([
        (f.name, pa.string() if f.type == pa.large_string() else f.type) for f in table.schema]))


def run_job(name, inputs, conn):
    kind = JOBS[name][0]
    return run_sql(name, inputs, conn) if kind == "sql" else run_pandas(name, inputs)


def run_all(conn, shuffle=None):
    tables = {p.stem: pq.read_table(p) for p in sorted(SEED_DIR.glob("*.parquet"))}
    outputs = {}
    for name, (_, needs) in JOBS.items():
        inputs = {n: tables[n] for n in needs}
        if shuffle:
            inputs = {n: t.take(shuffle.sample(range(t.num_rows), t.num_rows))
                      for n, t in inputs.items()}
        tables[name] = outputs[name] = run_job(name, inputs, conn)
    return outputs


def difference(a, b):
    """None if both have the same columns, types and rows in the same order."""
    if not a.schema.equals(b.schema):
        return f"types differ: {a.schema} vs {b.schema}"
    if a.num_rows != b.num_rows:
        return f"row counts differ: {a.num_rows} vs {b.num_rows}"
    for i, (x, y) in enumerate(zip(a.to_pylist(), b.to_pylist())):
        if x != y:
            return f"row {i} differs: {x} vs {y}"
    return None


def main(save):
    with connect() as conn:
        first = run_all(conn)
        second = run_all(conn, shuffle=random.Random(1))
    failed = False
    for name, table in first.items():
        path = EXPECTED_DIR / f"{name}.parquet"
        problem = difference(table, second[name])
        if problem is None and save and not path.exists():
            EXPECTED_DIR.mkdir(parents=True, exist_ok=True)
            pq.write_table(table, path)
        if problem is None:
            problem = difference(table, pq.read_table(path)) if path.exists() else "no saved output"
        failed |= problem is not None
        print(f"{name:18} {JOBS[name][0]:6} {table.num_rows:4} rows  "
              f"{'run1 = run2 = saved' if problem is None else 'FAIL: ' + problem}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(save="--save" in sys.argv))
